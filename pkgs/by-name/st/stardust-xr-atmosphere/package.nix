{
  lib,
  fetchFromGitHub,
  rustPlatform,
  testers,
  stardust-xr-atmosphere,
  nixosTests,
  nix-update-script,
  just,
}:

rustPlatform.buildRustPackage (finalAttrs: {
  pname = "stardust-xr-atmosphere";
  version = "0.53.0";

  src = fetchFromGitHub {
    owner = "stardustxr";
    repo = "atmosphere";
    tag = finalAttrs.version;
    hash = "sha256-polJtH5HHoTlE6IinXJyIUOXrj7IUp50bYkisgBk8m0=";
  };

  patches = [
    ./create-environment-dir.patch
    ./fix-desktop-exec.patch
  ];

  cargoHash = "sha256-In55oip7vV0yHY3SL+WQquOns4nGthrJlQRRS+SFfhw=";

  nativeBuildInputs = [ just ];

  postInstall = ''
    APPID=org.stardustxr.Atmosphere INSTALL_DIR="$out/share" just data/install
  '';

  __structuredAttrs = true;

  passthru = {
    tests.nixos = nixosTests.stardust-xr-atmosphere;
    tests.versionTest = testers.testVersion {
      package = stardust-xr-atmosphere;
      command = "atmosphere --version";
      version = finalAttrs.version;
    };
    updateScript = nix-update-script { };
  };

  meta = {
    description = "Environment, homespace, and setup client for Stardust XR";
    homepage = "https://stardustxr.org";
    license = lib.licenses.mit;
    mainProgram = "atmosphere";
    teams = with lib.teams; [ stardust-xr ];
    platforms = lib.platforms.linux;
  };
})
