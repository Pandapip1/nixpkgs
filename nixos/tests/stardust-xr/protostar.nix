{ ... }:
{
  name = "stardust-xr-protostar";

  nodes.machine =
    { lib, pkgs, ... }:
    let
      colorbarDesktopItem = pkgs.makeDesktopItem {
        name = "wayland-colorbar";
        desktopName = "Colorbar";
        exec = lib.getExe pkgs.wayland-colorbar;
      };
    in
    {
      imports = [ ./wayland.nix ];

      environment.systemPackages = [ pkgs.xdotool ];

      systemd.user.services.stardust-xr-single = {
        requires = [ "stardust-xr-wayland-service.service" ];
        after = [ "stardust-xr-wayland-service.service" ];
        script = "${lib.getExe' pkgs.stardust-xr-gravity "gravity"} 0 0 -0.3 ${lib.getExe' pkgs.stardust-xr-protostar "single"} ${colorbarDesktopItem}/share/applications/wayland-colorbar.desktop";
        environment = {
          DISPLAY = "";
          WAYLAND_DISPLAY = "wayland-stardust";
        };
      };
    };

  extraPythonPackages = p: [
    p.pillow
    p.vulkan
  ];

  testScript =
    { nodes, ... }:
    let
      uid = toString nodes.machine.users.users.alice.uid;
    in
    ''
      ${builtins.readFile ./screen.py}

      from datetime import timedelta

      start_all()
      machine.succeed("loginctl enable-linger alice")
      machine.wait_for_x()
      machine.wait_until_succeeds("test -S /run/user/${uid}/wayland-stardust", timeout=timedelta(minutes=2))
      machine.succeed("systemctl --user -M alice@.host start stardust-xr-single.service")

      with subtest("Dragging the app icon away launches the app into Flatland"):
          def launcher_shown(_: bool) -> bool:
              machine.screenshot("launcher")
              return center_occupied(Path(machine.out_dir) / "launcher.png")

          retry(launcher_shown, timeout=timedelta(minutes=3))
          steps = " ".join(f"mousemove 512 {y} sleep 0.5" for y in range(366, 165, -20))
          machine.succeed(
              "su - alice -c 'DISPLAY=:0 xdotool mousemove 512 386 sleep 2 mousedown 3 sleep 2 "
              f"{steps} sleep 2 mouseup 3'"
          )
          validation_processes = capture_validation_processes(machine, SERVER, WAYLAND_SERVICE)

          def colorbar_shown(_: bool) -> bool:
              machine.screenshot("screen")
              return colorbar_visible(Path(machine.out_dir) / "screen.png")

          retry(colorbar_shown, timeout=timedelta(minutes=3))

      with subtest("The server and the Wayland service run the Vulkan validation layer without any validation message"):
          assert_validation_clean(machine, "${uid}", validation_processes)
    '';
}
