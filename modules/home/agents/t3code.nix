{
  config,
  lib,
  pkgs,
  osConfig,
  apiKeyWrapper,
  ...
}:
let
  cfg = config.services.t3code;
  nebula = osConfig.sgiath.nebula;

  # Nebula encrypts the overlay, so the nightly's trusted-networks patch lets
  # peer links use plain http there (packages/t3code-nightly). Host names are
  # listed exactly because common/nebula.nix pins them in /etc/hosts; a
  # wildcard would also trust names only DNS answers for. The CLI links too
  # (`t3 environment link`), so shells get it as well as the service.
  trustedNetworks = lib.concatStringsSep "," (
    [
      nebula.cidr4
      nebula.cidr6
    ]
    ++ lib.concatMap (name: [
      "${name}.${nebula.domain}"
      "${name}.${nebula.localDomain}"
    ]) (lib.attrNames nebula.peers)
  );

  # `t3 pair` builds its QR code from the address the running server
  # recorded in server-runtime.json and has no public-URL setting, so the
  # wrapper keeps the minted token and re-renders it for `publicUrl`.
  cli =
    if cfg.publicUrl == null then
      cfg.package
    else
      pkgs.writeShellApplication {
        name = "t3";
        runtimeInputs = [
          pkgs.gnused
          pkgs.qrencode
        ];
        text = ''
          t3=${cfg.package}/bin/t3
          if [[ ''${1-} != pair ]]; then
            exec "$t3" "$@"
          fi
          for arg in "$@"; do
            case $arg in
              --tailscale* | --help | -h | --wizard | --completions*) exec "$t3" "$@" ;;
            esac
          done

          out=$("$t3" "$@" 2>&1) || {
            printf '%s\n' "$out" >&2
            exit 1
          }
          token=$(sed -n 's/^Token: //p' <<<"$out")
          if [[ -z $token ]]; then
            printf '%s\n' "$out"
            exit
          fi
          url=${lib.escapeShellArg cfg.publicUrl}/pair#token=$token

          printf 'Pairing through %s.\n\n' ${lib.escapeShellArg cfg.publicUrl}
          qrencode -t ANSIUTF8 -m 2 "$url"
          printf '\nPairing URL: %s\nToken: %s\n' "$url" "$token"
          sed -n '/^Expires: /p' <<<"$out"
        '';
      };
