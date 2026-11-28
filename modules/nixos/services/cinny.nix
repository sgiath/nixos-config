{
  config,
  lib,
  pkgs,
  ...
}:
let
  nebula = config.sgiath.nebula;
  host = "chat.sgiath.dev";
  cinnyPkg = pkgs.cinny.override {
    conf = {
      defaultHomeserver = 0;
      homeserverList = [ "sgiath.dev" ];
      allowCustomHomeservers = true;
    };
  };
in
{
  options.services.cinny.enable = lib.mkEnableOption "Cinny Matrix web client";

  config = lib.mkMerge [
    { sgiath.nebula.services = [ "chat" ]; }

    (lib.mkIf (config.sgiath.roles.server.enable && config.services.cinny.enable) {
      services.nginx.virtualHosts.${host} = {
        # SSL
        onlySSL = true;
        kTLS = true;

        # ACME
        enableACME = true;
        acmeRoot = null;

        # Overlay only
        extraConfig = ''
          allow ${nebula.cidr4};
          allow ${nebula.cidr6};
          deny all;
        '';

        root = "${cinnyPkg}";

        locations = {
          "/" = {
            tryFiles = "$uri $uri/ /index.html";
          };

          "/assets/" = {
            tryFiles = "$uri =404";
            extraConfig = ''
              add_header Cache-Control "public, max-age=31536000, immutable";
            '';
          };

          "/public/" = {
            tryFiles = "$uri $uri/ =404";
          };

          "= /index.html".extraConfig = ''
            add_header Cache-Control "no-cache";
          '';

          "= /config.json".extraConfig = ''
            add_header Cache-Control "no-cache";
          '';

          "= /manifest.json".extraConfig = ''
            add_header Cache-Control "no-cache";
          '';

          "= /sw.js".extraConfig = ''
            add_header Cache-Control "no-cache";
          '';
        };
      };
    })
  ];
}
