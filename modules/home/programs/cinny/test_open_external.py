import base64
import hashlib
import io
import json
import os
import struct
import subprocess
import unittest

import open_external


def extension_id_from_key(key_b64: str) -> str:
    digest = hashlib.sha256(base64.b64decode(key_b64)).digest()[:16]
    return "".join(chr(ord("a") + (b >> 4)) + chr(ord("a") + (b & 0xF)) for b in digest)


def frame(payload: object) -> bytes:
    raw = json.dumps(payload).encode("utf-8")
    return struct.pack("=I", len(raw)) + raw


def unframe_all(data: bytes) -> list[dict]:
    stream = io.BytesIO(data)
    messages = []
    while True:
        header = stream.read(4)
        if not header:
            break
        assert len(header) == 4
        length = struct.unpack("=I", header)[0]
        body = stream.read(length)
        assert len(body) == length
        messages.append(json.loads(body.decode("utf-8")))
    return messages


class ValidateUrlTest(unittest.TestCase):
    def test_accepts_http_and_https_urls(self):
        valid = [
            "https://example.com",
            "http://example.com:8080/path?a=1&b=2#frag",
            "https://en.wikipedia.org/wiki/C%2B%2B%20%n%h%%",
            "https://example.com/?env=$HOME&braced=${USER}&dollars=$$",
            "http://[::1]:3000/test",
            "HTTPS://EXAMPLE.COM/MixedCase",
        ]
        for url in valid:
            with self.subTest(url=url):
                self.assertEqual(open_external.validate_url(url), url)

    def test_rejects_disallowed_schemes_and_malformed_urls(self):
        invalid = [
            None,
            123,
            "",
            "   ",
            "-help",
            "--version",
            "file:///etc/passwd",
            "javascript:alert(1)",
            "data:text/html,<h1>hi</h1>",
            "blob:https://chat.sgiath.dev/1234",
            "chrome://settings",
            "mailto:sgiath@sgiath.dev",
            "ftp://example.com/file",
            "http:example.com",
            "https:///no-host",
            "https://:8080/no-host",
            "https://example.com/line\nbreak",
            "https://example.com/cr\rbreak",
            "https://example.com/nul\x00byte",
            "https://example.com/tab\tchar",
            "https://example.com/" + ("a" * (open_external.MAX_URL_LENGTH + 1)),
        ]
        for bad in invalid:
            with self.subTest(bad=bad):
                self.assertIsNone(open_external.validate_url(bad))


class NativeMessagingFramingTest(unittest.TestCase):
    def test_read_write_roundtrip_and_eof(self):
        buf = io.BytesIO()
        open_external.write_message(buf, {"ok": True})
        open_external.write_message(buf, {"url": "https://example.com/a%20b"})
        buf.seek(0)
        self.assertEqual(open_external.read_message(buf), {"ok": True})
        self.assertEqual(
            open_external.read_message(buf), {"url": "https://example.com/a%20b"}
        )
        self.assertIsNone(open_external.read_message(buf))

    def test_rejects_truncated_header(self):
        with self.assertRaises(ValueError):
            open_external.read_message(io.BytesIO(b"\x01\x02"))

    def test_rejects_zero_or_oversized_length(self):
        with self.assertRaises(ValueError):
            open_external.read_message(io.BytesIO(struct.pack("=I", 0)))
        oversized = open_external.MAX_MESSAGE_BYTES + 1
        with self.assertRaises(ValueError):
            open_external.read_message(io.BytesIO(struct.pack("=I", oversized)))

    def test_rejects_truncated_body_and_non_object_json(self):
        with self.assertRaises(ValueError):
            open_external.read_message(io.BytesIO(struct.pack("=I", 10) + b"{}"))
        with self.assertRaises(ValueError):
            open_external.read_message(io.BytesIO(frame(["not", "a", "dict"])))


