{
  config,
  lib,
  osConfig,
  pkgs,
  ...
}:
let
  cinnyUrl = "https://chat.sgiath.dev/";
  cinnyAppClass = "chrome-chat.sgiath.dev__-Default";
  # Dedicated Chromium profile + app mode so Cinny stays isolated from the main
  # browser profile, keeps its own E2EE store, and avoids cinny-desktop's
  # WebKitGTK bugs (clipboard image paste, drag-and-drop, MatrixRTC).
  # Without --class, the app window gets the URL-derived app_id (cinnyAppClass)
  # while external links open as regular chromium-browser windows instead of
  # landing in workspace 10. Single-instance focus prevents opening a second
  # Cinny window against the same IndexedDB crypto store.
  cinnyApp =
    pkgs.runCommand "cinny"
      {
        meta.mainProgram = "cinny";
      }
      ''
        mkdir -p $out/bin
        cat > $out/bin/cinny <<'EOF'
        #!${pkgs.runtimeShell}
        set -euo pipefail

        app_class=${lib.escapeShellArg cinnyAppClass}
        profile_dir=${lib.escapeShellArg "${config.xdg.dataHome}/cinny-browser"}
        runtime_dir="''${XDG_RUNTIME_DIR:-/tmp}"
        lock_file="$runtime_dir/cinny-launch.lock"
        pid_file="$runtime_dir/cinny-launch.pid"
        hyprctl=${lib.escapeShellArg (lib.getExe' osConfig.programs.hyprland.package "hyprctl")}
        jq=${lib.escapeShellArg (lib.getExe pkgs.jq)}
        flock=${lib.escapeShellArg (lib.getExe' pkgs.util-linux "flock")}
        grep=${lib.escapeShellArg (lib.getExe pkgs.gnugrep)}
        readlink=${lib.escapeShellArg (lib.getExe' pkgs.coreutils "readlink")}
        sleep=${lib.escapeShellArg (lib.getExe' pkgs.coreutils "sleep")}
        chromium=${lib.escapeShellArg (lib.getExe config.programs.chromium.finalPackage)}
        chromium_args=(
          --user-data-dir="$profile_dir"
          --webrtc-ip-handling-policy=default_public_and_private_interfaces
          --app=${lib.escapeShellArg cinnyUrl}
        )

        focus_in_clients() {
          local addr
          addr="$("$jq" -r --arg cls "$app_class" 'first(.[] | select(.class == $cls) | .address) // empty' <<<"$1")"
          [[ -n "$addr" ]] || return 1
          "$hyprctl" dispatch focuswindow "address:$addr" >/dev/null
        }

        pid_matches_profile() {
          local pid="$1"
          [[ "$pid" =~ ^[0-9]+$ && -r "/proc/$pid/cmdline" ]] || return 1
          "$grep" -zFq -- "--user-data-dir=$profile_dir" "/proc/$pid/cmdline" 2>/dev/null \
            || "$grep" -zFq -- "$0" "/proc/$pid/cmdline" 2>/dev/null
        }

        profile_pid() {
          local cand target
          for cand in \
            "$(target="$("$readlink" "$profile_dir/SingletonLock" 2>/dev/null || true)"; printf '%s' "''${target##*-}")" \
            "$(if [[ -r "$pid_file" ]]; then read -r p < "$pid_file" || true; printf '%s' "$p"; fi)"; do
            if pid_matches_profile "$cand"; then
              printf '%s\n' "$cand"
              return 0
            fi
          done
          return 1
        }

        wait_for_window() {
          local watch_pid="''${1:-}" watch_child="''${2:-}" c
          for ((i = 0; i < 50; i++)); do
            if c="$("$hyprctl" -j clients 2>/dev/null)" && focus_in_clients "$c"; then
              return 0
            fi
            if [[ -n "$watch_pid" ]] && ! pid_matches_profile "$watch_pid" \
              && { [[ -z "$watch_child" ]] || ! kill -0 "$watch_child" 2>/dev/null; }; then
              return 1
            fi
            "$sleep" 0.1
          done
          return 1
        }

        if [[ -n "''${HYPRLAND_INSTANCE_SIGNATURE:-}" ]]; then
          if clients="$("$hyprctl" -j clients 2>/dev/null)" && focus_in_clients "$clients"; then
            exit 0
          fi
        fi

        # Non-blocking lock: never queue a second request behind a launch/reopen.
        exec 9>"$lock_file"
        if ! "$flock" -n 9; then
          exit 0
        fi

        running_pid=""
        if [[ -n "''${HYPRLAND_INSTANCE_SIGNATURE:-}" ]]; then
          # Decide both "already open" and "only external windows open" from one
          # snapshot so a newly mapped Cinny window cannot trigger a second --app.
          clients="$("$hyprctl" -j clients 2>/dev/null)" || {
            echo "cinny: failed to query Hyprland clients" >&2
            exit 1
          }
          if focus_in_clients "$clients"; then
            exit 0
          fi
          if running_pid="$(profile_pid)"; then
            if ! "$jq" -e --argjson pid "$running_pid" 'any(.[]; .pid == $pid)' <<<"$clients" >/dev/null; then
              if wait_for_window "$running_pid"; then
                exit 0
              fi
              echo "cinny: Chromium profile process $running_pid did not open a Cinny window" >&2
              exit 1
            fi
          fi
        elif running_pid="$(profile_pid)"; then
          echo "cinny: profile already in use by PID $running_pid and HYPRLAND_INSTANCE_SIGNATURE is unset" >&2
          exit 1
        fi

        if [[ -z "$running_pid" ]]; then
          printf '%s\n' "$$" > "$pid_file"
          exec 9>&-
          exec "$chromium" "''${chromium_args[@]}" "$@"
        fi

        # External-link window kept the profile alive after Cinny closed: send one
        # IPC reopen while holding the non-blocking lock until the window maps.
        "$chromium" "''${chromium_args[@]}" "$@" 9>&- &
        child=$!
        mapped=0
        if wait_for_window "$running_pid" "$child"; then
          mapped=1
        fi
        if kill -0 "$child" 2>/dev/null; then
          printf '%s\n' "$child" > "$pid_file"
          exec 9>&-
          wait "$child"
          exit 0
        fi
        wait "$child"
        if ((mapped == 1)); then
          exit 0
        fi
        echo "cinny: timed out waiting for reopened Cinny window" >&2
        exit 1
        EOF
        chmod +x $out/bin/cinny

        for size in 48 96 144 192 256 384 512; do
          install -Dm644 \
            ${pkgs.cinny-unwrapped}/public/android/android-chrome-''${size}x''${size}.png \
            "$out/share/icons/hicolor/''${size}x''${size}/apps/cinny.png"
        done
      '';
in
{
  config = lib.mkIf config.sgiath.programs.chat.enable {
    assertions = [
      {
        assertion = config.programs.chromium.enable;
        message = "sgiath.programs.chat requires programs.chromium.enable for Cinny";
      }
      {
        assertion = osConfig.programs.hyprland.enable;
        message = "sgiath.programs.chat requires programs.hyprland.enable for Cinny";
      }
    ];

    home.packages = [
      cinnyApp
    ]
    ++ (with pkgs; [
      slack
      telegram-desktop
      signal-desktop
      simplex-chat-desktop
      gajim
      fluffychat
    ]);

    xdg.desktopEntries.cinny = {
      name = "Cinny";
      comment = "Matrix web client";
      exec = lib.getExe cinnyApp;
      icon = "cinny";
      categories = [
        "Network"
        "InstantMessaging"
      ];
      settings = {
        StartupWMClass = cinnyAppClass;
      };
    };

    # Launch once per graphical session, never during Home Manager activation.
    # DefaultDependencies=false avoids the implicit Before=timers.target ->
    # basic.target -> graphical-session.target ordering cycle with After=.
    systemd.user.timers = lib.genAttrs [ "slack" "signal-desktop" "cinny" ] (name: {
      Unit = {
        Description = "Launch ${name} at login";
        DefaultDependencies = false;
        Conflicts = [ "shutdown.target" ];
        Before = [ "shutdown.target" ];
        PartOf = [ "graphical-session.target" ];
        After = [ "graphical-session.target" ];
        RefuseManualStart = true;
      };
      Timer = {
        OnActiveSec = "1s";
        AccuracySec = "1s";
      };
      Install.WantedBy = [ "graphical-session.target" ];
    });

    systemd.user.services = {
      slack = {
        Unit = {
          Description = "Slack";
          X-SwitchMethod = "keep-old";
          PartOf = [ "graphical-session.target" ];
          After = [ "graphical-session.target" ];
        };
        Service = {
          ExecStart = lib.getExe pkgs.slack;
          Slice = "app.slice";
        };
      };

      signal-desktop = {
        Unit = {
          Description = "Signal";
          X-SwitchMethod = "keep-old";
          PartOf = [ "graphical-session.target" ];
          After = [ "graphical-session.target" ];
        };
        Service = {
          ExecStart = lib.getExe pkgs.signal-desktop;
          Slice = "app.slice";
        };
      };

      cinny = {
        Unit = {
          Description = "Cinny";
          X-SwitchMethod = "keep-old";
          PartOf = [ "graphical-session.target" ];
          After = [ "graphical-session.target" ];
        };
        Service = {
          ExecStart = lib.getExe cinnyApp;
          Slice = "app.slice";
        };
      };
    };

    wayland.windowManager.hyprland = {
      # workspace 10 is dedicated to communication apps, kept as one tab group
      settings.window_rule =
        map
          (class: {
            match.class = class;
            workspace = "10 silent";
            no_initial_focus = true;
            group = "set";
          })
          [
            "slack"
            "WebCord"
            "signal"
            "org.telegram.desktop"
            "Hexchat"
            "fluffychat"
            "Element"
            "^chrome-chat\\.sgiath\\.dev__-Default$"
          ];

      # Hyprland only auto-groups into the focused window's group, so windows
      # opened silently on workspace 10 each become their own single-window
      # group. Merge every tiled window that lands there into the existing one.
      extraConfig = ''
        hl.on("window.open", function(window)
          local ws = window.workspace
          if not ws or ws.id ~= 10 or window.floating then
            return
          end
          for _, group in ipairs(ws:get_groups()) do
            if group ~= window.group then
              group:add(window)
              return
            end
          end
        end)
      '';
    };
  };
}
