{
  config,
  pkgs,
  lib,
  ...
}:
{
  config = lib.mkIf config.sgiath.agents.enable {
    home.packages = [ pkgs.llm-agents.chatgpt ];

    programs.codex = {
      enable = true;
      package = pkgs.llm-agents.codex;
      context = ./AGENTS.md;
    };
  };
}
