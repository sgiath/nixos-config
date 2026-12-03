{
  config,
  lib,
  pkgs,
  ...
}:
let
  # sshd on these hosts has the ML-DSA-44 + Ed25519 host key that OpenSSH
  # generates by default since 10.6; the public halves are in secrets/.
  pqHosts = [
    "ceres"
    "vesta"
    "hygiea"
  ];
  hostNames = host: [
    host
    "${host}.nebula.internal"
    "${host}.nebula.sgiath.dev"
  ];
in
{
  config = lib.mkMerge [
    {
      # No host uses kernel SCTP, and its unpatched send-path use-after-free
      # (nginx2root) gives any local process root. Ungated so Hygiea, which
      # does not set sgiath.enable, gets it too. The blacklist stops socket()
      # autoloading; install also refuses an explicit modprobe. See
      # UPSTREAM-WORKAROUNDS.md#sctp-module-block.
      boot = {
        blacklistedKernelModules = [ "sctp" ];
        extraModprobeConfig = ''
          install sctp ${pkgs.coreutils}/bin/false
        '';
      };
    }

    (lib.mkIf config.sgiath.enable {
      security = {
        sudo = {
          enable = true;
          wheelNeedsPassword = false;
        };

        doas = {
          enable = true;
          wheelNeedsPassword = false;
        };
      };

      environment.shellAliases.sudo = "doas";

      services = {
        openssh = {
          enable = true;
          settings = {
            PermitRootLogin = "no";
            PasswordAuthentication = false;
          };
        };
      };

      programs.ssh = {
        ciphers = [
          "chacha20-poly1305@openssh.com"
          "aes256-gcm@openssh.com"
          "aes128-gcm@openssh.com"
          "aes256-ctr"
          "aes192-ctr"
          "aes128-ctr"
        ];
        macs = [
          "hmac-sha2-512-etm@openssh.com"
          "hmac-sha2-256-etm@openssh.com"
          "umac-128-etm@openssh.com"
          "hmac-sha2-512"
          "hmac-sha2-256"
          "umac-128@openssh.com"
        ];

        # OpenSSH 10.6 orders ssh-ed25519 before ssh-mldsa44-ed25519 in its
        # default HostKeyAlgorithms, so a client that also knows a host's
        # Ed25519 key (any ~/.ssh/known_hosts written before this) would keep
        # authenticating it with Ed25519 alone. Drop this block once upstream
        # prefers the hybrid.
        extraConfig = ''
          Host ${lib.concatStringsSep " " (lib.concatMap hostNames pqHosts)}
            HostKeyAlgorithms ssh-mldsa44-ed25519
        '';

        # Hosts reach each other unattended (CrazyEgg home repository sync,
        # home/bin/inbox peers, `update` probing and deploying over Nebula,
        # Ceres pruning the offsite backup on Hygiea), so their host keys are
        # known up front.
        knownHosts =
          lib.genAttrs pqHosts (host: {
            hostNames = hostNames host;
            publicKeyFile = ../../../secrets + "/${host}-ssh-host.pub";
          })
          // {
            pallas = {
              hostNames = hostNames "pallas";
              publicKey = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIIIJi+z7rA4XFNVKVqJhoX+cRJ/LORCSZ6pYPoZ9p3Vc";
            };
          };
      };
    })
  ];
}
