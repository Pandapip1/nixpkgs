#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import redirect_stdout
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import patch

REPO = "https://github.com/Pandapip1/nixpkgs.git"
ROOT = Path.home() / "Projects" / "stardust-xr-client-stage"
COMMIT = "de8070010d5c278ef4d888f97341c060a9983f5c"
DEADLINE_SECONDS = 285
DIGEST = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class Target:
    name: str
    attr: str


TARGETS = {
    "atmosphere": Target("atmosphere", "stardust-xr-atmosphere"),
    "flatland": Target("flatland", "stardust-xr-flatland"),
    "gravity": Target("gravity", "stardust-xr-gravity"),
    "non-spatial-input": Target("non-spatial-input", "stardust-xr-non-spatial-input"),
    "protostar": Target("protostar", "stardust-xr-protostar"),
}
APPROVED_MANIFEST_DIGESTS: dict[str, str] = {}


class StageTimeout(RuntimeError):
    pass


class Deadline:
    def __init__(self, seconds=DEADLINE_SECONDS):
        self.end = time.monotonic() + seconds
        self.last_pid = None

    def run(self, *command: str, cwd: Path | None = None, capture=True) -> str:
        remaining = self.end - time.monotonic()
        if remaining <= 0:
            raise StageTimeout("stage exceeded deadline")
        process = subprocess.Popen(command, cwd=cwd, text=True, start_new_session=True,
                                   stdout=subprocess.PIPE if capture else None,
                                   stderr=subprocess.PIPE if capture else None)
        self.last_pid = process.pid
        try:
            stdout, stderr = process.communicate(timeout=remaining)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.communicate(timeout=2)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.communicate()
            raise StageTimeout(f"timed out: {' '.join(command)}") from None
        if process.returncode:
            raise subprocess.CalledProcessError(process.returncode, command, stdout, stderr)
        return stdout or ""


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def fail(message):
    raise RuntimeError(message)


def stage_target(stage):
    match = re.fullmatch(r"stage-([abc])-(atmosphere|flatland|gravity|non-spatial-input|protostar)", stage)
    if match is None:
        fail(f"unsupported stage identity: {stage}")
    return match.group(1), TARGETS[match.group(2)]


def require_qd_job(stage, job):
    if job.split("-", 1)[-1] != f"stardust053-{stage}":
        fail("QD job identity mismatch")


def identity_values(head, status, tree, bundle_heads, bundle_tree):
    if head != COMMIT or status or COMMIT not in bundle_heads or tree != bundle_tree:
        fail("checkout or bundle semantic identity mismatch")


def output_root_plan(label, paths):
    return [f"{label}/{index}" for index in range(len(paths))]


def verify_output_values(paths, exists, deriver, drv):
    for path in paths:
        if not exists(path) or deriver(path) != drv:
            fail(f"output provenance failure: {path}")


def require_substitute_disabled(value):
    if value["substitute"]["value"] is not False:
        fail("Nix substitute option did not take effect")


def package_realise_command(drv):
    return ["nix-store", "--option", "substitute", "false", "--realise", drv]


def directory(target):
    return ROOT / COMMIT / target.name


def drv_outputs(deadline, drv):
    result = sorted(filter(None, deadline.run("nix-store", "--query", "--outputs", drv).splitlines()))
    if not result:
        fail(f"derivation has no outputs: {drv}")
    return result


def config(deadline, substitute=None):
    command = ["nix"]
    if substitute is not None:
        command += ["--option", "substitute", str(substitute).lower()]
    value = json.loads(deadline.run(*command, "show-config", "--json"))
    if substitute is False:
        require_substitute_disabled(value)
    return value


def derivations(deadline, checkout, target):
    package = deadline.run("nix", "eval", "--raw", f".#{target.attr}.drvPath", cwd=checkout).strip()
    vendor = deadline.run("nix", "eval", "--raw", f".#{target.attr}.cargoDeps.drvPath", cwd=checkout).strip()
    if not package.endswith(".drv") or not vendor.endswith(".drv"):
        fail("expected derivation paths")
    return package, vendor