in
{
  options.services.t3code = {
    enable = lib.mkEnableOption "T3 Code background server";

    channel = lib.mkOption {
      type = lib.types.enum [
        "stable"
        "nightly"
      ];
      default = "stable";
      description = "Release channel for the T3 Code CLI and desktop app: llm-agents source builds, or the prebuilt upstream nightlies pinned in `packages/t3code-nightly`.";
    };

    package = lib.mkOption {
      type = lib.types.package;
      default = if cfg.channel == "nightly" then pkgs.sgiath.t3code-nightly else pkgs.llm-agents.t3code;
      defaultText = lib.literalExpression "pkgs.llm-agents.t3code, or pkgs.sgiath.t3code-nightly on the nightly channel";
      description = "T3 Code CLI package providing the `t3` binary.";
    };

    desktopPackage = lib.mkOption {
      type = lib.types.package;
      default =
        if cfg.channel == "nightly" then
          pkgs.sgiath.t3code-nightly-desktop
        else
          pkgs.llm-agents.t3code-desktop;
      defaultText = lib.literalExpression "pkgs.llm-agents.t3code-desktop, or pkgs.sgiath.t3code-nightly-desktop on the nightly channel";
      description = "T3 Code desktop app, installed with the desktop role.";
    };

    host = lib.mkOption {
      type = lib.types.str;
      # Never a wildcard: the server must not answer outside the overlay.
      default = nebula.peers.${osConfig.networking.hostName}.ip4;
      defaultText = lib.literalExpression "osConfig.sgiath.nebula.peers.\${hostName}.ip4";
      description = "Interface to bind; this host's Nebula address by default.";
    };

    port = lib.mkOption {
      type = lib.types.port;
      default = 3773;
      description = "HTTP/WebSocket port for the T3 Code server.";
    };

    publicUrl = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      # Not the .dev name: the desktop app would upgrade it to https.
      default = "http://${osConfig.networking.hostName}.${nebula.localDomain}:${toString cfg.port}";
      defaultText = lib.literalExpression ''"http://''${hostName}.''${osConfig.sgiath.nebula.localDomain}:''${toString port}"'';
      description = "Origin apps reach this server at; `t3 pair` prints its QR code and pairing URL for it instead of the listen address.";
    };

    extraArgs = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [ ];
      description = "Extra arguments passed to `t3 start`.";
    };
  };

  config = lib.mkMerge [
    (lib.mkIf config.sgiath.agents.enable {
      home.packages = [
        cli
      ]
      ++ lib.optionals config.sgiath.roles.desktop.enable [
        cfg.desktopPackage
      ];
    })

    # Device hub and agent device access otherwise `npm install` these into
    # ~/.t3/tools on first use; the nightly pins their versions.
    (lib.mkIf (config.sgiath.agents.enable && cfg.channel == "nightly") (
      let
        targets = map (tool: {
          path = ".t3/tools/${tool.pname}/${tool.version}";
          source = "${tool}/${tool.pname}/${tool.version}";
        }) pkgs.sgiath.t3code-nightly-device-tools.tools;
      in
      {
        home.file = lib.listToAttrs (map (t: lib.nameValuePair t.path { inherit (t) source; }) targets);

        # Linking fails on a directory T3 already installed there itself.
        home.activation.t3codeDeviceTools = lib.hm.dag.entryBefore [ "checkLinkTargets" ] ''
          for dir in ${lib.concatMapStringsSep " " (t: ''"$HOME"/${lib.escapeShellArg t.path}'') targets}; do
            if [[ -d $dir && ! -L $dir ]]; then
              run rm -rf $VERBOSE_ARG "$dir"
            fi
          done
        '';
      }
    ))

    (lib.mkIf (config.sgiath.agents.enable && config.sgiath.roles.desktop.enable) {
      wayland.windowManager.hyprland.settings.bind = [
        {
          _args = [
            "SUPER + D"
            (lib.generators.mkLuaInline ''hl.dsp.global("com.t3tools.T3Code:capture-window")'')
          ];
        }
      ];
    })

    # The desktop app would start its own server on ~/.t3/userdata, which the
    # user service below already owns, and fail; it connects to that server
    # instead (paired once). The rest of the file stays app-owned.
    (lib.mkIf (cfg.enable && config.sgiath.agents.enable && config.sgiath.roles.desktop.enable) {
      home.activation.t3codeDesktopUsesService = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
        settings="$HOME/.t3/userdata/desktop-settings.json"
        current='{}'
        [[ -f $settings ]] && current=$(cat "$settings")
        if [[ $(${lib.getExe pkgs.jq} .localEnvironmentEnabled <<<"$current") != false ]]; then
          run mkdir -p "$(dirname "$settings")"
          ${lib.getExe pkgs.jq} -c '.localEnvironmentEnabled = false' <<<"$current" | run tee "$settings" >/dev/null
        fi
      '';
    })

    (lib.mkIf cfg.enable {
      home.packages = [ cli ];
      home.sessionVariables.T3CODE_TRUSTED_NETWORKS = trustedNetworks;

      # T3 starts each agent in its own transient t3code-<provider>-<id>.scope, outside
      # the service below and without limits. Cap each one so a runaway command
      # is killed inside its agent instead of taking down the desktop.
      xdg.configFile."systemd/user/t3code-.scope.d/50-limits.conf".text = ''
        [Scope]
        MemoryMax=50%
        MemorySwapMax=8G
        TasksMax=8192
      '';

      systemd.user.services.t3code = {
        Unit = {
          Description = "T3 Code server";
          After = [ "network-online.target" ];
          Wants = [ "network-online.target" ];
        };

        Service = {
          # `start --no-browser` rather than `serve`: serve prints a pairing
          # token on every launch. `start` still logs a one-time pairing URL
          # at info level, so cap the log level to keep it out of the journal.
          ExecStart = "${lib.getExe apiKeyWrapper} ${lib.getExe cfg.package} ${
            lib.escapeShellArgs (
              [
                "start"
                "--no-browser"
                "--log-level"
                "warn"
                "--host"
                cfg.host
                "--port"
                (toString cfg.port)
              ]
              ++ cfg.extraArgs
            )
          }";
          WorkingDirectory = config.home.homeDirectory;
          Environment = [
            "HOME=${config.home.homeDirectory}"
            "PATH=/run/wrappers/bin:${config.home.profileDirectory}/bin:/run/current-system/sw/bin"
            # Web mode defaults to registering the cwd (home) as a project and
            # opening an empty thread in it on every start.
            "T3CODE_AUTO_BOOTSTRAP_PROJECT_FROM_CWD=false"
            "T3CODE_TRUSTED_NETWORKS=${trustedNetworks}"
          ];
          KillMode = "mixed";
          # `t3 start` exits 130 on graceful shutdown; avoid marking stops as failures.
          SuccessExitStatus = 130;
          # Contain runaway child/thread storms inside the t3code cgroup so they
          # cannot trigger host-wide OOM kills across desktop apps.
          TasksMax = 1024;
          MemoryHigh = "65%";
          MemoryMax = "80%";
          # Also covers boot: a user unit cannot order after nebula, so the
          # listen on the overlay address fails until the interface is up.
          Restart = "always";
          RestartSec = 5;
          UMask = "0077";
        };

        Install.WantedBy = [ "default.target" ];
      };
    })
  ];
}
