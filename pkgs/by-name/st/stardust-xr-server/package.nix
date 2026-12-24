{
  lib,
  buildPackages,
  fetchFromGitHub,
  fetchpatch2,
  rustPlatform,
  alsa-lib,
  libGL,
  libx11,
  libxcursor,
  libxcb,
  libxi,
  libxkbcommon,
  openxr-loader,
  pkg-config,
  vulkan-loader,
  wayland,
  xkeyboard-config,
  nixosTests,
  nix-update-script,
}:

let
  keysymGenerator = buildPackages.rustPlatform.buildRustPackage (finalAttrs: {
    pname = "xkbcommon-rs-keysym-generator";
    version = "0.1.2";

    src = fetchFromGitHub {
      owner = "wysiwys";
      repo = "xkbcommon-rs";
      tag = "xkbcommon-rs-${finalAttrs.version}";
      hash = "sha256-KA4UHlGHtNDA44VwhcXtq8PLjceymxqWFmMQiYlrMuY=";
    };

    cargoPatches = [ ./xkbcommon-rs-keysym-generator.patch ];
    cargoHash = "sha256-n6hBLp7q8q6BeYnJDxWhUQkcElPIT7E0s6336Krpszs=";

    cargoBuildFlags = [
      "-p"
      "keysym-generator"
    ];
    cargoTestFlags = finalAttrs.cargoBuildFlags;

    meta.mainProgram = "keysym-generator";
  });

  normalizeReleaseVersion = version: ''
    substituteInPlace Cargo.toml Cargo.lock \
      --replace-fail 'version = "0.53.0-rc.2"' 'version = "${version}"'
  '';

  vulkanDeviceDiagnostic = fetchpatch2 {
    url = "https://github.com/Pandapip1/stardust-xr-server/commit/a1d7c4248e880aa8536fbb1d14766bfb8ae7e6b9.patch";
    hash = "sha256-4s/71aKUwOe3IMR0LllEMchmWQzMX7XjlIxMcdsecQE=";
  };

