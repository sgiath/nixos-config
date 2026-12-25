# Builds core_v2's primary checkout, which `wt` copies into every new worktree.
# Usage: crazyegg-warm-core <checkout> <app>...
core="$1"
shift
apps=("$@")

cd "$core"
exec 9>"$(git rev-parse --path-format=absolute --git-common-dir)/warm-core.lock"
flock -n 9 || { echo "another warm-up is running"; exit 0; }

branch="$(git symbolic-ref --quiet --short HEAD || true)"
if [[ $branch != master ]]; then
  echo "primary checkout is on '${branch:-a detached HEAD}', not master; nothing changed" >&2
  exit 1
fi
# A catch-up run right after boot can start before the network is up.
for attempt in {1..10}; do
  timeout 2m git fetch --quiet origin master && break
  if ((attempt == 10)); then
    echo "git fetch failed 10 times" >&2
    exit 1
  fi
  sleep 30
done
git merge --ff-only --quiet FETCH_HEAD
echo "building $(git rev-parse --short HEAD)"

failed=()
step() {
  local name="$1" started=$SECONDS
  shift
  if timeout 30m direnv exec "$core" "$@" </dev/null; then
    echo "$name: ok in $((SECONDS - started)) s"
  else
    echo "$name: failed after $((SECONDS - started)) s" >&2
    failed+=("$name")
  fi
}

direnv allow "$core"
# devenv keeps Mix's archives in the checkout; `wt` copies these into new worktrees too.
step hex mix local.hex --force --if-missing
step rebar mix local.rebar --force --if-missing
for app in "${apps[@]}"; do
  # Tests run in `test`; `mix format` loads its plugins from `dev`.
  for env in test dev; do
    step "$app $env deps" env MIX_ENV="$env" ./scripts/mix "$app" deps.get
    step "$app $env compile" env MIX_ENV="$env" ./scripts/mix "$app" compile
  done
done
for dir in shell today-view; do
  step "$dir packages" pnpm --dir "$dir" install --frozen-lockfile
done

if ((${#failed[@]})); then
  printf 'failed: %s\n' "${failed[@]}" >&2
  exit 1
fi
