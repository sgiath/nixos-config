(() => {
  const CINNY_ORIGIN = "@cinnyOrigin@";
  const EVENT_NAME = "@openEventName@";
  const MATRIX_AUTH_RE =
    /^\/_matrix\/client\/[^/]+\/(?:auth\/[^/]+\/fallback(?:\/|$)|login\/(?:sso|cas)\/redirect(?:\/|$))/;
  const origOpen = window.open;

  window.open = function (url, target) {
    if (
      navigator.userActivation?.isActive &&
      target !== "_self" &&
      target !== "_parent" &&
      target !== "_top" &&
      url != null
    ) {
      const raw = url instanceof URL ? url.href : String(url);
      if (raw.length > 0) {
        try {
          const parsed = new URL(raw, document.baseURI);
          if (
            (parsed.protocol === "http:" || parsed.protocol === "https:") &&
            parsed.origin !== CINNY_ORIGIN &&
            !MATRIX_AUTH_RE.test(parsed.pathname)
          ) {
            document.dispatchEvent(new CustomEvent(EVENT_NAME, { detail: parsed.href }));
            return null;
          }
        } catch {
          // Fall through to native window.open for unparseable URLs.
        }
      }
    }
    return Reflect.apply(origOpen, this ?? window, arguments);
  };
})();
