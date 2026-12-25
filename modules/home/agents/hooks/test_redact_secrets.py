import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HOOK = Path(__file__).with_name("redact-secrets.py")
spec = importlib.util.spec_from_file_location("redact_secrets", HOOK)
hook = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hook)


def answer(event, *arguments):
    out = subprocess.run([sys.executable, "-I", str(HOOK), *arguments], input=json.dumps(event), capture_output=True, text=True, check=True)
    return json.loads(out.stdout) if out.stdout else None


def run(event):
    out = answer(event)
    return out and out["hookSpecificOutput"]


KEY_LINES = ["-----BEGIN PRIVATE KEY-----", "MIIEvQIBADANBgkqhkiG9w0BAQEF", "MzEfYyjiAoGBAPq7Xw2Lk9", "qIzFYw==", "-----END PRIVATE KEY-----"]


class RedactTests(unittest.TestCase):
    def test_credentials_are_hidden(self):
        for text, secret in (
            ("CORE_DB_prod_PASSWORD=aB3dE6gH9jK2mN5p", "aB3dE6gH9jK2mN5p"),
            ('export LINEAR_API_KEY="lin_api_' + "a1B2" * 6 + '"', "a1B2a1B2"),
            ("url=https://probe:s3cr3t-Pw@db.internal:8443/x", "s3cr3t-Pw"),
            ("GET /ws?account=1&ce_jwt=eyJhbGciOiJI.eyJpc3MiOiJK.abcDEF123&v=2", "abcDEF123"),
            ("https://s3/7.zip?X-Amz-Expires=900&X-Amz-Signature=9f2c71ab44d0e8b3", "9f2c71ab44d0e8b3"),
            ('name  = "GITHUB_TOKEN"\n      value = "ghp_' + "Zz9" * 12 + '"', "Zz9Zz9"),
            ("- name: DB_PASSWORD\n  value: kP4sVx8QzL1w", "kP4sVx8QzL1w"),
            ('{\\"access_token\\":\\"qW3eR5tY7uI9oP1a\\"}', "qW3eR5tY7uI9oP1a"),
            ("    14\t- name: DB_PASSWORD\n    15\t  value: kP4sVx8QzL1w", "kP4sVx8QzL1w"),
            ("a.yaml-14-- name: DB_PASSWORD\na.yaml:15:  value: kP4sVx8QzL1w", "kP4sVx8QzL1w"),
            ("- name: RELEASE_COOKIE\n  value: xK7mQ2vT9bN4cR8w", "xK7mQ2vT9bN4cR8w"),
            ("Authorization: Bearer q7Wm2xKp9Lr4Tz8Vb3Nc6Yh1", "q7Wm2xKp9Lr4Tz8Vb3Nc6Yh1"),
            ("MYSQL_PWD=aB3dE6gH9jK2", "aB3dE6gH9jK2"),
            ("DB_PASS=aB3dE6gH9jK2", "aB3dE6gH9jK2"),
            ("ENCRYPTION_KEY=aB3dE6gH9jK2mN5p", "aB3dE6gH9jK2mN5p"),
            ("STRIPE=sk_live_" + "aB3d" * 6, "aB3daB3d"),
            ("X-Api-Key: aB3dE6gH9jK2mN5p", "aB3dE6gH9jK2mN5p"),
            ("DB_PASSWORD=k3v9x2m7q4w8z1n5", "k3v9x2m7q4w8z1n5"),
            ('%{"password" => "q7Wm2xKp9Lr4"}', "q7Wm2xKp9Lr4"),
            ("redis://:q7Wm2xKp9Lr4@cache.internal", "q7Wm2xKp9Lr4"),
            ("SHORTCUT_API_TOKEN=3f2048a3-77db-458a-82e4-b2bf57abe402", "77db-458a"),
            ("API_SECRET=/ab/E6gH9jK2mN5pQ8rT1v", "E6gH9jK2mN5pQ8rT1v"),
            ("-----BEGIN RSA PRIVATE KEY-----\nMIIE\nabc\n-----END RSA PRIVATE KEY-----", "MIIE"),
        ):
            with self.subTest(text=text[:40]):
                self.assertNotIn(secret, hook.redact(text))

    def test_private_keys_are_hidden_in_every_output_form(self):
        for name, text in (
            ("plain", "\n".join(KEY_LINES)),
            ("grep -n", "\n".join(f"{n}:{line}" for n, line in enumerate(KEY_LINES, 1))),
            ("grep -r", "\n".join(f"keys/k.pem:{n}:{line}" for n, line in enumerate(KEY_LINES, 1))),
            ("grep -A", "\n".join(f"keys/k.pem-{line}" for line in KEY_LINES)),
            ("path with a hyphen", "\n".join(f"home-manager/my keys/k.pem:{n}:{line}" for n, line in enumerate(KEY_LINES, 1))),
            ("indented", "\n".join(f"{n}:    {line}" for n, line in enumerate(KEY_LINES, 1))),
            ("removed lines", "\n".join(f"-    {line}" for line in KEY_LINES)),
            ("json in json", json.dumps(json.dumps({"private_key": "\n".join(KEY_LINES)}))),
        ):
            with self.subTest(form=name):
                hidden = hook.redact(text)
                self.assertNotIn("MIIEvQIB", hidden)
                self.assertNotIn("MzEfYyji", hidden)
                self.assertNotIn("qIzFYw", hidden)

    def test_uuid_tokens_are_hidden_by_their_name(self):
        for text in ("- name: SHORTCUT_API_TOKEN\n  value: %s", 'name  = "API_KEY"\n  value = "%s"', "Authorization: Bearer %s",
                     "SHORTCUT_API_TOKEN_PROD=%s", "redis://:%s@cache.internal"):
            with self.subTest(text=text):
                self.assertNotIn("77db", hook.redact(text % "3f2048a3-77db-458a-82e4-b2bf57abe402"))

    def test_code_and_facts_stay_readable(self):
        for text in (
            'password = params["password"]',
            "token: Foundation.Accounts.Token2",
            "def verify(token, key), do: Token.verify(token, max_age: 86400)",
            "secret_id: 3f2048a3-77db-458a-82e4-b2bf57abe402",
            'String.contains?(text, "-----BEGIN PRIVATE KEY-----") and valid?(text)',
            "secret = sha256Hex(payload)",
            'proxyPass = "http://127.0.0.1:3000Ab1"',
            'trusted-key = "0x70F9C7DE34CB3BC8Ab"',
            "After-deploy read PASS: v12Abcdefg",
            "npm_config_nodedir=/nix/store/abc123Def-node",
            '"apiKeyHelper": "/nix/store/fmdjigvz77Nb-with-api-keys/bin/x"',
            "token_id: 3f2048a3-77db-458a-82e4-b2bf57abe402",
            "PWD=/home/user/develop/acme/core_v2_checkout",
            "MASTER_KEY_FILE=/etc/app/keys/master1.key",
            "- name: SECRET_ID\n  value: 3f2048a3-77db-458a-82e4-b2bf57abe402",
            "api_key_id: 3f2048a3-77db-458a-82e4-b2bf57abe402",
            "input_tokens: 184223, max_tokens=8000",
            "API_KEY=$CLIPROXY_API_KEY",
            "https://github.com/acme/app/pull/12?w=1&page=2",
            "SMTP_PORT=587 tls",
            "commit 9f2c71ab44d0e8b35a6c4d0e8b35a6c9f2c71ab4",
            "X-Amz-Expires=900 error_code: AccessDenied",
            "- name: APP_SECRET_ARN\n  value: arn:aws:secretsmanager:us-east-1:123456789012:secret:app-AbC123",
            "confirm at https://app.test/?confirmationToken=#{token}&token=${encoded1A}",
            "HostKeyAlgorithms sk-ssh-ed25519-cert-v01@openssh.com,sk-ecdsa-sha2-nistp256@openssh.com",
            "rg output for api_token =\n./lib/worker/client42.ex:118:",
            "postgres://postgres:postgres@localhost:5432/core_test",
            'cookie: "analytics_consent_v2=1"',
        ):
            with self.subTest(text=text):
                self.assertEqual(hook.redact(text), text)


