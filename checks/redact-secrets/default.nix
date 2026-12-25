# `nix flake check`: the redact-secrets hook of Claude Code and Codex hides credentials and leaves code readable.
{
  lib,
  runCommand,
  python3,
  zsh,
}:

let
  src = lib.fileset.toSource {
    root = ../..;
    fileset = ../../modules/home/agents/hooks;
  };
in
runCommand "redact-secrets"
  {
    nativeBuildInputs = [
      python3
      zsh
    ];
  }
  ''
    python3 -I -B ${src}/modules/home/agents/hooks/test_redact_secrets.py -v
    touch $out
  ''
