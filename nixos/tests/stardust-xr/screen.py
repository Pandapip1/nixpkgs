import colorsys
import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache, reduce
from itertools import groupby
from pathlib import Path

from PIL import Image

class Bar(Enum):

    YELLOW = 60.0
    CYAN = 180.0
    GREEN = 120.0
    MAGENTA = 300.0
    RED = 0.0
    BLUE = 240.0


COLORBAR_ORDER = (Bar.YELLOW, Bar.CYAN, Bar.GREEN, Bar.MAGENTA, Bar.RED, Bar.BLUE)
COLORBAR_MIN_WIDTH = 48
BAR_MIN_RUN = 3
BAR_MAX_GAP = 4


@dataclass(frozen=True)
class Run:
    bar: Bar
    start: int
    end: int


@dataclass(frozen=True)
class Match:
    row: int
    start: int
    end: int


@dataclass(frozen=True)
class Frame:
    width: int
    height: int
    pixels: bytes


def hue_distance(a: float, b: float) -> float:
    distance = abs(a - b) % 360.0
    return min(distance, 360.0 - distance)


@lru_cache(maxsize=None)
def classify(red: int, green: int, blue: int) -> Bar | None:
    hue, saturation, value = colorsys.rgb_to_hsv(red / 255, green / 255, blue / 255)
    if saturation < 0.4 or value < 0.25:
        return None
    bar = min(Bar, key=lambda bar: hue_distance(hue * 360.0, bar.value))
    return bar if hue_distance(hue * 360.0, bar.value) <= 25.0 else None


def load(path: Path) -> Frame:
    image = Image.open(path).convert("RGB")
    return Frame(image.size[0], image.size[1], image.tobytes())


def classify_row(frame: Frame, row: int) -> tuple[Bar | None, ...]:
    data = frame.pixels[row * frame.width * 3 : (row + 1) * frame.width * 3]
    return tuple(classify(*data[index : index + 3]) for index in range(0, len(data), 3))


def runs(classes: tuple[Bar | None, ...]) -> tuple[Run, ...]:
    stretches: list[Run] = []
    position = 0
    for bar, group in groupby(classes):
        length = len(list(group))
        if bar is not None and length >= BAR_MIN_RUN:
            stretches.append(Run(bar, position, position + length))
        position += length
    return tuple(
        reduce(
            lambda merged, run: (
                (*merged[:-1], Run(run.bar, merged[-1].start, run.end))
                if merged and merged[-1].bar == run.bar and run.start - merged[-1].end <= BAR_MAX_GAP
                else (*merged, run)
            ),
            stretches,
            (),
        )
    )


def find_sequence(stretches: tuple[Run, ...]) -> tuple[int, int] | None:
    count = len(COLORBAR_ORDER)
    for first in range(len(stretches) - count + 1):
        window = stretches[first : first + count]
        in_order = tuple(run.bar for run in window) == COLORBAR_ORDER
        close = all(right.start - left.end <= BAR_MAX_GAP for left, right in zip(window, window[1:]))
        if in_order and close and window[-1].end - window[0].start >= COLORBAR_MIN_WIDTH:
            return window[0].start, window[-1].end
    return None


def find_colorbar(frame: Frame) -> Match | None:
    for row in range(frame.height):
        span = find_sequence(runs(classify_row(frame, row)))
        if span is not None:
            return Match(row, *span)
    return None


def colorbar_visible(path: Path) -> bool:
    match = find_colorbar(load(path))
    if match is None:
        print(f"colour bars in {path.name}: no row matched")
        return False
    print(f"colour bars in {path.name}: row {match.row}, x {match.start} to {match.end} ({match.end - match.start} px)")
    return True


