{
  config,
  lib,
  pkgs,
  ...
}:
let
  aspellEnv = pkgs.aspellWithDicts (dicts: [ dicts.en ]);
  passBin = lib.getExe config.programs.password-store.package;

  # Upstream defaults to the kernel keyring, which denies access here; use the
  # Secret Service (pass-secret-service from common/base.nix) instead.
  protonPassCli = pkgs.symlinkJoin {
    pname = "proton-pass-cli";
    inherit (pkgs.proton-pass-cli) version;
    paths = [ pkgs.proton-pass-cli ];
    nativeBuildInputs = [ pkgs.makeWrapper ];
    postBuild = ''
      wrapProgram $out/bin/pass-cli --set-default PROTON_PASS_LINUX_KEYRING dbus
    '';
    meta.mainProgram = "pass-cli";
  };
in
{
  config = lib.mkIf config.sgiath.programs.email.enable {
    home = {
      packages = with pkgs; [
        aspellEnv
        protonmail-desktop
        protonmail-bridge
        sgiath.proton-cal
        proton-vpn
        proton-pass
        protonPassCli
        proton-authenticator
      ];

      file = {
        ".aspell.conf".text = ''
          dict-dir ${aspellEnv}/lib/aspell
          data-dir ${aspellEnv}/lib/aspell
        '';

        ".signature".text = ''
          Filip Vavera
          https://sgiath.dev

          GPG fingerprint:
          B166 3624 D093 688E D5C3 296B 70F9 C7DE 34CB 3BC8

          Why is HTML email a security nightmare? See https://useplaintext.email/
        '';
      };
    };

    accounts.email.accounts.proton = {
      primary = true;
      address = "FilipVavera@sgiath.dev";
      realName = "Filip Vavera";
      userName = "FilipVavera@sgiath.dev";
      aliases = [
        "FilipVavera@pm.me"
        "sgiath@sgiath.dev"
      ];
      # pass insert mail/proton-bridge
      passwordCommand = [
        passBin
        "show"
        "mail/proton-bridge"
      ];
      imap = {
        host = "127.0.0.1";
        port = 1143;
        authentication = "plain";
        tls.enable = true;
        tls.useStartTls = true;
      };
      smtp = {
        host = "127.0.0.1";
        port = 1025;
        authentication = "plain";
        tls.enable = true;
        tls.useStartTls = true;
      };
      folders = {
        inbox = "INBOX";
        sent = "Sent";
        drafts = "Drafts";
        trash = "Trash";
      };
      gpg = {
        key = "0x70F9C7DE34CB3BC8";
        signByDefault = true;
        encryptByDefault = true;
      };
      aerc = {
        enable = true;
        extraAccounts = {
          signature-file = "${config.home.homeDirectory}/.signature";
          check-mail = "5m";
          cache-headers = true;
          pgp-self-encrypt = true;
          pgp-attach-key = true;
        };
      };
      himalaya = {
        enable = true;
        # Himalaya 2.2 has only rustls, which rejects Bridge's self-signed certificate
        # (CaUsedAsEndEntity). Bridge listens on loopback only, so talk to it without
        # STARTTLS. Drop this when Bridge serves a leaf certificate or Himalaya gains
        # native-tls.
        settings = {
          imap.starttls = false;
          smtp.starttls = false;
        };
      };
    };

    # Scriptable mail client for agents (the travel assistant reads travel@sgiath.dev).
    programs.himalaya.enable = true;

    # Headless Bridge on 127.0.0.1:1143/1025 for himalaya. It shares one vault with
    # the GUI (`protonmail-bridge --cli` for login), and only one can run at a time:
    # stop this service first. Keys live in the Secret Service (pass-secret-service).
    systemd.user.services.protonmail-bridge = {
      Unit = {
        Description = "Proton Mail Bridge";
        After = [ "dbus.socket" ];
      };
      Service = {
        ExecStart = "${lib.getExe pkgs.protonmail-bridge} --noninteractive";
        Restart = "on-failure";
        RestartSec = 10;
      };
      Install.WantedBy = [ "default.target" ];
    };

    # Launch once per graphical session, never during Home Manager activation.
    # DefaultDependencies=false avoids the implicit Before=timers.target ->
    # basic.target -> graphical-session.target ordering cycle with After=.
    systemd.user.timers.protonmail-desktop = {
      Unit = {
        Description = "Launch Proton Mail at login";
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
    };

    systemd.user.services.protonmail-desktop = {
      Unit = {
        Description = "Proton Mail";
        X-SwitchMethod = "keep-old";
        PartOf = [ "graphical-session.target" ];
        After = [ "graphical-session.target" ];
      };
      Service = {
        ExecStart = lib.getExe pkgs.protonmail-desktop;
        Slice = "app.slice";
      };
    };

    wayland.windowManager.hyprland.settings = {
      window_rule = [
        {
          match.title = "Proton Mail";
          workspace = "9 silent";
          no_initial_focus = true;
        }
      ];
    };
  };
}
