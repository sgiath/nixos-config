{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.services.cloudflare-warp;
  dynamicDns = config.networking.networkmanager.enable;
  useResolvconf = config.networking.resolvconf.enable;

  # The hostnames CrazyEgg's device profile routes through WARP (Include mode,
  # `warp-cli settings`). WARP adds a route for a name only when its own DNS
  # proxy answers it, so these zones go to the proxy and everything else stays
  # on the Pi-holes. Keep the list in step with the profile.
  warpZones = [
    "crazyegg.com"
    "crazyeggstaging.com"
    "crazyegg.cloudflareaccess.com"
    "accounts.google.com"
  ];
  # The proxy listens only while WARP is connected; the zones then fall
  # through to the Pi-holes.
  warpResolvers = [
    "127.0.2.2"
    "127.0.2.3"
  ];
  # Loopback-only forwarder tracking NetworkManager's /run/NetworkManager/resolv.conf
  # without caching, so CoreDNS and warp-svc's in-memory pre-tunnel upstreams
  # follow network changes and captive portals without reloads or restarts.
  networkDns = "127.0.0.54";
  staticUpstreams = config.sgiath.nebula.resolvers ++ [ "1.1.1.1" ];
  upstreams = config.sgiath.nebula.resolvers ++ lib.optional dynamicDns networkDns ++ [ "1.1.1.1" ];

  # Each upstream gets one second in order: Vesta's Pi-hole first, since
  # Hygiea's lacks the vhost records. No health tracking and no cache, so a
  # recovered server is used again on the next query. dnsmasq cannot do
  # strict-order failover like this (its retries stick to the non-answering
  # server), so CoreDNS owns host split DNS while dnsmasq only fans out to the
  # current network's DHCP resolvers on networkDns.
  forward = servers: ''
    forward . ${lib.concatStringsSep " " servers} {
      policy sequential
      max_fails 0
      read_timeout 1s
      max_connect_attempts ${toString (lib.length servers)}
      failover SERVFAIL REFUSED
    }
  '';

  # warp-svc points /etc/resolv.conf at its proxy and reapplies that whenever
  # the file changes. It gets a private /etc whose resolv.conf names the
  # upstreams directly, which it may rewrite and restore at will. On
  # NetworkManager hosts, networkDns sits third so glibc (3-server cap) still
  # reaches the active network's DHCP DNS during captive-portal checks.
  warpResolvConf = pkgs.writeText "cloudflare-warp-resolv.conf" (
    "search sgiath.dev\n"
    + lib.optionalString dynamicDns "options timeout:1 attempts:1\n"
    + lib.concatMapStrings (ns: "nameserver ${ns}\n") upstreams
  );
  warpStart = pkgs.writeShellScript "cloudflare-warp-start" ''
    ln -s ${warpResolvConf} /etc/resolv.conf
    exec ${cfg.package}/bin/warp-svc
  '';

  # Where CrazyEgg's Linux client-certificate posture check looks, and where
  # their `scripts/zero-trust csr-install` puts the files on other machines.
  clientCertDir = "/etc/warp-client-cert-pilot";
in
{
  options.services.cloudflare-warp.clientCertificate = lib.mkOption {
    type = lib.types.nullOr (
      lib.types.submodule {
        options = {
          certificate = lib.mkOption {
            type = lib.types.str;
            description = "Runtime path of the PEM device certificate CrazyEgg signed.";
          };
          key = lib.mkOption {
            type = lib.types.str;
            description = "Runtime path of the PEM private key the certificate was issued for.";
          };
        };
      }
    );
    default = null;
    description = ''
      Device certificate for CrazyEgg's client-certificate posture check, for
      machines whose firmware reports no usable serial number. warp-svc sees
      the files at ${clientCertDir}/client.pem and client-key.pem in its
      private /etc.
    '';
  };

  config = lib.mkMerge [
    {
      services.cloudflare-warp.enable = lib.mkDefault (
        config.sgiath.enable && config.home-manager.users.sgiath.sgiath.work.crazyegg.warp.enable
      );
    }

    (lib.mkIf cfg.enable {
      # WARP initiates outbound connections to Cloudflare's edge; stateful
      # conntrack permits replies without opening an inbound UDP port on
      # foreign networks.
      services.cloudflare-warp.openFirewall = lib.mkDefault false;

      assertions = [
        {
          assertion = !useResolvconf || dynamicDns;
          message = "services.cloudflare-warp: split DNS supports static resolv.conf hosts and NetworkManager hosts; other resolvconf hosts are not supported";
        }
        {
          assertion = !dynamicDns || config.networking.networkmanager.dns == "default";
          message = "services.cloudflare-warp: NetworkManager hosts must keep networking.networkmanager.dns = \"default\" so /run/NetworkManager/resolv.conf stays populated";
        }
      ];

      # dnsmasq watches /run/NetworkManager/resolv.conf via inotify and exits
      # if the parent directory does not yet exist at startup.
      systemd.tmpfiles.rules = lib.mkIf dynamicDns [
        "d /run/NetworkManager 0755 root root -"
      ];

      systemd.services.cloudflare-warp-network-dns = lib.mkIf dynamicDns {
        description = "Loopback DNS forwarder following NetworkManager upstreams";
        after = [
          "network-pre.target"
          "systemd-tmpfiles-setup.service"
        ];
        before = [
          "coredns.service"
          "cloudflare-warp.service"
        ];
        wantedBy = [ "multi-user.target" ];
        serviceConfig = {
          ExecStart = lib.concatStringsSep " " [
            (lib.getExe pkgs.dnsmasq)
            "--keep-in-foreground"
            "--port=53"
            "--bind-interfaces"
            "--listen-address=${networkDns}"
            "--no-hosts"
            "--cache-size=0"
            "--no-negcache"
            "--all-servers"
            "--dns-loop-detect"
            "--pid-file="
            "--conf-file="
            "--resolv-file=/run/NetworkManager/resolv.conf"
            "--log-facility=-"
          ];
          DynamicUser = true;
          AmbientCapabilities = [ "CAP_NET_BIND_SERVICE" ];
          CapabilityBoundingSet = [ "CAP_NET_BIND_SERVICE" ];
          NoNewPrivileges = true;
          ProtectSystem = "strict";
          ProtectHome = true;
          PrivateTmp = true;
          Restart = "on-failure";
          RestartSec = 2;
        };
      };

      # Keep /run/nscd's directory inode across nscd restarts (such as
      # nixos-rebuild switch) so cloudflare-warp's InaccessiblePaths mount on
      # /run/nscd is not detached.
      systemd.services.nscd.serviceConfig.RuntimeDirectoryPreserve = "yes";

      systemd.services.cloudflare-warp = {
        after = [ "nscd.service" ] ++ lib.optionals dynamicDns [ "cloudflare-warp-network-dns.service" ];
        wants = [ "nscd.service" ] ++ lib.optionals dynamicDns [ "cloudflare-warp-network-dns.service" ];
        serviceConfig = {
          ExecStart = lib.mkForce warpStart;
          ReadWritePaths = lib.mkForce [ cfg.rootDir ];
          TemporaryFileSystem = "/etc";
          BindReadOnlyPaths = [
            "/etc/static"
            "/etc/ssl"
            "/etc/pki"
            "/etc/hosts"
            "/etc/host.conf"
            "/etc/gai.conf"
            "/etc/nsswitch.conf"
            "/etc/os-release"
            "/etc/lsb-release"
            "/etc/machine-id"
            "/etc/passwd"
            "/etc/group"
          ]
          ++ lib.optionals (cfg.clientCertificate != null) [
            "${cfg.clientCertificate.certificate}:${clientCertDir}/client.pem"
            "${cfg.clientCertificate.key}:${clientCertDir}/client-key.pem"
          ];
          # libc would hand WARP's own lookups (its connectivity check) to the
          # host's nsncd, which resolves through the host resolv.conf and never
          # reaches WARP's proxy; WARP then reconnects in a loop.
          InaccessiblePaths = [ "/run/nscd" ];
          # warp-svc writes DEBUG to stdout with no setting to lower it (about
          # 100k journal lines a day on Ceres) and keeps its full log in
          # /var/log/cloudflare-warp, so the journal keeps warnings and errors.
          LogFilterPatterns = "WARN|ERROR|panicked";
        };
      };

      systemd.services.coredns = lib.mkIf dynamicDns {
        after = [ "cloudflare-warp-network-dns.service" ];
        wants = [ "cloudflare-warp-network-dns.service" ];
      };

      services.coredns = {
        enable = true;
        config = ''
          warp-svc:53 {
            bind 127.0.0.1
            errors
            ${forward warpResolvers}
          }

          ${lib.concatStringsSep " " (map (zone: "${zone}:53") warpZones)} {
            bind 127.0.0.1
            errors
            ${forward (warpResolvers ++ upstreams)}
          }

          .:53 {
            bind 127.0.0.1
            errors
            ${forward upstreams}
          }
        '';
      };

      # CoreDNS walks the upstreams itself, up to a second each. On resolvconf
      # hosts (NetworkManager laptops), keep resolvconf managing /etc/resolv.conf
      # so DHCP search domains are preserved while locking nameserver to 127.0.0.1.
      networking.nameservers = [ "127.0.0.1" ];
      environment.etc = lib.mkIf (!useResolvconf) {
        "resolv.conf".text = lib.mkForce ''
          search sgiath.dev
          options timeout:${if dynamicDns then "7" else "6"} attempts:1
          nameserver 127.0.0.1
        '';
      };
      networking.resolvconf = lib.mkIf useResolvconf {
        extraConfig = lib.mkForce ''
          local_nameservers="127.0.0.1"
          name_servers="127.0.0.1"
          search_domains="sgiath.dev"
        '';
        extraOptions = lib.mkForce [
          "timeout:7"
          "attempts:1"
        ];
      };

      # Docker replaces a loopback resolver with Google DNS for the default
      # bridge; containers keep the Pi-holes instead (CrazyEgg names resolve
      # publicly there, and host loopback addresses are unreachable from
      # container namespaces).
      virtualisation.docker.daemon.settings.dns =
        lib.mkIf config.virtualisation.docker.enable staticUpstreams;

      # The browser hands the Zero Trust login back through this scheme;
      # the package's desktop entry runs `warp-cli registration token`.
      xdg.mime.defaultApplications."x-scheme-handler/com.cloudflare.warp" = "com.cloudflare.warp.desktop";

      systemd.packages = [ cfg.package ];
      systemd.user.services.warp-taskbar.wantedBy = [ "graphical-session.target" ];
    })
  ];
}
