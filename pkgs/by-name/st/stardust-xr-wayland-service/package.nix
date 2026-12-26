{
  lib,
  fetchFromGitHub,
  just,
  rustPlatform,
  libxcb,
  vulkan-loader,
  nixosTests,
  nix-update-script,
}:

rustPlatform.buildRustPackage (finalAttrs: {
  pname = "stardust-xr-wayland-service";
  version = "0.53.0";

  src = fetchFromGitHub {
    owner = "stardustxr";
    repo = "wayland-service";
    tag = finalAttrs.version;
    hash = "sha256-7CXsxHC8GLVbguaiQAwbTshxVW4g24Vh/mqgZ9/y0E0=";
  };

  cargoPatches = [ ./vulkan-device-diagnostics.patch ];

  patches = [
    ./allow-toplevel-without-seat.patch
    ./software-drm-sync-node.patch
    ./keep-shm-upload-alive.patch
    ./keymap-store-diagnostics.patch
  ];

  cargoHash = "sha256-k218M/ygNasUSgguUvY5C7i1GG4Hi0FEMLadlL8W34o=";

  postPatch = ''
    patch -p1 -d "$cargoDepsCopy"/source-git-*/vulkano-[0-9]* < ${./vulkano-drm-modifier-chain.patch}
    patch -p1 -d "$cargoDepsCopy"/source-git-*/stardust-xr-cme-* < ${./cme-software-adapter.patch}
  '';

  nativeBuildInputs = [ just ];
  buildInputs = [ libxcb ];

  cargoBuildFlags = [ "--workspace" ];

  env.STARDUST_RES_PREFIXES = "${placeholder "out"}/share";

  postInstall = ''
    APPID=org.stardustxr.WaylandService INSTALL_DIR="$out/share" just data/install
  '';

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