def identity(deadline, checkout, bundle):
    head = deadline.run("git", "rev-parse", "HEAD", cwd=checkout).strip()
    status = deadline.run("git", "status", "--porcelain", cwd=checkout).strip()
    tree = deadline.run("git", "rev-parse", "HEAD^{tree}", cwd=checkout).strip()
    deadline.run("git", "bundle", "verify", str(bundle), cwd=checkout)
    heads = deadline.run("git", "bundle", "list-heads", str(bundle), cwd=checkout).splitlines()
    advertised = {line.split(maxsplit=1)[0] for line in heads}
    bundle_tree = deadline.run("git", "rev-parse", f"{COMMIT}^{{tree}}", cwd=checkout).strip()
    identity_values(head, status, tree, advertised, bundle_tree)
    return tree, digest(bundle.read_bytes())


def fields(deadline, checkout, bundle, target):
    tree, bundle_sha = identity(deadline, checkout, bundle)
    package, vendor = derivations(deadline, checkout, target)
    cfg = config(deadline)
    return {"schema": 1, "attr": target.attr, "commit": COMMIT, "tree": tree,
            "bundle_sha256": bundle_sha,
            "system": deadline.run("nix", "eval", "--impure", "--raw", "--expr", "builtins.currentSystem").strip(),
            "nix_version": deadline.run("nix", "--version").strip(),
            "nix_config_sha256": digest(canonical(cfg)), "package_drv": package,
            "vendor_drv": vendor, "package_outputs": drv_outputs(deadline, package),
            "vendor_outputs": drv_outputs(deadline, vendor)}


def checked_manifest(target):
    sha = APPROVED_MANIFEST_DIGESTS.get(target.name)
    if sha is None or not DIGEST.fullmatch(sha):
        fail("no literal independently reviewed manifest digest")
    path = directory(target) / f"{sha}.json"
    raw = path.read_bytes()
    if digest(raw) != sha:
        fail("manifest digest mismatch")
    value = json.loads(raw)
    if canonical(value) != raw or value["attr"] != target.attr or value["commit"] != COMMIT:
        fail("manifest semantic identity mismatch")
    return value, sha


def verify_manifest(deadline, value, target):
    base = directory(target)
    if fields(deadline, base / "checkout", base / "checkout.bundle", target) != value:
        fail("manifest recomputation differs")


def verify_outputs(deadline, paths, drv):
    verify_output_values(paths, lambda path: Path(path).exists(),
                         lambda path: deadline.run("nix", "path-info", "--derivation", path).strip(), drv)


def root_outputs(deadline, target, label, paths):
    for index, path in enumerate(paths):
        root = directory(target) / "roots" / label / str(index)
        root.parent.mkdir(parents=True, exist_ok=True)
        if deadline.run("nix-store", "--add-root", str(root), "--indirect", "--realise", path).splitlines() != [path]:
            fail(f"failed to root output: {path}")
        if not root.is_symlink() or root.resolve() != Path(path):
            fail(f"incorrect root: {path}")


def checkout_revision(deadline, repository, revision, checkout):
    deadline.run("git", "init", "--quiet", str(checkout))
    deadline.run("git", "fetch", "--depth=1", "--no-tags", repository, revision,
                 cwd=checkout, capture=False)
    deadline.run("git", "checkout", "--quiet", "--detach", revision, cwd=checkout)


def stage_a(deadline, target):
    base = directory(target)
    if base.exists():
        fail(f"stage directory already exists: {base}")
    base.mkdir(parents=True)
    checkout, bundle = base / "checkout", base / "checkout.bundle"
    checkout_revision(deadline, REPO, COMMIT, checkout)
    temporary = bundle.with_suffix(".tmp")
    deadline.run("git", "bundle", "create", str(temporary), "HEAD", cwd=checkout, capture=False)
    deadline.run("git", "bundle", "verify", str(temporary), cwd=checkout)
    temporary.replace(bundle)
    value = fields(deadline, checkout, bundle, target)
    raw = canonical(value)
    sha = digest(raw)
    (base / f"{sha}.json").write_bytes(raw)
    print(json.dumps({"manifest": sha}, sort_keys=True))


