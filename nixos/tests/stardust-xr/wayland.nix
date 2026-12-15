{
  config,
  lib,
  pkgs,
  ...
}:
let
  flatlandShell = pkgs.writeShellScript "flatland-panel-shell" ''
    exec ${lib.getExe pkgs.stardust-xr-flatland} --derez-with-item
  '';
in
{
  imports = [ ./common.nix ];

  virtualisation.memorySize = 4096;
  virtualisation.qemu.options = [
    "-vga none"
    "-device virtio-gpu-pci"
  ];

  users.users.alice.extraGroups = [ "render" ];
  services.udev.extraRules = ''
    SUBSYSTEM=="misc", KERNEL=="udmabuf", GROUP="render", MODE="0660"
  '';

  systemd.user.services.stardust-xr-wayland-service = {
    wantedBy = [ "xdg-desktop-autostart.target" ];
    requires = [ "stardust-xr-server.service" ];
    after = [ "stardust-xr-server.service" ];
    serviceConfig.ExecStart = "${lib.getExe pkgs.stardust-xr-wayland-service} --default-panel-shell-path ${flatlandShell} wayland-stardust";
    environment = {
      RUST_BACKTRACE = "full";
      inherit (config.systemd.user.services.stardust-xr-server.environment)
        VK_LAYER_PATH
        VK_INSTANCE_LAYERS
        ;
    };
  };
}
