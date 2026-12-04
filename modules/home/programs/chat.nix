{
  config,
  lib,
  osConfig,
  pkgs,
  ...
}:
let
  cinnyOrigin = "https://chat.sgiath.dev";
  cinnyUrl = "${cinnyOrigin}/";
  cinnyAppClass = "chrome-chat.sgiath.dev__-Default";
  cinnyNativeHostName = "dev.sgiath.cinny_open";
  cinnyOpenEventName = "cinny-open-external";
  # Public RSA SPKI key (private key discarded) solely to pin the unpacked
  # extension ID so the profile's NativeMessagingHosts manifest only allows it.
  cinnyExtensionKey = "MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAtnlCCPxC90mo7ZGZngwmB9xl9ANbMWE0AF0XRpvW5Nbn1Bho/d0QK+BVDD0TPAcSpoaXDTcUqtLZbCmcl81mF31Lp95Dc4msnjGUaiDU+WQf3kt3uKN9wb40BSFWN+oX20ToAylmnEet5sVkqZ4aZqKsPV7veXW3Sv6zj/slpRdou/lfwT3mBId/d4usKnyLpYK8basoRSMYR3f+pimZQXQOmCB4fe2KmMX+PbSW6/rVDbRSDelJF1GAj0sBMSrazx3F2omdDqfMHqQg9qA4jX8Agc5NBLGAtnHuk9jjy3scJ8Gqrmg3BskRJMKrQ9Izj7JCUTSf2oBqZUw8LmF58wIDAQAB";
  cinnyExtensionId = "cmlhhaiggfcjdoblookcihccmaehfknn";

  # Native messaging host for the dedicated Cinny profile; unit tests run in
  # the build. Launches `gio open` in a transient app.slice unit so the system
  # browser gets the clean graphical session env, reports real launch failures,
  # and never shares cinny.service's cgroup.
  cinnyOpenExternal = pkgs.runCommandLocal "cinny-open-external" { } ''
    PYTHONDONTWRITEBYTECODE=1 ${lib.getExe pkgs.python3} -I -m unittest discover \
      -s ${./cinny} -t ${./cinny}
    install -Dm755 ${./cinny/open_external.py} $out/bin/cinny-open-external
    sed -i '1c#!${lib.getExe pkgs.python3} -I' $out/bin/cinny-open-external
    substituteInPlace $out/bin/cinny-open-external \
      --replace-fail '@systemdRun@' ${lib.escapeShellArg (lib.getExe' pkgs.systemd "systemd-run")} \
      --replace-fail '@gio@' ${lib.escapeShellArg (lib.getExe' pkgs.glib.bin "gio")}
  '';

  cinnyExtensionManifest = (pkgs.formats.json { }).generate "cinny-open-external-manifest.json" {
    manifest_version = 3;
    name = "Cinny External Link Opener";
    version = "1.0.0";
    description = "Open external links in the default browser and allow notifications for Cinny";
    key = cinnyExtensionKey;
    permissions = [
      "contentSettings"
      "nativeMessaging"
      "storage"
      "tabs"
      "webNavigation"
    ];
    background.service_worker = "background.js";
    content_scripts = [
      {
        matches = [ "${cinnyOrigin}/*" ];
        js = [ "page_hook.js" ];
        run_at = "document_start";
        world = "MAIN";
      }
      {
        matches = [ "${cinnyOrigin}/*" ];
        js = [
          "url_policy.js"
          "content.js"
        ];
        run_at = "document_start";
        world = "ISOLATED";
      }
    ];
  };

  cinnyOpenExternalExtension = pkgs.runCommandLocal "cinny-open-external-extension" { } ''
    mkdir -p $out
    cp ${cinnyExtensionManifest} $out/manifest.json
    cp ${./cinny/extension/url_policy.js} $out/url_policy.js
    cp ${./cinny/extension/page_hook.js} $out/page_hook.js
    cp ${./cinny/extension/content.js} $out/content.js
    cp ${./cinny/extension/background.js} $out/background.js
    substituteInPlace $out/url_policy.js \
      --replace-fail '@cinnyOrigin@' ${lib.escapeShellArg cinnyOrigin}
    substituteInPlace $out/page_hook.js \
      --replace-fail '@cinnyOrigin@' ${lib.escapeShellArg cinnyOrigin} \
      --replace-fail '@openEventName@' ${lib.escapeShellArg cinnyOpenEventName}
    substituteInPlace $out/content.js \
      --replace-fail '@openEventName@' ${lib.escapeShellArg cinnyOpenEventName}
    substituteInPlace $out/background.js \
      --replace-fail '@nativeHostName@' ${lib.escapeShellArg cinnyNativeHostName}
  '';

  cinnyNativeHostManifestJson = (pkgs.formats.json { }).generate "${cinnyNativeHostName}.json" {
    name = cinnyNativeHostName;
    description = "Open external links from Cinny in the default browser";
    path = "${cinnyOpenExternal}/bin/cinny-open-external";
    type = "stdio";
    allowed_origins = [ "chrome-extension://${cinnyExtensionId}/" ];
  };

  cinnyNativeHostManifest = pkgs.runCommandLocal "${cinnyNativeHostName}.json" { } ''
    cp ${cinnyNativeHostManifestJson} $out
    PYTHONDONTWRITEBYTECODE=1 \
      CINNY_EXTENSION_DIR=${cinnyOpenExternalExtension} \
      CINNY_NATIVE_MANIFEST=$out \
      ${lib.getExe pkgs.python3} -I -m unittest discover \
      -s ${./cinny} -t ${./cinny} -k BuiltManifestContractTest
  '';

  # Dedicated Chromium profile + app mode so Cinny stays isolated from the main
  # browser profile, keeps its own E2EE store, and avoids cinny-desktop's
  # WebKitGTK bugs (clipboard image paste, drag-and-drop, MatrixRTC).
  # Without --class, the app window gets the URL-derived app_id (cinnyAppClass).
  # The bundled extension + profile-local native host forward external HTTP(S)
  # links to `gio open` so they open in the default browser instead of this
  # profile, and grant desktop notifications for Cinny's exact origin without
  # needing an address-bar prompt in --app mode. Autoplay is allowed so Cinny's
  # own notification chime works from login. Single-instance focus prevents
  # opening a second Cinny window against the same IndexedDB crypto store.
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
          --autoplay-policy=no-user-gesture-required
          --load-extension=${lib.escapeShellArg "${cinnyOpenExternalExtension}"}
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

        # An auxiliary window (e.g. DevTools or auth popup) kept the profile alive
        # after Cinny closed: send one IPC reopen while holding the non-blocking
        # lock until the window maps.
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

    xdg.dataFile."cinny-browser/NativeMessagingHosts/${cinnyNativeHostName}.json".source =
      cinnyNativeHostManifest;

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
