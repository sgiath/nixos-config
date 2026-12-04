(() => {
  const CINNY_ORIGIN = "@cinnyOrigin@";
  const MATRIX_AUTH_RE =
    /^\/_matrix\/client\/[^/]+\/(?:auth\/[^/]+\/fallback(?:\/|$)|login\/(?:sso|cas)\/redirect(?:\/|$))/;

  function parseHttpUrl(rawUrl, baseUrl) {
    if (typeof rawUrl !== "string" || rawUrl.length === 0) return null;
    let parsed;
    try {
      parsed = baseUrl ? new URL(rawUrl, baseUrl) : new URL(rawUrl);
    } catch {
      return null;
    }
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return null;
    return parsed;
  }

  function cinnyIsMatrixAuthUrl(rawUrl, baseUrl) {
    const parsed = parseHttpUrl(rawUrl, baseUrl);
    return parsed !== null && MATRIX_AUTH_RE.test(parsed.pathname);
  }

  function cinnyIsExternalHttpUrl(rawUrl, baseUrl) {
    const parsed = parseHttpUrl(rawUrl, baseUrl);
    if (!parsed) return null;
    if (parsed.origin === CINNY_ORIGIN) return null;
    if (MATRIX_AUTH_RE.test(parsed.pathname)) return null;
    return parsed.href;
  }

  globalThis.CINNY_ORIGIN = CINNY_ORIGIN;
  globalThis.cinnyIsMatrixAuthUrl = cinnyIsMatrixAuthUrl;
  globalThis.cinnyIsExternalHttpUrl = cinnyIsExternalHttpUrl;
})();