def share(path: Path, box: tuple[int, int, int, int], matches: Callable[[int, int, int], bool]) -> float:
    data = Image.open(path).convert("RGB").crop(box).tobytes()
    hits = sum(1 for index in range(0, len(data), 3) if matches(*data[index : index + 3]))
    return hits / (len(data) // 3)


def grid_environment_visible(path: Path) -> bool:
    width, height = Image.open(path).size
    sky = share(path, (0, 30, width, 340), lambda r, g, b: max(r, g, b) >= 12 and g >= r + 4 and b >= r + 4)
    grid = share(path, (0, 420, width, height - 30), lambda r, g, b: g >= 50 and g >= r + 25)
    print(f"the_grid in {path.name}: sky {sky:.2%}, floor grid {grid:.2%}")
    return sky >= 0.9 and grid >= 0.05


def center_occupied(path: Path) -> bool:
    image = Image.open(path).convert("RGB")
    width, height = image.size
    data = image.crop((width // 2 - 30, height // 2 - 30, width // 2 + 30, height // 2 + 30)).tobytes()
    lit = sum(1 for index in range(0, len(data), 3) if max(data[index : index + 3]) >= 24)
    share = lit / (len(data) // 3)
    print(f"centre coverage in {path.name}: {share:.2%}")
    return share >= 0.5


VALIDATION_LAYER = "libVkLayer_khronos_validation.so"
SERVER = "stardust-xr-server.service"
WAYLAND_SERVICE = "stardust-xr-wayland-service.service"
VALIDATION_MESSAGE = re.compile(r"Validation (?:Performance Warning|Warning|Error|Information)|VUID-|UNASSIGNED-")


def layer_mappings(maps: str) -> tuple[str, ...]:
    return tuple(line for line in maps.splitlines() if VALIDATION_LAYER in line)


def validation_messages(journal: str) -> tuple[str, ...]:
    return tuple(line for line in journal.splitlines() if VALIDATION_MESSAGE.search(line))


def validation_process(machine, unit: str) -> tuple[str, str]:
    status, output = machine.execute(f"systemctl --user -M alice@.host show -p MainPID -p InvocationID {unit}")
    if status:
        raise RuntimeError(f"Cannot identify {unit}: systemctl returned {status}: {output}")
    properties = dict(line.split("=", 1) for line in output.splitlines() if "=" in line)
    pid = properties.get("MainPID", "")
    invocation = properties.get("InvocationID", "")
    if (
        not re.fullmatch(r"[1-9][0-9]*", pid)
        or not re.fullmatch(r"[0-9a-f]{32}", invocation)
        or int(invocation, 16) == 0
    ):
        raise RuntimeError(f"No live validation process for {unit}: {output.strip()}")
    status, maps = machine.execute(f"cat /proc/{pid}/maps")
    if status:
        raise RuntimeError(f"Cannot read /proc/{pid}/maps for {unit}: cat returned {status}: {maps}")
    mappings = layer_mappings(maps)
    if not mappings:
        raise RuntimeError(f"{VALIDATION_LAYER} is not loaded in {unit} (pid {pid})")
    print(f"validation layer loaded in {unit} (pid {pid}): {mappings[0].split(maxsplit=5)[-1]}")
    return pid, invocation


def assert_validation_clean(machine, uid: str, *units: str) -> None:
    failures = []

    def observe() -> dict[str, tuple[str, str]]:
        result = {}
        for unit in units:
            try:
                result[unit] = validation_process(machine, unit)
            except RuntimeError as error:
                failures.append(str(error))
        return result

    before = observe()
    machine.sleep(10)
    after = observe()
    for unit in units:
        journal_command = f"journalctl --no-pager -o cat _UID={uid} _SYSTEMD_USER_UNIT={unit}"
        if unit in before and unit in after:
            if before[unit] != after[unit]:
                failures.append(f"{unit} changed (MainPID, InvocationID) from {before[unit]} to {after[unit]}")
            else:
                _, invocation = before[unit]
                status, current = machine.execute(f"{journal_command} _SYSTEMD_INVOCATION_ID={invocation}")
                if status:
                    failures.append(f"Cannot read journal for {unit} invocation {invocation}: journalctl returned {status}: {current}")
                elif not current.strip():
                    failures.append(f"No journal entries for {unit} invocation {invocation}, cannot verify Vulkan validation")
        status, journal = machine.execute(journal_command)
        if status:
            failures.append(f"Cannot read journal for {unit}: journalctl returned {status}: {journal}")
            continue
        if not journal.strip():
            failures.append(f"No journal entries for {unit}, cannot verify Vulkan validation")
            continue
        messages = validation_messages(journal)
        if messages:
            print(journal)
            failures.append(f"{len(messages)} Vulkan validation messages from {unit}, first: {messages[0]}")
    if failures:
        raise Exception("; ".join(failures))
    for unit in units:
        print(f"no Vulkan validation messages from {unit}")


CHECKER_SPREAD = 16
CHECKER_DARK = range(50, 141)
CHECKER_LIGHT = range(160, 256)
CHECKER_MIN_SHARE = 0.1


def neutral_level(red: int, green: int, blue: int) -> int | None:
    return max(red, green, blue) if max(red, green, blue) - min(red, green, blue) <= CHECKER_SPREAD else None


def checker_visible(path: Path) -> bool:
    image = Image.open(path).convert("RGB")
    width, height = image.size
    data = image.crop((width // 2 - 40, height // 2 - 40, width // 2 + 40, height // 2 + 40)).tobytes()
    levels = [neutral_level(*data[index : index + 3]) for index in range(0, len(data), 3)]
    dark = sum(1 for level in levels if level in CHECKER_DARK) / len(levels)
    light = sum(1 for level in levels if level in CHECKER_LIGHT) / len(levels)
    print(f"checker in {path.name}: dark grey {dark:.2%}, light grey {light:.2%}")
    return dark >= CHECKER_MIN_SHARE and light >= CHECKER_MIN_SHARE


WEV_KEY = re.compile(r"wl_keyboard\] key: .*; state: (?P<state>\d) \((?:pressed|released)\)\s*\n\s*sym: (?P<sym>\S+)")


def key_events(journal: str) -> int:
    return len(WEV_KEY.findall(journal))


def lists_device(listing: str, name: str) -> bool:
    return any(name in line for line in listing.splitlines())


def libinput_fields(block: str) -> dict[str, str]:
    return dict((key.strip(), value.strip()) for key, _, value in (line.partition(":") for line in block.splitlines()) if value)


def libinput_device(listing: str, name: str) -> dict[str, str] | None:
    devices = (libinput_fields(block) for block in listing.split("\n\n"))
    return next((device for device in devices if device.get("Device") == name), None)


def seat0_keyboard(device: dict[str, str]) -> bool:
    return device["Seat"].split(",")[0] == "seat0" and "keyboard" in device["Capabilities"].split()


def typed_keys(journal: str) -> tuple[str, ...]:
    return tuple(match["sym"] for match in WEV_KEY.finditer(journal) if match["state"] == "1")


def keys_arrived(journal: str, keys: tuple[str, ...]) -> bool:
    typed = typed_keys(journal)
    return typed[-len(keys) :] == keys and set(typed) <= set(keys)
