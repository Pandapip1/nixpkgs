{ lib, pkgs, ... }:
let
  lavapipeIcd = "${pkgs.mesa}/share/vulkan/icd.d/lvp_icd.${pkgs.stdenv.hostPlatform.parsed.cpu.name}.json";
  flatlandShell = pkgs.writeShellScript "flatland-panel-shell" ''
    exec ${lib.getExe pkgs.stardust-xr-flatland} --derez-with-item
  '';
in
{
  imports = [ ./common.nix ];

  # Lavapipe renders inside the guest. VirtIO supplies a DRM node for syncobjs.
  virtualisation.memorySize = 4096;
  virtualisation.qemu.options = [
    "-vga none"
    "-device virtio-gpu-pci"
  ];

  users.users.alice.extraGroups = [ "render" ];
  services.udev.extraRules = ''
    SUBSYSTEM=="misc", KERNEL=="udmabuf", GROUP="render", MODE="0660"
  '';
  systemd.user.services.stardust-xr-server.environment = {
    VK_DRIVER_FILES = lavapipeIcd;
    STARDUST_DRM_SYNC_NODE = "/dev/dri/renderD128";
  };

  # Flatland is launched as the panel shell of every Wayland window.
  systemd.user.services.stardust-xr-wayland-service = {
    wantedBy = [ "xdg-desktop-autostart.target" ];
    requires = [ "stardust-xr-server.service" ];
    after = [ "stardust-xr-server.service" ];
    serviceConfig.ExecStart = "${lib.getExe pkgs.stardust-xr-wayland-service} --default-panel-shell-path ${flatlandShell} wayland-stardust";
    environment = {
      RUST_BACKTRACE = "full";
      VK_DRIVER_FILES = lavapipeIcd;
      STARDUST_DRM_SYNC_NODE = "/dev/dri/renderD128";
    };
  };
}
