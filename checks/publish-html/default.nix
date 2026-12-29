# `nix flake check`: publish-html injects favicon and social preview metadata without mutating sources.
{
  lib,
  runCommand,
  python3,
}:

let
  src = lib.fileset.toSource {
    root = ../..;
    fileset = ../../modules/home/agents/skills/publish-html/scripts;
  };
in
runCommand "publish-html"
  {
    nativeBuildInputs = [
      python3
    ];
  }
  ''
    python3 -I -B -m unittest discover -s ${src}/modules/home/agents/skills/publish-html/scripts -p 'test_*.py' -v
    touch $out
  ''
