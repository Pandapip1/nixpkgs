{
  lib,
  fetchFromGitHub,
  rustPlatform,
  nixosTests,
  nix-update-script,
  just,
}:

rustPlatform.buildRustPackage (finalAttrs: {
  pname = "stardust-xr-flatland";
  version = "0.53.0";

  src = fetchFromGitHub {
    owner = "stardustxr";
    repo = "flatland";
    tag = finalAttrs.version;
    hash = "sha256-JcH/QUD5dMWlAYIGT48W1Hdk3jh4r0CkJSwsMoBDbE0=";
  };

  env.STARDUST_RES_PREFIXES = "${placeholder "out"}/share";

  cargoHash = "sha256-I3a0ukTq1QiYYjS+QTNsCQf2Ver2BD8L9zIylkjOAuY=";

  nativeBuildInputs = [ just ];

  postInstall = ''
    APPID=org.stardustxr.Flatland INSTALL_DIR="$out/share" just data/install
  '';

  __structuredAttrs = true;

  # This integration test connects to a running Stardust XR server.
  checkFlags = [ "--skip=resize_handles::test_resize_handles" ];

  passthru = {
    tests = { inherit (nixosTests) stardust-xr-flatland stardust-xr-protostar; };
    updateScript = nix-update-script { };
  };

  meta = {
    description = "Flat window for Stardust XR";
    homepage = "https://stardustxr.org";
    license = lib.licenses.mit;
    mainProgram = "flatland";
    teams = with lib.teams; [ stardust-xr ];
    platforms = lib.platforms.linux;
  };
})
