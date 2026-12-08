{
  lib,
  fetchFromGitHub,
  rustPlatform,
  testers,
  stardust-xr-atmosphere,
  nixosTests,
  nix-update-script,
}:

rustPlatform.buildRustPackage (finalAttrs: {
  pname = "stardust-xr-atmosphere";
  version = "0.52.0";

  src = fetchFromGitHub {
    owner = "stardustxr";
    repo = "atmosphere";
    tag = finalAttrs.version;
    hash = "sha256-A0rGFN0Uen4d1vPNKnbWsK/zsSN2HUN81p7cuEbHQQs=";
  };

  patches = [ ./create-environment-dir.patch ];

  cargoHash = "sha256-31OtWRIMG2yY20v/m1LnJJINH1k1Q6vTnlolMCFS/sY=";

  postInstall = ''
    mkdir -p "$out/share"
    cp -r data/xr_environments "$out/share/"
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