def stage_b(deadline, target):
    value, sha = checked_manifest(target)
    verify_manifest(deadline, value, target)
    realised = sorted(filter(None, deadline.run("nix-store", "--realise", value["vendor_drv"]).splitlines()))
    if realised != value["vendor_outputs"]:
        fail("vendor outputs differ")
    verify_outputs(deadline, realised, value["vendor_drv"])
    root_outputs(deadline, target, f"vendor-{sha}", realised)


def stage_c(deadline, target):
    value, sha = checked_manifest(target)
    verify_manifest(deadline, value, target)
    verify_outputs(deadline, value["vendor_outputs"], value["vendor_drv"])
    if any(Path(path).exists() for path in value["package_outputs"]):
        fail("target output already exists")
    config(deadline, substitute=False)
    realised = sorted(filter(None, deadline.run(*package_realise_command(value["package_drv"])).splitlines()))
    if realised != value["package_outputs"]:
        fail("package outputs differ")
    verify_outputs(deadline, realised, value["package_drv"])
    root_outputs(deadline, target, f"package-{sha}", realised)


def self_test_stage_artifact(base):
    deadline = Deadline()
    target = TARGETS["atmosphere"]
    repository = base / "repository"
    deadline.run("git", "init", "--quiet", "--template=",
                 "--initial-branch=stardust-xr-053-clients", str(repository))

    def git(*args):
        return deadline.run("git", *args, cwd=repository).strip()

    fixture_identity = {
        "GIT_AUTHOR_NAME": "Stage A fixture",
        "GIT_AUTHOR_EMAIL": "stage-a@example.invalid",
        "GIT_AUTHOR_DATE": "2000-01-01T00:00:00Z",
        "GIT_COMMITTER_NAME": "Stage A fixture",
        "GIT_COMMITTER_EMAIL": "stage-a@example.invalid",
        "GIT_COMMITTER_DATE": "2000-01-01T00:00:00Z",
    }
    with patch.dict(os.environ, fixture_identity):
        git("commit", "--quiet", "--no-gpg-sign", "--allow-empty", "-m", "parent")
        source = repository / "package.nix"
        pinned_source = '"pinned release"\n'
        source.write_text(pinned_source)
        git("add", "--", source.name)
        git("commit", "--quiet", "--no-gpg-sign", "-m", "pinned release")
        pinned = git("rev-parse", "HEAD")
        pinned_tree = git("rev-parse", "HEAD^{tree}")
        source.write_text('"new branch tip"\n')
        git("commit", "--quiet", "--no-gpg-sign", "-am", "advance branch tip")

    def source_fields(deadline, checkout, bundle, target):
        head = deadline.run("git", "rev-parse", "HEAD", cwd=checkout).strip()
        if head != pinned:
            fail("Stage A selected the branch tip instead of the pinned revision")
        tree, bundle_sha = identity(deadline, checkout, bundle)
        return {"attr": target.attr, "commit": pinned, "tree": tree, "bundle_sha256": bundle_sha}

    with patch.dict(globals(), ROOT=base / "stages", REPO=repository.as_uri(),
                    COMMIT=pinned, fields=source_fields):
        with redirect_stdout(io.StringIO()) as report:
            stage_a(deadline, target)
        artifact = directory(target)
        manifest_sha = json.loads(report.getvalue())["manifest"]
        with patch.dict(APPROVED_MANIFEST_DIGESTS, {target.name: manifest_sha}, clear=True):
            manifest, _ = checked_manifest(target)
            verify_manifest(deadline, manifest, target)
        checkout = artifact / "checkout"
        if manifest["tree"] != pinned_tree or (checkout / source.name).read_text() != pinned_source:
            fail("Stage A checkout differs from the pinned source")

        wrong_bundle = base / "wrong.bundle"
        git("bundle", "create", str(wrong_bundle), "HEAD")
        try:
            identity(deadline, checkout, wrong_bundle)
        except RuntimeError as error:
            if str(error) != "checkout or bundle semantic identity mismatch":
                raise
        else:
            fail("Stage A artifact accepted a mismatched bundle")

        with patch.dict(APPROVED_MANIFEST_DIGESTS, clear=True):
            for unapproved in TARGETS.values():
                try:
                    checked_manifest(unapproved)
                except RuntimeError as error:
                    if str(error) != "no literal independently reviewed manifest digest":
                        raise
                else:
                    fail(f"accepted a manifest without independent approval: {unapproved.name}")