class HookTests(unittest.TestCase):
    def test_output_keeps_its_shape(self):
        response = {"stdout": "DB_PASSWORD=aB3dE6gH9jK2mN5p\nPORT=5432", "stderr": "", "interrupted": False, "isImage": False}
        out = run({"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_response": response})
        self.assertEqual(out["updatedToolOutput"], {**response, "stdout": f"DB_PASSWORD={hook.PLACEHOLDER}\nPORT=5432"})

    def test_clean_output_is_left_alone(self):
        self.assertIsNone(run({"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_response": {"stdout": "ok"}}))

    def test_a_failing_read_of_a_credential_file_still_gets_redacted(self):
        with tempfile.TemporaryDirectory() as temporary:
            (Path(temporary) / "infra").mkdir()
            (Path(temporary) / "infra/build.tf").write_text('token = "ghp_' + "Zz9" * 12 + '"\n')
            (Path(temporary) / "infra/plain.tf").write_text('image = "standard:6.0"\n')

            def rewritten(command):
                out = run({"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": temporary,
                           "tool_input": {"command": command, "description": "d"}})
                return out and out["updatedInput"]

            changed = rewritten("cd infra && cat build.tf; ls missing")
            self.assertEqual(changed["description"], "d")
            result = subprocess.run(["bash", "-c", changed["command"]], cwd=temporary, capture_output=True, text=True)
            self.assertEqual((result.returncode, result.stdout.splitlines()[-1]), (0, "[exit code 2]"))
            for command in ("cd infra && cat build.tf; exit 3", "cd infra\ncat build.tf <<'X'\nbody\nX\nfalse"):
                for shell in ("bash", "zsh"):
                    if shutil.which(shell):
                        result = subprocess.run([shell, "-c", rewritten(command)["command"]], cwd=temporary, capture_output=True, text=True)
                        self.assertEqual((shell, result.returncode), (shell, 0))
                        self.assertRegex(result.stdout, r"\[exit code \d\]\n\Z")
            for command in ("env | sort", "cd infra\nenv", "cat infra/*.tf; false", "cd infra; cat *; false"):
                self.assertIsNotNone(rewritten(command), command)
            self.assertIsNone(run({"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": temporary,
                                   "tool_input": {"command": "cat infra/build.tf", "run_in_background": True}}))
            (Path(temporary) / "[id]").mkdir()
            (Path(temporary) / "[id]/build.tf").write_text((Path(temporary) / "infra/build.tf").read_text())
            self.assertIsNotNone(run({"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": f"{temporary}/[id]",
                                      "tool_input": {"command": "cat *; false"}}))
            (Path(temporary) / "locked").write_text("x")
            (Path(temporary) / "locked").chmod(0)
            self.assertIsNotNone(rewritten("cat locked"))
            self.assertIsNone(rewritten("cat infra/plain.tf; ls missing"))

    def test_the_placeholder_cannot_be_written_back(self):
        out = run({"hook_event_name": "PreToolUse", "tool_name": "Write",
                   "tool_input": {"file_path": "/x/.env", "content": f"DB_PASSWORD={hook.PLACEHOLDER}"}})
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIsNone(run({"hook_event_name": "PreToolUse", "tool_name": "Grep", "tool_input": {"pattern": hook.PLACEHOLDER}}))

    def test_hostile_output_is_fast(self):
        start = time.monotonic()
        hook.redact("eyJaaaaaaaa-" * 80_000)
        hook.redact("password_" * 100_000)
        self.assertLess(time.monotonic() - start, 3)


class CodexTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        (self.folder / ".env").write_text("PORT=4000\nAPI_TOKEN=aB3dE6gH9jK2mN5p\n")
        (self.folder / "plain.txt").write_text("PORT=4000\n")

    def rewritten(self, command):
        out = answer({"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": str(self.folder),
                      "tool_input": {"command": command}}, "codex")
        return out and out["hookSpecificOutput"]

    def test_a_command_that_reads_credentials_is_filtered_and_keeps_its_exit_code(self):
        for shell in filter(shutil.which, ("bash", "zsh")):
            for command, code in (("cat .env; ls missing 2>/dev/null", 2), ("cat .env # note", 0), ("cat .env >&2; exit 7", 7),
                                  ("cat - .env <<'X'\nbody\nX\nfalse", 1)):
                with self.subTest(shell=shell, command=command):
                    out = self.rewritten(command)
                    self.assertEqual((out["permissionDecision"], list(out["updatedInput"])), ("allow", ["command"]))
                    result = subprocess.run([shell, "-c", out["updatedInput"]["command"]], cwd=self.folder, capture_output=True, text=True)
                    self.assertEqual(result.returncode, code)
                    self.assertIn(f"PORT=4000\nAPI_TOKEN={hook.PLACEHOLDER}\n", result.stdout)
                    self.assertNotIn("aB3dE6", result.stdout + result.stderr)

    def test_other_commands_are_left_alone(self):
        self.assertIsNone(self.rewritten("cat plain.txt; ls missing"))

    def test_a_filtered_command_behaves_as_it_does_alone(self):
        for shell in filter(shutil.which, ("bash", "zsh")):
            for command in ("cat .env >/dev/null; seq 1 200000 | head -1 && echo after; false | true; echo $?",
                            "cat .env >/dev/null; kill -TERM $$; echo not-reached", "cat .env >/dev/null; trap 'echo bye' EXIT; exit 3",
                            "cat .env >/dev/null; cat <<'X'\nit's\n"):
                with self.subTest(shell=shell, command=command):
                    alone = subprocess.run([shell, "-c", command], cwd=self.folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                    wrapped = subprocess.run([shell, "-c", self.rewritten(command)["updatedInput"]["command"]], cwd=self.folder,
                                             capture_output=True, text=True)
                    self.assertEqual((wrapped.returncode, wrapped.stdout.splitlines()[:4]),
                                     (alone.returncode if alone.returncode >= 0 else 128 - alone.returncode, alone.stdout.splitlines()[:4]))

    def test_a_background_job_does_not_keep_the_command_running(self):
        command = self.rewritten("cat .env; (sleep 3; echo API_TOKEN=aB3dE6gH9jK2mN5p; echo alive > alive.txt) & printf started")
        with subprocess.Popen(["bash", "-c", command["updatedInput"]["command"]], cwd=self.folder, stdout=subprocess.PIPE, text=True) as process:
            start = time.monotonic()
            self.assertEqual(process.wait(timeout=10), 0)
            self.assertLess(time.monotonic() - start, 2)
            output = process.stdout.read()
        self.assertEqual(output, f"PORT=4000\nAPI_TOKEN={hook.PLACEHOLDER}\nstartedAPI_TOKEN={hook.PLACEHOLDER}\n")
        self.assertTrue((self.folder / "alive.txt").exists())

    def test_one_long_line_is_fast(self):
        start = time.monotonic()
        result = subprocess.run([sys.executable, "-I", str(HOOK), "run", "bash", "head -c 60000000 /dev/zero | tr '\\0' '.'"], capture_output=True)
        self.assertEqual(len(result.stdout), 60_000_000)
        self.assertLess(time.monotonic() - start, 15)

    def test_fast_output_is_passed_on_in_small_parts(self):
        with subprocess.Popen([sys.executable, "-I", str(HOOK), "run", "bash", "yes 0123456789012345678901234567890123456789 | head -c 150000000"],
                              stdout=subprocess.PIPE) as process:
            start = time.monotonic()
            process.stdout.read(1)
            self.assertLess(time.monotonic() - start, 5)
            self.assertEqual(sum(len(part) for part in iter(lambda: process.stdout.read(1 << 20), b"")), 150_000_000 - 1)

    def test_problems_of_the_filter_are_reported_in_one_line(self):
        missing = subprocess.run([sys.executable, "-I", str(HOOK), "run", "", "echo hi"], env={"PATH": "/nonexistent"}, capture_output=True, text=True)
        self.assertEqual((missing.returncode, len(missing.stdout.splitlines()), missing.stderr), (127, 1, ""))
        closed = subprocess.run(["bash", "-c", '"$0" -I "$1" run bash "seq 1 300000" | head -1', sys.executable, str(HOOK)],
                                capture_output=True, text=True)
        self.assertEqual((closed.stdout, closed.stderr), ("1\n", ""))

    def test_a_failure_of_the_filter_is_not_hidden(self):
        result = subprocess.run(["bash", "-c", 'ulimit -v 400000; exec "$0" -I "$1" run bash "head -c 300000000 /dev/zero"', sys.executable, str(HOOK)],
                                capture_output=True, text=True)
        self.assertIn("MemoryError", result.stderr)

    def test_a_command_too_long_to_rewrite_is_refused_with_advice(self):
        out = self.rewritten("cat .env; : " + "'a' " * 30_000)
        self.assertEqual((out["permissionDecision"], "script file" in out["permissionDecisionReason"]), ("deny", True))

    def test_an_alarm_during_the_cleanup_counts_as_out_of_time(self):
        real = hook.signal.setitimer

        def late(which, seconds):
            if seconds == 0 and not late.fired:
                late.fired = True
                raise hook.OutOfTime
            return real(which, seconds)

        late.fired = False
        with mock.patch.object(hook.signal, "setitimer", late):
            self.assertTrue(hook.reads_credentials("ls", str(self.folder)))
        real(hook.signal.ITIMER_REAL, 0)

    def test_a_search_that_takes_too_long_is_filtered(self):
        for n in range(60):
            for m in range(60):
                (self.folder / f"d{n}/e{m}/f").mkdir(parents=True)
        for n in range(3):
            (self.folder / f"loop{n}").symlink_to(self.folder)
        start = time.monotonic()
        self.assertIsNotNone(self.rewritten("ls -d */*/*/*/*/*/*/; cat .env"))
        self.assertLess(time.monotonic() - start, 4)

    def test_arguments_that_are_not_an_object_are_accepted(self):
        self.assertIsNone(answer({"hook_event_name": "PreToolUse", "tool_name": "mcp__x__y", "tool_input": "text"}, "codex"))

    def test_a_command_that_cannot_be_checked_in_full_is_filtered(self):
        (self.folder / "long.log").write_text("line\n" * 250_000 + "API_TOKEN=aB3dE6gH9jK2mN5p\n")
        self.assertIsNotNone(self.rewritten("tail -1 long.log"))
        self.assertIsNotNone(self.rewritten("cat " + " ".join(f"missing{n}" for n in range(100)) + " .env"))
        for n in range(40):
            (self.folder / f"code{n}.ex").write_text("token = fetch(key, secret)\n" * 30_000)
        start = time.monotonic()
        self.assertIsNotNone(self.rewritten("cat *.ex"))
        self.assertLess(time.monotonic() - start, 5)

    def test_a_running_command_shows_its_output_before_it_ends(self):
        command = self.rewritten("cat .env; printf 'ready\\n'; sleep 20")["updatedInput"]["command"]
        with subprocess.Popen(["bash", "-c", command], cwd=self.folder, stdout=subprocess.PIPE, text=True, start_new_session=True) as process:
            start = time.monotonic()
            lines = [process.stdout.readline() for _ in range(3)]
            elapsed = time.monotonic() - start
            os.killpg(process.pid, signal.SIGKILL)
        self.assertEqual(lines, ["PORT=4000\n", f"API_TOKEN={hook.PLACEHOLDER}\n", "ready\n"])
        self.assertLess(elapsed, 5)

    def test_a_credential_written_in_pieces_is_hidden(self):
        command = self.rewritten("cat .env; printf 'DB_PASSWORD='; sleep 1; echo kP4sVx8QzL1w; printf -- '- name: DB_PASSWORD\\n%1200s\\n'; "
                                 "sleep 1; printf '  value: kP4sVx8QzL1w\\n'; for l in '-----BEGIN PRIVATE KEY-----' "
                                 "MIIEvQIBADANBgkqhkiG9w0BAQEF '-----END PRIVATE KEY-----'; do echo \"$l\"; sleep 1; done")
        result = subprocess.run(["bash", "-c", command["updatedInput"]["command"]], cwd=self.folder, capture_output=True, text=True)
        self.assertNotRegex(result.stdout, "kP4sVx8|MIIEvQIB")
        self.assertIn("DB_PASSWORD=", result.stdout)

    def test_bytes_that_are_not_text_pass_through(self):
        result = subprocess.run([sys.executable, "-I", str(HOOK), "run", "bash", "cat"], input=b"\xff\x00\xfe API_TOKEN=aB3dE6gH9jK2mN5p",
                                capture_output=True)
        self.assertEqual(result.stdout, b"\xff\x00\xfe API_TOKEN=" + hook.PLACEHOLDER.encode())

    def test_credentials_from_other_tools_are_kept_from_the_model(self):
        for name, response in (("mcp__executor__execute", {"content": [{"type": "text", "text": "PORT=1\nAPI_TOKEN=aB3dE6gH9jK2mN5p"}]}),
                               ("Bash", "PORT=1\nAPI_TOKEN=aB3dE6gH9jK2mN5p")):
            with self.subTest(tool=name):
                out = answer({"hook_event_name": "PostToolUse", "tool_name": name, "tool_input": {}, "tool_response": response}, "codex")
                self.assertEqual(out["decision"], "block")
                self.assertIn(f"PORT=1\nAPI_TOKEN={hook.PLACEHOLDER}", out["reason"])
                self.assertIn("do not repeat it", out["reason"])
                self.assertNotIn("aB3dE6", json.dumps(out))
                self.assertIsNone(answer({"hook_event_name": "PostToolUse", "tool_name": name, "tool_input": {}, "tool_response": "ok"}, "codex"))

    def test_the_placeholder_cannot_be_written_back(self):
        out = answer({"hook_event_name": "PreToolUse", "tool_name": "apply_patch", "cwd": str(self.folder),
                      "tool_input": {"command": f"*** Begin Patch\n+API_TOKEN={hook.PLACEHOLDER}"}}, "codex")
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
