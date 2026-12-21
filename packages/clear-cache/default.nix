{ writeShellScriptBin }:
writeShellScriptBin "clear-cache" ''
  set -euo pipefail

  # Keep 14 days of generations for rollback, then run a single GC pass.
  # nix.settings.auto-optimise-store is enabled, so skip full nix-store --optimise.
  shopt -s nullglob
  for profile in "''${XDG_STATE_HOME:-$HOME/.local/state}"/nix/profiles/*; do
    if [[ -L "$profile" && "$profile" != *-link ]]; then
      nix-env -p "$profile" --delete-generations 14d
    fi
  done
  doas nix-collect-garbage --delete-older-than 14d

  if command -v docker >/dev/null && docker info >/dev/null 2>&1; then
    docker system prune -a -f
    docker volume prune -f
  fi

  doas journalctl --vacuum-time=14d
''
