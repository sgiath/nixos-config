{
  config,
  lib,
  pkgs,
  ...
}:
{
  config = lib.mkIf config.programs.git.enable {
    xdg.configFile = {
      "git/commit-template".text = ''
        type:

        # feat fix docs style refactor perf build test none
      '';
    };

    # Home Manager's `programs.gh.extensions` replaces the entire `gh/extensions`
    # directory with a read-only linkFarm, which collides with existing imperative
    # extensions (e.g. `gh-dash`) and blocks `gh extension install`. Link just this
    # extension until all extensions are declarative or upstream switches to per-entry links.
    xdg.dataFile."gh/extensions/gh-pr-artifact".source = "${pkgs.sgiath.gh-pr-artifact}/bin";

    programs = {
      gh = {
        enable = true;
        settings = {
          editor = "${lib.getExe pkgs.zed-editor}";
          git_protocol = "ssh";
        };
      };

      git-cliff = {
        enable = true;
        settings = { };
      };

      git = {
        package = pkgs.gitFull;
        lfs.enable = true;

        maintenance = {
          enable = true;
          repositories = [ ];
        };

        attributes = [
          "* text=auto"

          # Images
          "*.ico binary"
          "*.png binary"
          "*.jpg binary"
        ];

        ignores = [
          ".direnv"
          ".devenv"
          ".elixir_ls"
          ".elixir-tools"
          ".omo/"
          ".omp/"
          ".slim/"
          "opencode.json*"
          "AGENTS.sgiath.md"
          ".pi-subagents/"
          ".playwright-mcp/"
          ".playwright-cli/"
          ".debug-journal.md"
          ".todos/"
        ];

        signing = {
          format = "openpgp";
          signByDefault = true;
        };

        includes =
          let
            crazyeggUser = {
              user = {
                name = "Filip Vavera";
                email = "filip@crazyegg.com";
              };
            };
            remoteUser = {
              user = {
                name = "Filip Vavera";
                email = "filip.vavera@remote.com";
                signingKey = "0x72494C2C6428E2A2";
              };
            };
          in
          [
            {
              condition = "gitdir:~/develop/crazyegg/";
              contents = crazyeggUser;
            }
            {
              condition = "gitdir:~/.t3/worktrees/crazyegg/";
              contents = crazyeggUser;
            }
            {
              condition = "hasconfig:remote.*.url:git@github.com:CrazyEggInc/**";
              contents = crazyeggUser;
            }
            {
              condition = "hasconfig:remote.*.url:github.com:CrazyEggInc/**";
              contents = crazyeggUser;
            }
            {
              condition = "hasconfig:remote.*.url:ssh://git@github.com/CrazyEggInc/**";
              contents = crazyeggUser;
            }
            {
              condition = "hasconfig:remote.*.url:https://github.com/CrazyEggInc/**";
              contents = crazyeggUser;
            }
            {
              condition = "gitdir:~/develop/remote/";
              contents = remoteUser;
            }
            {
              condition = "gitdir:~/.t3/worktrees/remote/";
              contents = remoteUser;
            }
            {
              condition = "hasconfig:remote.*.url:git@gitlab.com:remote-com/**";
              contents = remoteUser;
            }
            {
              condition = "hasconfig:remote.*.url:gitlab.com:remote-com/**";
              contents = remoteUser;
            }
            {
              condition = "hasconfig:remote.*.url:ssh://git@gitlab.com/remote-com/**";
              contents = remoteUser;
            }
            {
              condition = "hasconfig:remote.*.url:https://gitlab.com/remote-com/**";
              contents = remoteUser;
            }
          ];

        settings = {
          alias = {
            d = "diff";
            aa = "add --all";
            ap = "add --patch";
            cm = "commit --verbose";
            cn = "commit --verbose --no-verify";
            ca = "commit --verbose --all";
            amend = "commit --amend --no-edit";
            ps = "push --progress";
            pl = "pull --autostash --rebase";
            pf = "push --progress --force-with-lease";
            ss = "status";
            ll = "log --all --graph --pretty=format:'%C(magenta)%h %C(white) %an  %ar%C(auto)  %D%n%s%n'";
            tag = "tag --sign";
            main-to-master = "!git symbolic-ref refs/heads/master refs/heads/main && git symbolic-ref refs/remotes/origin/master refs/remotes/origin/main";
          };

          init.defaultBranch = "master";
          safe.directory = "${config.home.homeDirectory}/nixos/";
          # Remotes are cloned as `github.com:owner/repo` (ssh config adds the
          # user). Rewrite them to an explicit ssh:// URL: Nix warns about the
          # relative path of scp-style `git@github.com:owner/repo` remotes.
          url."ssh://git@github.com/".insteadOf = "github.com:";

          user = {
            name = "sgiath";
            email = "sgiath@sgiath.dev";
            signingKey = "0x70F9C7DE34CB3BC8";
          };

          core = {
            compression = 9;
            whitespace = "error";
            preloadindex = true;
            editor = "${lib.getExe pkgs.neovim}";
          };

          advice = {
            addEmptyPathspec = false;
            pushNonFastForward = false;
            statusHints = true;
            skippedCherryPicks = false;
          };

          commit = {
            gpgSign = true;
            template = "${config.xdg.configHome}/git/commit-template";
          };

          switch = {
            merge = true;
          };

          diff = {
            context = 5;
            interHunkContext = 10;
            renames = "copies";
          };

          branch = {
            autoSetupRebase = "always";
            sort = "-committerdate";
          };

          pull = {
            default = "current";
            rebase = true;
            gpgSign = true;
          };

          push = {
            autoSetupRemote = true;
            followTags = true;
            default = "current";
            gpgSign = "if-asked";
          };

          rebase = {
            autoStash = true;
            autosquash = true;
            updateRefs = true;
          };

          status = {
            branch = true;
            showStash = true;
            showUntrackedFiles = "all";
          };

          log = {
            abbrevCommit = true;
          };

          tag = {
            sort = "-taggerdate";
            gpgSign = true;
          };

          blame.date = "short";
          fetch.prune = true;

          color = {
            branch = "auto";
            diff = "auto";
            decorate = "auto";
            interactive = "auto";
            status = "auto";
            ui = "always";
          };

          pager = {
            branch = false;
            tag = false;
          };

          interactive = {
            singlekey = true;
          };

          rerere = {
            enabled = true;
            autoUpdate = true;
          };
        };
      };
    };
  };
}