def self_test():
    if stage_target("stage-a-atmosphere") != ("a", TARGETS["atmosphere"]):
        fail("stage mapping contract failed")
    try:
        stage_target("stage-a-arbitrary")
    except RuntimeError:
        pass
    else:
        fail("arbitrary stage accepted")
    require_qd_job("stage-a-atmosphere", "5500-stardust053-stage-a-atmosphere")
    try:
        require_qd_job("stage-a-atmosphere", "5500-stardust053-stage-a-flatland")
    except RuntimeError:
        pass
    else:
        fail("incorrect QD job accepted")
    identity_values(COMMIT, "", "tree", {COMMIT}, "tree")
    try:
        identity_values(COMMIT, "dirty", "tree", {COMMIT}, "tree")
    except RuntimeError:
        pass
    else:
        fail("dirty checkout accepted")
    if not DIGEST.fullmatch("0" * 64):
        fail("digest contract failed")
    if output_root_plan("vendor-x", ["one", "two"]) != ["vendor-x/0", "vendor-x/1"]:
        fail("all-output root contract failed")
    verify_output_values(["one", "two"], lambda _path: True, lambda _path: "drv", "drv")
    try:
        verify_output_values(["one"], lambda _path: True, lambda _path: "other", "drv")
    except RuntimeError:
        pass
    else:
        fail("incorrect deriver accepted")
    require_substitute_disabled({"substitute": {"value": False}})
    if package_realise_command("drv") != ["nix-store", "--option", "substitute", "false", "--realise", "drv"]:
        fail("substitute command contract failed")
    with tempfile.TemporaryDirectory() as temporary:
        raw = canonical({"attr": TARGETS["gravity"].attr, "commit": COMMIT, "schema": 1})
        path = Path(temporary) / "manifest"
        path.write_bytes(raw)
        if digest(path.read_bytes()) != digest(raw):
            fail("canonical manifest contract failed")
        self_test_stage_artifact(Path(temporary))
    timeout = Deadline(0.01)
    try:
        timeout.run(sys.executable, "-c", "import time; time.sleep(1)")
    except StageTimeout:
        if timeout.last_pid is None:
            fail("deadline did not supervise a child")
        try:
            os.kill(timeout.last_pid, 0)
        except ProcessLookupError:
            pass
        else:
            fail("deadline left a child process")
    else:
        fail("deadline did not time out")


def main():
    stages = [f"stage-{phase}-{target}" for phase in "abc" for target in TARGETS]
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=stages + ["self-test"])
    args = parser.parse_args()
    if args.stage == "self-test":
        self_test()
        return
    phase, target = stage_target(args.stage)
    require_qd_job(args.stage, os.environ.get("QD_JOB", ""))
    deadline = Deadline()
    {"a": stage_a, "b": stage_b, "c": stage_c}[phase](deadline, target)


if __name__ == "__main__":
    try:
        main()
    except StageTimeout as error:
        print(error, file=sys.stderr)
        raise SystemExit(124)