in
rustPlatform.buildRustPackage (
  finalAttrs:
  let
    sharedReleasePostPatch = normalizeReleaseVersion finalAttrs.version + ''
      patch -p1 < ${vulkanDeviceDiagnostic}
    '';

  in
  {
    pname = "stardust-xr-server";
    version = "0.53.0";

    src = fetchFromGitHub {
      owner = "stardustxr";
      repo = "server";
      tag = finalAttrs.version;
      hash = "sha256-bfJUN7AXcH5n3VGwAeMOJFyjv2LyoWS24esFB4gqG1c=";
    };

    cargoHash = "sha256-V1w3FvOIY7O1r9KnsvMBe9WrOk22MEDIt4Vfo5Y3ORM=";
    depsExtraArgs.postPatch = sharedReleasePostPatch;

    patches = [
      ./software-drm-sync-node.patch
      ./add-camera-plugins-once.patch
    ];

    postPatch = sharedReleasePostPatch + ''
      patch -p1 -d "$cargoDepsCopy"/source-registry-*/xkbcommon-rs-[0-9]* < ${./xkbcommon-rs-default-config-root.patch}
      patch -p1 -d "$cargoDepsCopy"/source-registry-*/xkbcommon-rs-[0-9]* < ${./xkbcommon-rs-generated-keysym-bounds.patch}
      patch -p1 -d "$cargoDepsCopy"/source-registry-*/xkbcommon-rs-[0-9]* < ${./xkbcommon-rs-empty-key-actions.patch}
      ${lib.getExe keysymGenerator} ${lib.getDev libxkbcommon}/include/xkbcommon/xkbcommon-keysyms.h \
        "$cargoDepsCopy"/source-registry-*/xkbcommon-rs-[0-9]*/src/keysyms_generated_phf.rs
      patch -p1 -d "$cargoDepsCopy"/source-git-*/bevy-dmabuf-[0-9]* < ${./bevy-dmabuf-instance-version.patch}
      patch -p1 -d "$cargoDepsCopy"/source-git-*/bevy-dmabuf-[0-9]* < ${./bevy-dmabuf-foreign-acquire.patch}
      patch -p1 -d "$cargoDepsCopy"/source-registry-*/bevy_gizmos-[0-9]* < ${./bevy-gizmos-2d-at-use-time.patch}
      patch -p1 -d "$cargoDepsCopy"/source-git-*/wgpu-hal-[0-9]* < ${./wgpu-hal-uninitialized-layout.patch}
      patch -p1 -d "$cargoDepsCopy"/source-git-*/wgpu-hal-[0-9]* < ${./wgpu-hal-surface-extents.patch}
      patch -p1 -d "$cargoDepsCopy"/source-git-*/wgpu-hal-[0-9]* < ${./wgpu-hal-report-07781.patch}
      patch -p1 -d "$cargoDepsCopy"/source-git-*/wgpu-core-[0-9]* < ${./wgpu-core-texture-from-hal-initial-state.patch}
      patch -p1 -d "$cargoDepsCopy"/source-git-*/wgpu-core-[0-9]* < ${./wgpu-core-clamp-surface-extent.patch}
      patch -p1 -d "$cargoDepsCopy"/source-git-*/wgpu-core-[0-9]* < ${./wgpu-core-validate-applied-extent.patch}
      patch -p1 -d "$cargoDepsCopy"/source-git-*/wgpu-[0-9]* < ${./wgpu-texture-from-hal-initial-state.patch}
      patch -p1 -d "$cargoDepsCopy"/source-git-*/wgpu-[0-9]* < ${./wgpu-clamp-surface-extent.patch}
      patch -p1 -d "$cargoDepsCopy"/source-git-*/wgpu-[0-9]* < ${./wgpu-cache-accepted-surface-configuration.patch}
      patch -p1 -d "$cargoDepsCopy"/source-git-*/bevy_mod_openxr-[0-9]* < ${./bevy-mod-openxr-texture-from-hal-initial-state.patch}
      patch -p1 -d "$cargoDepsCopy"/source-git-*/naga-[0-9]* < ${./naga-relaxed-atomics.patch}
      patch -p1 -d "$cargoDepsCopy"/source-git-*/naga-[0-9]* < ${./naga-pointer-types-by-base-id.patch}
      patch -p1 -d "$cargoDepsCopy"/source-git-*/naga-[0-9]* < ${./naga-originating-global-non-pointer.patch}
      patch -p1 -d "$cargoDepsCopy"/source-git-*/naga-[0-9]* < ${./naga-implicit-layouts.patch}
    '';

    env.DFLT_XKB_CONFIG_ROOT = "${xkeyboard-config}/share/X11/xkb";

    __structuredAttrs = true;
    nativeBuildInputs = [
      pkg-config
    ];
    buildInputs = [
      alsa-lib
      wayland
    ];

    postFixup = ''
      patchelf $out/bin/stardust-xr-server --add-rpath ${
        lib.makeLibraryPath [
          # wgpu-hal hardcodes ash's runtime libvulkan dlopen() path (ash does expose an optional linked feature)
          vulkan-loader
          # Likewise, bevy_openxr doesn't use openxr's linked feature
          openxr-loader
          # x11-dl via winit x11
          libx11
          libxcursor
          libxi
          libxcb
          # x11rb via winit and xkbcommon-dl
          libxkbcommon
          # wgpu-hal I think
          libGL
        ]
      }
    '';

    passthru = {
      tests = {
        inherit (nixosTests)
          stardust-xr-atmosphere
          stardust-xr-flatland
          stardust-xr-non-spatial-input
          stardust-xr-protostar
          ;
      };
      updateScript = nix-update-script { };
    };

    meta = {
      description = "Wayland compositor and display server for 3D applications";
      homepage = "https://stardustxr.org/";
      changelog = "https://github.com/StardustXR/server/releases";
      license = lib.licenses.gpl2Plus;
      mainProgram = "stardust-xr-server";
      teams = with lib.teams; [ stardust-xr ];
      platforms = lib.platforms.linux;
    };
  }
)
