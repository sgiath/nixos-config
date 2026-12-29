"""Observable behavior tests for publish-html's favicon and social preview injection.

Run: python3 -I -m unittest discover -s modules/home/agents/skills/publish-html/scripts -p 'test_*.py' -v
"""

import contextlib
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.machinery
import importlib.util
import io
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).with_name("publish-html")


def load_module():
    loader = importlib.machinery.SourceFileLoader("publish_html", str(SCRIPT))
    spec = importlib.util.spec_from_loader("publish_html", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class _HeadInspector(HTMLParser):
    """Independent parser verifying observable head metadata of uploaded HTML."""

    HEAD_TAGS = {
        "html", "head", "base", "basefont", "bgsound", "link", "meta",
        "title", "noscript", "noframes", "style", "script", "template",
    }

    INACTIVE_TAGS = {"template", "noscript", "noframes"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_head = True
        self.in_title = False
        self.inactive_depth = 0
        self.titles: list[str] = []
        self._title_buf: list[str] = []
        self.metas: list[dict[str, str | None]] = []
        self.links: list[dict[str, str | None]] = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in self.INACTIVE_TAGS:
            self.inactive_depth += 1
            return
        if self.inactive_depth > 0 or not self.in_head:
            return
        if tag not in self.HEAD_TAGS:
            self.in_head = False
            return
        attr_map = {k.lower(): v for k, v in attrs}
        if tag == "title":
            self.in_title = True
            self._title_buf = []
        elif tag == "meta":
            self.metas.append(attr_map)
        elif tag == "link":
            self.links.append(attr_map)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in self.INACTIVE_TAGS and self.inactive_depth > 0:
            self.inactive_depth -= 1
        elif tag == "head":
            self.in_head = False
        elif tag == "title" and self.in_title:
            self.in_title = False
            self.titles.append("".join(self._title_buf))

    def handle_data(self, data):
        if self.in_title:
            self._title_buf.append(data)


def inspect_head(html_bytes: bytes) -> _HeadInspector:
    parser = _HeadInspector()
    parser.feed(html_bytes.decode("utf-8"))
    parser.close()
    return parser


def meta_values(head: _HeadInspector, key: str, *, attr: str | None = None) -> list[str]:
    found = []
    for m in head.metas:
        if attr is not None:
            if (m.get(attr) or "").strip().lower() == key:
                found.append(m.get("content") or "")
        else:
            if (m.get("property") or m.get("name") or "").strip().lower() == key:
                found.append(m.get("content") or "")
    return found


class _FakeR2Server:
    """In-memory HTTP server standing in for https://share.sgiath.dev."""

    def __init__(self):
        self.objects: dict[str, tuple[bytes, str]] = {}
        store = self.objects

        class Handler(BaseHTTPRequestHandler):
            def do_HEAD(self):
                key = self.path.lstrip("/")
                if key in store:
                    body, ctype = store[key]
                    self.send_response(200)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                else:
                    self.send_response(404)
                    self.end_headers()

            def do_GET(self):
                key = self.path.lstrip("/")
                if key in store:
                    body, ctype = store[key]
                    self.send_response(200)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(404)
                    self.end_headers()

            def log_message(self, format, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.server.server_address
        self.base_url = f"http://{host}:{port}"

    def fake_run(self, cmd, *, input=None, **kwargs):
        # Capture `wrangler r2 object put <bucket>/<key> --content-type <ct> ... --pipe`
        put_idx = cmd.index("put")
        bucket_key = cmd[put_idx + 1]
        _, key = bucket_key.split("/", 1)
        ctype = cmd[cmd.index("--content-type") + 1]
        self.objects[key] = (input, ctype)
        return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


class PublishHtmlMetadataTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.r2 = _FakeR2Server()
        self.addCleanup(self.r2.close)
        self.temp = tempfile.TemporaryDirectory(prefix="publish-html-test-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)

    def publish(self, html: str, *extra_args: str, filename: str = "page.html") -> tuple[int, str, bytes]:
        src = self.base / filename
        src.write_text(html, encoding="utf-8")
        before = src.read_bytes()
        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            patch.object(self.mod.subprocess, "run", side_effect=self.r2.fake_run),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            rc = self.mod.main(
                [*extra_args, str(src)],
                base_url=self.r2.base_url,
                verify_retry_delay=0.0,
            )
        self.assertEqual(src.read_bytes(), before, "publish-html must never modify the source file")
        url = stdout.getvalue().strip()
        if rc != 0:
            self.fail(f"publish-html exited {rc}: {stderr.getvalue()}")
        key = url.removeprefix(self.r2.base_url + "/")
        return rc, url, self.r2.objects[key][0]

    def test_injects_default_favicons_and_preview_meta_into_standard_page(self):
        html = (
            "<!doctype html>\n"
            '<html lang="en">\n'
            "<head>\n"
            '<meta charset="utf-8">\n'
            "<title>Simpler tracking pipeline</title>\n"
            '<meta name="description" content="How events travel &amp; what changes.">\n'
            "<style>body { background: #050505; }</style>\n"
            "</head>\n"
            "<body><h1>Simpler tracking pipeline</h1></body>\n"
            "</html>\n"
        )
        _, url, uploaded = self.publish(html, "--key", "pipeline.html")
        head = inspect_head(uploaded)
        base = self.r2.base_url

        icon_hrefs = {
            link.get("href")
            for link in head.links
            if "icon" in (link.get("rel") or "").lower().split()
        }
        self.assertEqual(
            icon_hrefs,
            {
                f"{base}/icons/favicon.svg",
                f"{base}/icons/favicon-32x32.png",
                f"{base}/icons/favicon-16x16.png",
            },
        )
        apple_hrefs = [
            link.get("href")
            for link in head.links
            if "apple-touch-icon" in (link.get("rel") or "").lower().split()
        ]
        self.assertEqual(apple_hrefs, [f"{base}/icons/apple-touch-icon.png"])

        self.assertEqual(meta_values(head, "og:type", attr="property"), ["website"])
        self.assertEqual(meta_values(head, "og:site_name", attr="property"), ["127.0.0.1"])
        self.assertEqual(meta_values(head, "og:title", attr="property"), ["Simpler tracking pipeline"])
        self.assertEqual(meta_values(head, "og:description", attr="property"), ["How events travel & what changes."])
        self.assertEqual(meta_values(head, "og:url", attr="property"), [url])
        self.assertEqual(meta_values(head, "og:image", attr="property"), [f"{base}/icons/og-image.png"])
        self.assertEqual(meta_values(head, "og:image:type", attr="property"), ["image/png"])
        self.assertEqual(meta_values(head, "og:image:width", attr="property"), ["1200"])
        self.assertEqual(meta_values(head, "og:image:height", attr="property"), ["630"])

        self.assertEqual(meta_values(head, "twitter:card", attr="name"), ["summary_large_image"])
        self.assertEqual(meta_values(head, "twitter:title", attr="name"), ["Simpler tracking pipeline"])
        self.assertEqual(meta_values(head, "twitter:description", attr="name"), ["How events travel & what changes."])
        self.assertEqual(meta_values(head, "twitter:image", attr="name"), [f"{base}/icons/og-image.png"])

    def test_places_preview_tags_before_large_inline_style(self):
        big_css = "/* " + ("a" * 90_000) + " */"
        html = (
            '<!doctype html><html lang="en"><head>'
            '<meta charset="utf-8"><title>Report</title>'
            f"<style>{big_css}</style>"
            "</head><body><h1>Report</h1></body></html>"
        )
        _, _, uploaded = self.publish(html, "--key", "big-style.html")
        text = uploaded.decode("utf-8")
        charset_pos = text.index('<meta charset="utf-8">')
        og_pos = text.index('property="og:image"')
        icon_pos = text.index('icons/favicon.svg')
        style_pos = text.index("<style>")
        self.assertLess(charset_pos, og_pos)
        self.assertLess(og_pos, style_pos)
        self.assertLess(icon_pos, style_pos)
        self.assertLess(og_pos, 4096)

    def test_extracts_title_after_large_style_while_injecting_early(self):
        big_css = "/* " + ("x" * 90_000) + " */"
        html = (
            '<!doctype html><html><head><meta charset="utf-8">'
            f"<style>{big_css}</style>"
            "<title>Late Title</title></head><body><p>Body</p></body></html>"
        )
        _, _, uploaded = self.publish(html, "--key", "late-title.html")
        text = uploaded.decode("utf-8")
        self.assertLess(text.index('property="og:image"'), text.index("<style>"))
        head = inspect_head(uploaded)
        self.assertEqual(head.titles, ["Late Title"])
        self.assertEqual(meta_values(head, "og:title", attr="property"), ["Late Title"])

    def test_handles_html5_without_head_or_body_and_ignores_script_and_svg(self):
        html = (
            "<!doctype html>\n"
            '<html lang="en">\n'
            '<meta charset="utf-8">\n'
            "<!-- line sep \u2028 inside comment -->\n"
            "<title>Brno, Dublin &amp; Wicklow</title>\n"
            "<style>body{background:#050505}</style>\n"
            '<div class="wrap"><svg><title>Chart title</title></svg><p>Loading…</p></div>\n'
            '<script>const s = "</head><meta property=\\"og:image\\" content=\\"fake\\">";\u2028</script>\n'
        )
        _, _, uploaded = self.publish(html, "--key", "itinerary.html")
        head = inspect_head(uploaded)
        base = self.r2.base_url
        self.assertEqual(head.titles, ["Brno, Dublin & Wicklow"])
        self.assertEqual(meta_values(head, "og:title", attr="property"), ["Brno, Dublin & Wicklow"])
        self.assertEqual(meta_values(head, "og:image", attr="property"), [f"{base}/icons/og-image.png"])
        self.assertEqual(meta_values(head, "og:description"), [])
        self.assertEqual(meta_values(head, "twitter:description"), [])
        # Ensure &amp; is not double-escaped
        self.assertNotIn("&amp;amp;", uploaded.decode("utf-8"))
        # Ensure injected tags precede <style> and <div>
        text = uploaded.decode("utf-8")
        self.assertLess(text.index('property="og:image"'), text.index("<style>"))
        self.assertLess(text.index('icons/favicon.svg'), text.index('<div class="wrap">'))

    def test_preserves_explicit_custom_favicon_and_og_image(self):
        html = (
            "<!doctype html><html><head>"
            '<meta charset="utf-8">'
            "<title>Custom</title>"
            '<link rel="icon" href="https://example.com/custom.ico">'
            '<meta property="og:image" content="https://example.com/custom.png">'
            "</head><body><h1>Custom</h1></body></html>"
        )
        _, _, uploaded = self.publish(html, "--key", "custom.html")
        head = inspect_head(uploaded)
        icon_hrefs = [
            link.get("href")
            for link in head.links
            if "icon" in (link.get("rel") or "").lower().split()
        ]
        self.assertEqual(icon_hrefs, ["https://example.com/custom.ico"])
        self.assertEqual(
            [l for l in head.links if "apple-touch-icon" in (l.get("rel") or "").lower().split()],
            [],
        )
        self.assertEqual(meta_values(head, "og:image", attr="property"), ["https://example.com/custom.png"])
        self.assertEqual(meta_values(head, "twitter:image", attr="name"), ["https://example.com/custom.png"])
        self.assertEqual(meta_values(head, "og:image:width"), [])
        self.assertEqual(meta_values(head, "og:image:height"), [])
        self.assertEqual(meta_values(head, "og:image:type"), [])

    def test_title_falls_back_to_h1_or_key_slug_when_missing(self):
        _, _, uploaded_h1 = self.publish(
            "<!doctype html><html><body><h1>From Heading</h1><p>Text</p></body></html>",
            "--key",
            "fallback-h1.html",
        )
        head_h1 = inspect_head(uploaded_h1)
        self.assertEqual(head_h1.titles, ["From Heading"])
        self.assertEqual(meta_values(head_h1, "og:title", attr="property"), ["From Heading"])

        _, _, uploaded_slug = self.publish(
            "<!doctype html><html><body><p>No title or heading</p></body></html>",
            "--key",
            "quarterly-review-a1b2c3d4e5f6.html",
        )
        head_slug = inspect_head(uploaded_slug)
        self.assertEqual(head_slug.titles, ["quarterly-review"])
        self.assertEqual(meta_values(head_slug, "og:title", attr="property"), ["quarterly-review"])

    def test_republishing_already_enriched_html_is_idempotent(self):
        html = (
            "<!doctype html><html><head>"
            '<meta charset="utf-8"><title>Stable</title>'
            '<meta name="description" content="Desc">'
            "</head><body><p>Hi</p></body></html>"
        )
        _, _, first = self.publish(html, "--key", "stable.html")
        self.assertIn('property="og:image"', first.decode("utf-8"))
        self.assertIn('icons/favicon.svg', first.decode("utf-8"))
        _, _, second = self.publish(first.decode("utf-8"), "--key", "stable.html", "--overwrite")
        self.assertEqual(second, first)

    def test_does_not_inject_metadata_inside_noscript(self):
        html = (
            "<!doctype html><html><head>"
            '<meta charset="utf-8"><title>NoScript</title>'
            '<noscript><link rel="stylesheet" href="fallback.css"><link rel="icon" href="ignored.ico"></noscript>'
            "</head><body><h1>NoScript</h1></body></html>"
        )
        _, _, uploaded = self.publish(html, "--key", "noscript.html")
        text = uploaded.decode("utf-8")
        # Metadata must not land inside <noscript>...</noscript>
        noscript_start = text.index("<noscript>")
        noscript_end = text.index("</noscript>") + len("</noscript>")
        og_pos = text.index('property="og:image"')
        icon_pos = text.index("icons/favicon.svg")
        self.assertFalse(noscript_start < og_pos < noscript_end)
        self.assertFalse(noscript_start < icon_pos < noscript_end)
        head = inspect_head(uploaded)
        self.assertEqual(meta_values(head, "og:image", attr="property"), [f"{self.r2.base_url}/icons/og-image.png"])

    def test_no_head_prefers_opening_boundary_over_late_body_or_text(self):
        big_css = "/* " + ("z" * 90_000) + " */"
        html_big = f"<!doctype html><html><style>{big_css}</style><title>Big</title><body><p>Hi</p></body></html>"
        _, _, uploaded_big = self.publish(html_big, "--key", "nohead-big.html")
        text_big = uploaded_big.decode("utf-8")
        self.assertLess(text_big.index('property="og:image"'), text_big.index("<style>"))
        self.assertLess(text_big.index('property="og:image"'), 4096)

        html_text = "<html>Welcome! <b>Start</b></html>"
        _, _, uploaded_text = self.publish(html_text, "--key", "nohead-text.html")
        text_out = uploaded_text.decode("utf-8")
        self.assertLess(text_out.index('property="og:image"'), text_out.index("Welcome!"))
        self.assertLess(text_out.index("icons/favicon.svg"), text_out.index("Welcome!"))

    def test_recognizes_og_image_url_as_custom_preview_image(self):
        html = (
            "<!doctype html><html><head>"
            '<meta charset="utf-8"><title>Custom OG URL</title>'
            '<meta property="og:image:url" content="https://example.com/alt.png">'
            "</head><body><h1>Custom OG URL</h1></body></html>"
        )
        _, _, uploaded = self.publish(html, "--key", "og-url.html")
        head = inspect_head(uploaded)
        self.assertEqual(meta_values(head, "og:image:url", attr="property"), ["https://example.com/alt.png"])
        self.assertEqual(meta_values(head, "og:image", attr="property"), [])
        self.assertEqual(meta_values(head, "twitter:image", attr="name"), ["https://example.com/alt.png"])
        self.assertEqual(meta_values(head, "og:image:width"), [])
        self.assertEqual(meta_values(head, "og:image:height"), [])
        self.assertEqual(meta_values(head, "og:image:type"), [])

    def test_preserves_utf8_bom_and_stays_in_standards_mode(self):
        html = (
            "\ufeff<!doctype html>\n"
            '<html lang="en">\n'
            "<head>\n"
            '<meta charset="utf-8">\n'
            "<title>BOM Page</title>\n"
            "</head>\n"
            "<body><h1>BOM Page</h1></body>\n"
            "</html>\n"
        )
        _, _, first = self.publish(html, "--key", "bom.html")
        text = first.decode("utf-8")
        self.assertTrue(text.startswith("\ufeff<!doctype html>"))
        head = inspect_head(first.removeprefix(b"\xef\xbb\xbf"))
        self.assertEqual(head.titles, ["BOM Page"])
        self.assertEqual(meta_values(head, "og:title", attr="property"), ["BOM Page"])
        self.assertEqual(meta_values(head, "og:image", attr="property"), [f"{self.r2.base_url}/icons/og-image.png"])
        _, _, second = self.publish(text, "--key", "bom.html", "--overwrite")
        self.assertEqual(second, first)

    def test_nonbreaking_space_closes_implicit_head_before_body_meta(self):
        html = (
            '<!doctype html><html itemscope><title>T</title>&nbsp;'
            '<meta itemprop="name" content="Real"><p>Hello</p></html>'
        )
        _, _, uploaded = self.publish(html, "--key", "nbsp.html")
        text = uploaded.decode("utf-8")
        nbsp_pos = text.index("&nbsp;")
        self.assertLess(text.index('property="og:image"'), nbsp_pos)
        self.assertLess(text.index("icons/favicon.svg"), nbsp_pos)


if __name__ == "__main__":
    unittest.main()
