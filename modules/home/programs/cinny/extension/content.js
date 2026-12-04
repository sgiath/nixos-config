(() => {
  const EVENT_NAME = "@openEventName@";

  function openExternal(url) {
    chrome.runtime.sendMessage({ type: "openExternal", url }, (response) => {
      const err =
        chrome.runtime.lastError?.message ||
        (response && response.ok !== true ? response.error || "failed to open url" : null);
      if (err) {
        console.error("cinny-open-external:", err);
      }
    });
  }

  function findAnchor(event) {
    const path = typeof event.composedPath === "function" ? event.composedPath() : [];
    for (const node of path) {
      if (node instanceof Element && node.localName === "a" && node.hasAttribute("href")) {
        return node;
      }
    }
    return event.target instanceof Element ? event.target.closest("a[href]") : null;
  }

  function anchorHref(anchor) {
    const href = anchor.href;
    if (typeof href === "string") return href;
    if (href && typeof href.baseVal === "string") return href.baseVal;
    return anchor.getAttribute("href") || "";
  }

  function handleLinkActivation(event) {
    if (!event.isTrusted || event.defaultPrevented || event.altKey) return;
    if (event.type === "click" && event.button !== 0) return;
    if (event.type === "auxclick" && event.button !== 1) return;

    const anchor = findAnchor(event);
    if (!anchor || anchor.hasAttribute("download")) return;

    const url = globalThis.cinnyIsExternalHttpUrl(anchorHref(anchor), document.baseURI);
    if (!url) return;

    event.preventDefault();
    openExternal(url);
  }

  window.addEventListener("click", handleLinkActivation, false);
  window.addEventListener("auxclick", handleLinkActivation, false);

  document.addEventListener(EVENT_NAME, (event) => {
    if (!navigator.userActivation?.isActive) return;
    const url = globalThis.cinnyIsExternalHttpUrl(event.detail, document.baseURI);
    if (url) openExternal(url);
  });
})();
