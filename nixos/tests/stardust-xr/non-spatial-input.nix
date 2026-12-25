{ ... }:
{
  name = "stardust-xr-non-spatial-input";

  nodes.machine =
    { lib, pkgs, ... }:
    let
      wev = pkgs.writeShellScript "wev-line-buffered" ''
        exec ${lib.getExe' pkgs.coreutils "stdbuf"} -oL ${lib.getExe pkgs.wev}
      '';
      keyboard =
        pkgs.writers.writePython3Bin "test-keyboard" { libraries = [ pkgs.python3Packages.evdev ]; }
          ''
            import os
            import time

            from evdev import UInput, ecodes

            FIFO = "/run/test-keyboard"
            NAME = "stardust-test-keyboard"
            SENTINELS = {ecodes.KEY_MAX, ecodes.KEY_CNT}
            KEYS = {ecodes.EV_KEY: sorted(ecodes.KEY.keys() - SENTINELS)}


            def press(device, code):
                for value in (1, 0):
                    device.write(ecodes.EV_KEY, code, value)
                    device.syn()
                    time.sleep(0.05)


            os.mkfifo(FIFO)
            with UInput(KEYS, name=NAME) as device:
                while True:
                    with open(FIFO) as commands:
                        for line in commands:
                            press(device, ecodes.ecodes[line.strip()])
          '';
      pipeline = pkgs.writeShellScript "eclipse-into-simular" ''
        ${lib.getExe' pkgs.stardust-xr-non-spatial-input "eclipse"} | ${lib.getExe' pkgs.stardust-xr-non-spatial-input "simular"}
      '';
    in
    {
      imports = [ ./wayland.nix ];

      users.users.alice.extraGroups = [ "input" ];

      boot.kernelModules = [ "uinput" ];
      environment.systemPackages = [
        pkgs.libinput
        pkgs.xinput
      ];

      services.xserver.inputClassSections = [
        ''
          Identifier "ignore stardust test keyboard"
          MatchProduct "stardust-test-keyboard"
          Option "Ignore" "on"
        ''
      ];

      systemd.services.test-keyboard = {
        wantedBy = [ "multi-user.target" ];
        after = [ "systemd-modules-load.service" ];
        serviceConfig.ExecStart = lib.getExe keyboard;
      };

      systemd.user.services.test-wev = {
        requires = [ "stardust-xr-wayland-service.service" ];
        after = [ "stardust-xr-wayland-service.service" ];
        script = "${lib.getExe pkgs.stardust-xr-gravity} 0 0 -0.5 ${wev}";
        environment = {
          DISPLAY = "";
          WAYLAND_DISPLAY = "wayland-stardust";
        };
      };

      systemd.user.services.test-input-pipeline = {
        requires = [ "stardust-xr-server.service" ];
        after = [ "stardust-xr-server.service" ];
        serviceConfig.ExecStart = pipeline;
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

      KEYS = ("s", "x", "r")
      KEYBOARD = "stardust-test-keyboard"

      def user(command: str) -> str:
          return machine.succeed(f"systemctl --user -M alice@.host {command}")

      def wev_journal() -> str:
          return machine.succeed("journalctl --no-pager -o cat _UID=${uid} _SYSTEMD_USER_UNIT=test-wev.service")

      def type_keys() -> None:
          machine.succeed(f"printf '%s\\n' {' '.join(f'KEY_{key.upper()}' for key in KEYS)} > /run/test-keyboard")
          machine.sleep(2)

      start_all()
      machine.succeed("loginctl enable-linger alice")
      machine.wait_for_x()
      machine.wait_for_unit("test-keyboard.service")
      machine.wait_until_succeeds(f"libinput list-devices | grep -F '{KEYBOARD}'")
      machine.wait_until_succeeds("test -S /run/user/${uid}/wayland-stardust", timeout=timedelta(minutes=2))
      user("start test-wev.service")

      with subtest("Flatland shows the key-logging Wayland client"):
          validation_processes = capture_validation_processes(machine, SERVER, WAYLAND_SERVICE)

          def checker_shown(_: bool) -> bool:
              machine.screenshot("screen")
              return checker_visible(Path(machine.out_dir) / "screen.png")

          retry(checker_shown, timeout=timedelta(minutes=3))

      with subtest("The virtual keyboard is visible to libinput and hidden from X"):
          listing = machine.succeed("libinput list-devices")
          device = libinput_device(listing, KEYBOARD)
          assert device is not None and seat0_keyboard(device), f"libinput has no seat0 keyboard {KEYBOARD}:\n{listing}"
          x_devices = machine.succeed("su - alice -c 'DISPLAY=:0 xinput list --name-only'")
          print(x_devices)
          assert not lists_device(x_devices, KEYBOARD), f"X lists {KEYBOARD}"

      with subtest("Without eclipse and simular, typed keys do not reach the Wayland client"):
          type_keys()
          assert key_events(wev_journal()) == 0, "wev saw keys with the input pipeline stopped"

      with subtest("Keys typed on the virtual keyboard reach the Wayland client through eclipse and simular"):
          user("start test-input-pipeline.service")
          machine.sleep(5)
          user("is-active test-input-pipeline.service")

          def keys_typed(_: bool) -> bool:
              type_keys()
              journal = wev_journal()
              print(f"keys seen by wev: {typed_keys(journal)}")
              return keys_arrived(journal, KEYS)

          retry(keys_typed, timeout=timedelta(minutes=3))

      with subtest("The server and the Wayland service run the Vulkan validation layer without any validation message"):
          assert_validation_clean(machine, "${uid}", validation_processes)
    '';
}
