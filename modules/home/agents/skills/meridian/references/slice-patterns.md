# Meridian Slice Patterns and Known Traps

Include these rules in every slice worker prompt (`prompts/NN.md`) alongside `drive`'s `worker-prompt.md` so workers avoid the recurring traps seen in Meridian state buildouts.

## Worktree bootstrap (run first in every fresh T3 worktree)

Fresh T3 worktrees copy `_build`/`deps` that can trail `mix.lock` and lack the checkout's isolated test database:

```bash
direnv exec . env MIX_OS_DEPS_COMPILE_PARTITION_COUNT=1 mix deps.get
rm -f _build/dev/.mix/cached_dot_formatter _build/test/.mix/cached_dot_formatter
direnv exec . env MIX_ENV=test mix do ecto.create + ecto.migrate
```

Always run `mix test` from the umbrella root with app-prefixed paths (`mix test apps/meridian/test/...`), never from inside `apps/meridian/`.

## Vertex sandbox OAuth quota (10 tokens/day)

- Credentials (`VERTEX_CLIENT_ID`, `VERTEX_CLIENT_SECRET`, `SMARTY_AUTH_ID`, `SMARTY_AUTH_TOKEN`) live in `/home/sgiath/develop/remote/neo-payroll/neo/.envrc`.
- Make all live Vertex `geoAlign` calls exclusively through `direnv exec /home/sgiath/develop/remote/neo-payroll/neo elixir devtools/vertex/vertex_api.exs call geoAlign ...`, which reuses the 24 h cached token in `~/.cache/vertex_api/`.
- Never run `vertex_api.exs logout`, never delete `~/.cache/vertex_api/`, and never hit live Vertex OAuth from fresh `mix run` processes (each fresh BEAM start calling `Meridian.Adapters.Vertex.Auth` spends 1 of the 10 daily tokens).
- To build `vertex_recording_jobs_<year>.json`, capture raw `geoAlign` JSON via `devtools/vertex/vertex_api.exs`, then replay it through `ApplicableTaxes` with stubbed `Finch`/`Auth`.

## Meridian code and test traps

- **`Params.Address` requires `country: "US"`:** When modelling `<State>Fixtures` on older state commits, check current `IndianaFixtures` / `WyomingFixtures` and include `country: "US"` in every `%Address{}` struct.
- **`Voyager-Reviewer` synthetic-address rule (`[security · high]`):**
  - In mocked unit tests (`vertex_test.exs`, `applicable_taxes_test.exs`) AND in recorded parity JSONs (`vertex_<state>_<year>.json`), redact real public-building street lines (`line1`, `streetAddress1`) and 9-digit `postalCode` to synthetic streets (`123 Example St`, `456 Example Ave`) and 5-digit ZIPs while leaving every tax figure, rate, wage base, geocode, and jurisdiction field verbatim from Vertex.
  - Exception: `apps/meridian/priv/comparison/nightly_addresses.csv` intentionally carries the real live staging control street address. In nightly parity tests, geocode `place.address` and assert outgoing Vertex requests against `place.address` in a dedicated nightly replay helper rather than reusing the redacted parity fixture's address.
- **`Voyager-Reviewer` `stub_lookup_for/5` rule:** In address-sensitive `applicable_taxes_test.exs` cases (city and interstate tests), use `stub_lookup_for/5` (`Mimic.expect`) instead of `stub_lookup/3` so outgoing `work` and `resident` city/state are asserted.
- **`Voyager-Reviewer` register-pinning false positive:** If the bot flags explicit role/figure literals (e.g. `SUI`/`WC`) in `agencies_test.exs` or `import_tax_agencies_test.exs`, reply explaining that deriving expected values from `tax_collectors.csv` would make the spec check tautological, and resolve the thread.
- **`setup :verify_on_exit!` in parity tests:** Always add `setup :verify_on_exit!` in `test/meridian/parity/<state>_test.exs` whenever `expect(Finch, :call, ...)` is used with `set_mimic_global()` (older `AlaskaTest` omitted it). Use fixed dates (not `Date.utc_today()`) in polygon containment assertions, and compare whole records via `comparable/1` (never `Map.take`).
- **Unauthored-state tests:** Authoring a state's first row in `internal_taxes.csv` or parity suite can break tests that used that state as an unauthored placeholder (`explain_lookup_test.exs`, `state_readiness_test.exs`). Grep `apps/meridian/test/` for the state code and run the full `apps/meridian/test/` suite on the first-row slice.
- **Open-ended current-year register rows:** Keep `period_end` blank on current-year rows when no successor row is authored yet (otherwise next-year lookups fall back to Vertex or drop the tax); file the linked next-year follow-up ticket and reference it in the MR description and Linear issue.

## Quality gates before pushing

Run all of these before pushing (and again after any fix):

1. Targeted `mix test ...` (and full `mix test apps/meridian/test/` when authoring the state's first register row).
2. `MIX_ENV=test direnv exec . mix format --check-formatted`
3. `direnv exec . scripts/credo_changed_files.sh $(git merge-base HEAD origin/main)` **and** `direnv exec . mix credo --strict <changed test files>` (`scripts/credo_changed_files.sh` skips `apps/*/test/**`; Credo's new-file config is `changed-files-advisory-new-files`, not `styleguide-new-files`). Fix ALL warnings, including allowed-to-fail `lint:changed-files`.
4. Commit with GPG signing, then run `direnv exec . mix neo.test_discriminates` on every branch that edits `lib/` or `priv/`.
5. Run an independent read-only Sol (`codex`, `gpt-6.2-sol`, `reasoningEffort: high`) review of the diff against `origin/main` before opening the MR; fix valid findings and re-run checks.

## GitLab MR publication, reviewers, and drive-to-merge

- Open the MR using `.gitlab/merge_request_templates/default.md` (never `--fill`), assigned to `@me`, citing the Linear key, `SPEC-united-states-payroll-XXXX v1`, and every Architect entry ID used under a `Sources` heading.
- Link the MR through T3 (`link_pull_request`).
- Immediately request all four Meridian reviewers:
  ```bash
  glab mr update <iid> \
    --reviewer +nelson.estevao \
    --reviewer +damian.debicki \
    --reviewer +andrei.calin \
    --reviewer +katarzyna.kobierska
  ```
- Watch the MR (`watch_pull_request` with `until: "merged"`), answer and resolve every human and bot comment, fix every CI warning, and arm squash auto-merge once ready:
  ```bash
  glab mr merge <iid> --auto-merge --squash --yes
  ```
  Verify `merge_when_pipeline_succeeds: true` via `glab mr view <iid> -F json` and re-arm after any push.
- **Known unrelated flaky CI jobs:** `Canada EmployeeControllerTest`, US `engine_test` timeout, UK `HMRCPollTest` — ignore and rerun only the failed job.
- **Merge-train drop from an unrelated `main` break (no push, keeps approval):** Once `main` is fixed, trigger a fresh merged-result pipeline and re-arm:
  ```bash
  glab api -X POST projects/remote-com%2Fneo-payroll%2Fneo/merge_requests/<iid>/pipelines
  glab mr merge <iid> --auto-merge --squash --yes
  ```
- **T3 `t3_pending_request` colon workaround:** If a child delegate's `AskUserQuestion` key contains colons and native tool serialization rejects it, read and respond via `acp-mcp-call t3_pending_request` (without `toolSummary`).
