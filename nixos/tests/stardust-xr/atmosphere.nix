{ ... }:
{
  name = "stardust-xr-atmosphere";

  nodes.machine =
    { lib, pkgs, ... }:
    {
      imports = [ ./common.nix ];

      virtualisation.memorySize = 4096;

      systemd.user.services.stardust-xr-atmosphere = {
        wantedBy = [ "xdg-desktop-autostart.target" ];
        requires = [ "stardust-xr-server.service" ];
        after = [ "stardust-xr-server.service" ];
        script = ''
          set -eufx pipefail
          ${lib.getExe pkgs.stardust-xr-atmosphere} install ${pkgs.stardust-xr-atmosphere}/share/xr_environments/the_grid
          ${lib.getExe pkgs.stardust-xr-atmosphere} set-default the_grid
          exec ${lib.getExe pkgs.stardust-xr-atmosphere} show
        '';
        environment.RUST_BACKTRACE = "full";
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

      with subtest("Atmosphere shows the grid environment"):
          machine.wait_for_unit("stardust-xr-atmosphere.service", "alice")
          validation_processes = capture_validation_processes(machine, SERVER)

          def environment_shown(_: bool) -> bool:
              machine.screenshot("screen")
              return grid_environment_visible(Path(machine.out_dir) / "screen.png")

          retry(environment_shown, timeout=timedelta(minutes=3))
          machine.wait_for_unit("stardust-xr-atmosphere.service", "alice")

      with subtest("The server runs the Vulkan validation layer without any validation message"):
          assert_validation_clean(machine, "${uid}", validation_processes)
    '';
}
