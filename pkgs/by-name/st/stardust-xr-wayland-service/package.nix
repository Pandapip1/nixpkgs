{
  lib,
  fetchFromGitHub,
  rustPlatform,
  libxcb,
  vulkan-loader,
  nixosTests,
  nix-update-script,
}:

rustPlatform.buildRustPackage (finalAttrs: {
  pname = "stardust-xr-wayland-service";
  version = "0.52.0";

  src = fetchFromGitHub {
    owner = "stardustxr";
    repo = "wayland-service";
    tag = finalAttrs.version;
    hash = "sha256-IIvzBYuT9N8fs9NghmpO0rMpif0KIpHTekHJ5csLMF0=";
  };

  patches = [
    ./allow-toplevel-without-seat.patch
    ./software-drm-sync-node.patch
    ./keep-shm-upload-alive.patch
    ./keymap-store-diagnostics.patch
  ];

  cargoHash = "sha256-pTf007HTBV3rGgUNaREus3WgmGefrypWkR/Ua3zUTSg=";

  postPatch = ''
    patch -p1 -d "$cargoDepsCopy"/source-git-*/vulkano-[0-9]* < ${./vulkano-drm-modifier-chain.patch}
    patch -p1 -d "$cargoDepsCopy"/source-git-*/protostar-launcher-* < ${./protostar-launcher-bin-sh.patch}
    patch -p1 -d "$cargoDepsCopy"/source-git-*/stardust-xr-cme-* < ${./cme-software-adapter.patch}
  '';

  buildInputs = [ libxcb ];

  cargoBuildFlags = [ "--workspace" ];

  env.STARDUST_RES_PREFIXES = "${finalAttrs.src}/data";

  postFixup = ''
    patchelf --add-rpath ${lib.makeLibraryPath [ vulkan-loader ]} "$out/bin/stardust-xr-wayland-service"
  '';

  __structuredAttrs = true;

  passthru = {
    tests = { inherit (nixosTests) stardust-xr-flatland stardust-xr-protostar; };
    updateScript = nix-update-script { };
  };

  meta = {
    description = "Wayland compatibility service for Stardust XR";
    homepage = "https://github.com/StardustXR/wayland-service";
    license = lib.licenses.gpl2Plus;
    mainProgram = "stardust-xr-wayland-service";
    teams = with lib.teams; [ stardust-xr ];
    platforms = lib.platforms.linux;
  };
})
