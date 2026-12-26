{ config, lib, ... }:
let
  user = config.users.users.sgiath;
  root = "${user.home}/develop/sgiath/agent-router";
in
{
  options.services.agent-router.enable = lib.mkEnableOption "Slack to T3 routing";
  config = lib.mkIf (config.sgiath.roles.server.enable && config.services.agent-router.enable) {
    systemd.services.agent-router = {
      description = "Niamh Slack to T3 router";
      wantedBy = [ "multi-user.target" ];
      wants = [ "network-online.target" ];
      after = [
        "network-online.target"
        "user@1000.service"
      ];
      environment = {
        HOME = user.home;
        XDG_RUNTIME_DIR = "/run/user/1000";
        SSH_AUTH_SOCK = "/run/user/1000/gnupg/S.gpg-agent.ssh";
        ERL_CRASH_DUMP = "/dev/null";
        ROUTER_PROJECT = "${user.home}/develop/crazyegg/home";
        ROUTER_DB = "/var/lib/agent-router/router.db";
        ROUTER_TEAM = "T03E2PN7N";
        ROUTER_OWNER = "U032PEJ5T96";
      };
      serviceConfig = {
        User = user.name;
        WorkingDirectory = root;
        ExecStart = "${root}/current/bin/agent_router start";
        LoadCredential = "niamh:${config.sops.secrets.niamh-router.path}";
        StateDirectory = "agent-router";
        StateDirectoryMode = "0700";
        UMask = "0077";
        Restart = "on-failure";
        RestartSec = 20;
        TimeoutStopSec = 20;
        NoNewPrivileges = true;
        PrivateTmp = true;
        ProtectSystem = "full";
        LimitCORE = 0;
      };
    };
  };
}
