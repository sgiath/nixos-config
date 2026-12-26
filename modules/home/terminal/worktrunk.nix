{
  config,
  lib,
  ...
}:
{
  config = lib.mkIf config.sgiath.roles.terminal.enable {
    programs.worktrunk = {
      enable = true;
      enableZshIntegration = true;
      settings = {
        skip-shell-integration-prompt = true;

        list = {
          summary = true; # Enable LLM branch summaries (requires [commit.generation])
          full = false; # Show CI, main…± diffstat, and LLM summaries (--full)
          branches = false; # Include branches without worktrees (--branches)
          remotes = false; # Include remote-only branches (--remotes)
          json-schema = 2;
        };

        commit.stage = "all";

        merge = {
          squash = true; # Squash commits into one (--no-squash to preserve history)
          commit = true; # Commit uncommitted changes first (--no-commit to skip)
          rebase = true; # Rebase onto target before merge (--no-rebase to skip)
          remove = true; # Remove worktree after merge (--no-remove to keep)
          verify = true; # Run project hooks (--no-verify to skip)
        };

        pre-start = [
          { copy = "wt step copy-ignored"; }
          {
            seed-devenv-mix = ''
              src="{{ primary_worktree_path }}/.devenv/state/mix"
              dst="{{ worktree_path }}/.devenv/state/mix"
              if [ -d "$src" ]; then
                mkdir -p "$dst"
                for sub in archives elixir; do
                  if [ -d "$src/$sub" ] && [ ! -e "$dst/$sub" ]; then
                    cp -a --reflink=auto "$src/$sub" "$dst/$sub"
                  fi
                done
              fi
            '';
          }
          { invalidate-mix-format-cache = "if [ -f .formatter.exs ]; then touch .formatter.exs; fi"; }
          { direnv = "if [ -f .envrc ]; then direnv allow; fi"; }
        ];

        step.copy-ignored.exclude = [
          ".direnv/"
          ".devenv/"
          ".elixir_ls/"
          ".expert/"
          "coverage/"
          "test-results/"
        ];
      };
    };
  };
}
