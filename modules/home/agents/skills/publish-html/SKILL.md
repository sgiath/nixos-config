---
name: publish-html
description: Publish or update one standalone HTML page at https://share.sgiath.dev when sgiath asks for a public link. Works from any project.
---

# Publish HTML

Only publish the page sgiath requested. Anyone with the URL can view it. Check the file for private data, secrets, and local dependencies first. If the intended audience or file is unclear, clarify before uploading. Inline required local assets in a copy and leave the original intact. Never upload a directory or sibling files.

Give each page a clear `<title>` and a concise `<meta name="description">` so link unfurls show useful text. Before uploading, the [publisher](scripts/publish-html) automatically injects any missing `share.sgiath.dev` favicon links (`icons/favicon.svg`, PNG icons, `apple-touch-icon.png`) and Open Graph / Twitter Card preview tags (using `https://share.sgiath.dev/icons/og-image.png`, 1200×630) near the top of `<head>` in the uploaded copy, leaving the source file untouched and preserving any explicit favicon or preview tags already in the HTML.

Run the [publisher](scripts/publish-html) from the current directory. The default URL uses the filename and a random suffix. Use a neutral `--slug` if the filename is sensitive.

```bash
~/.agents/skills/publish-html/scripts/publish-html ./report.html
~/.agents/skills/publish-html/scripts/publish-html --slug demo - < ./report.html
```

For a requested exact filename, use `--key demo.html`. This checks for an existing page before uploading. Avoid simultaneous uploads to the same name. Only use `--overwrite` when sgiath requests replacing that page.

```bash
~/.agents/skills/publish-html/scripts/publish-html --key demo.html --overwrite ./revised.html
```

Return the verified URL as a clickable link. If verification fails after upload, the page may already be public. Check that URL before retrying.

The helper sends the validated bytes to R2 bucket `sgiath-share` with Wrangler `--profile share --remote`, content type `text/html; charset=utf-8`, and cache control `no-store, no-transform` to prevent Cloudflare modifying the page. It verifies the public response byte for byte.

Use only the dedicated profile. If authentication fails, report the error without credentials. For setup on another host, run `wrangler auth create share --scopes account:read user:read workers:write zone:read` with sgiath present to approve the login.
