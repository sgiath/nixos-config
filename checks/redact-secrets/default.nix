# `nix flake check`: Claude Code's redact-secrets hook hides credentials and leaves code readable.
{
  lib,
  runCommand,
  python3,
}:

let
  src = lib.fileset.toSource {
    root = ../..;
    fileset = ../../modules/home/agents/hooks;
  };
in
runCommand "redact-secrets" { nativeBuildInputs = [ python3 ]; } ''
  python3 -I -B ${src}/modules/home/agents/hooks/test_redact_secrets.py -v
  touch $out
''