class OpenUrlTest(unittest.TestCase):
    def test_launches_gio_open_through_systemd_run(self):
        calls = []

        def fake_runner(cmd, **kwargs):
            calls.append((cmd, kwargs))
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        url = "https://example.com/path?q=a%20b%n%u&env=$HOME&dollars=$$"
        ok, err = open_external.open_url(
            url,
            runner=fake_runner,
            systemd_run="/bin/systemd-run",
            gio="/bin/gio",
        )
        self.assertTrue(ok)
        self.assertIsNone(err)
        self.assertEqual(len(calls), 1)
        cmd, kwargs = calls[0]
        self.assertEqual(
            cmd,
            [
                "/bin/systemd-run",
                "--user",
                "--quiet",
                "--wait",
                "--collect",
                "--slice=app.slice",
                "--expand-environment=no",
                "--property=KillMode=process",
                "--description=Open link from Cinny",
                "--",
                "/bin/gio",
                "open",
                "--",
                url,
            ],
        )
        self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(kwargs["stdout"], subprocess.DEVNULL)
        self.assertEqual(kwargs["stderr"], subprocess.PIPE)
        self.assertFalse(kwargs["check"])
        self.assertGreater(kwargs["timeout"], 0)

    def test_invalid_url_does_not_invoke_runner(self):
        called = False

        def fake_runner(*_args, **_kwargs):
            nonlocal called
            called = True
            raise AssertionError("runner must not be called")

        ok, err = open_external.open_url("file:///etc/passwd", runner=fake_runner)
        self.assertFalse(ok)
        self.assertIsNotNone(err)
        self.assertFalse(called)

    def test_reports_runner_failure_and_timeout(self):
        def failing_runner(cmd, **_kwargs):
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="bus failed\n")

        ok, err = open_external.open_url("https://example.com", runner=failing_runner)
        self.assertFalse(ok)
        self.assertIn("bus failed", err)

        def timeout_runner(cmd, **_kwargs):
            raise subprocess.TimeoutExpired(cmd, 10)

        ok, err = open_external.open_url("https://example.com", runner=timeout_runner)
        self.assertFalse(ok)
        self.assertIn("timed out", err)


class HandleStreamTest(unittest.TestCase):
    def test_processes_valid_and_invalid_requests(self):
        opened = []

        def fake_opener(url):
            if open_external.validate_url(url) is None:
                return False, "invalid url"
            opened.append(url)
            return True, None

        stdin = io.BytesIO(
            frame({"url": "https://example.com/one"})
            + frame({"url": "javascript:alert(1)"})
            + frame({"url": "https://example.com/two"})
        )
        stdout = io.BytesIO()
        rc = open_external.handle_stream(stdin, stdout, opener=fake_opener)
        self.assertEqual(rc, 0)
        self.assertEqual(
            opened, ["https://example.com/one", "https://example.com/two"]
        )
        self.assertEqual(
            unframe_all(stdout.getvalue()),
            [
                {"ok": True},
                {"ok": False, "error": "invalid url"},
                {"ok": True},
            ],
        )


class BuiltManifestContractTest(unittest.TestCase):
    def test_extension_id_matches_native_host_manifest_when_configured(self):
        ext_dir = os.environ.get("CINNY_EXTENSION_DIR")
        host_manifest = os.environ.get("CINNY_NATIVE_MANIFEST")
        if not ext_dir or not host_manifest:
            self.skipTest("build-time manifest env vars not set")

        with open(os.path.join(ext_dir, "manifest.json"), encoding="utf-8") as f:
            ext = json.load(f)
        with open(host_manifest, encoding="utf-8") as f:
            host = json.load(f)

        ext_id = extension_id_from_key(ext["key"])
        self.assertEqual(host["allowed_origins"], [f"chrome-extension://{ext_id}/"])
        self.assertIn("contentSettings", ext["permissions"])
        self.assertTrue(os.access(host["path"], os.X_OK))


if __name__ == "__main__":
    unittest.main()
