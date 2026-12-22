import { h, replace, sectionHead, externalLink } from "../lib/dom.js";
import { confirmButton, toast } from "../lib/ui.js";
import { api } from "../api.js";
import { metaLine } from "./rows.js";

const reasons = {
  diff_size: "large diff", source_size: "large source files", paths: "many changed files",
  binary: "binary content", encoding: "non-UTF-8 content", archive: "unsupported archive",
  git_entry: "unsupported Git entry", empty: "empty diff", timeout: "diff collection timed out",
  unavailable: "automated review unavailable", incomplete: "incomplete review",
  malicious: "possible malicious change", unsure: "uncertain intent",
};
const state = { ready: "awaiting review", external: "awaiting review", running: "reviewing", clean: "no malicious intent detected",
  malicious: "possible malicious change", unsure: "unable to determine intent", failed: "review incomplete", submitted: "check GitHub" };

const investigations = {
  ready: "awaiting review", checking: "checking T3…", running: "investigation in progress", complete: "investigation complete",
  incomplete: "investigation incomplete", unverified: "couldn’t verify investigation",
  changed: "changes moved · investigate again", submitted: "approval submitted · waiting for the security check",
  uncertain: "approval delivery uncertain · check GitHub",
};

function approvalQuestion(item) {
  const title = `${item.repo} #${item.number}`;
  if (item.status === "clean") return `Approve ${title} at ${item.head.slice(0, 10)} on GitHub?`;
  const merge = item.auto_merge ? "Auto-merge is on. The PR may merge immediately." : "Auto-merge is off.";
  return h("span", { class: "manual-approval" },
    h("strong", null, `Approve ${title} as sgiath on GitHub?`),
    h("span", null, "Commit ", h("code", null, item.head)),
    h("span", null, `Held for ${reasons[item.reason] ?? "independent review"}. Mythos issued no clearance.`),
    h("span", { class: item.auto_merge ? "accent" : "" }, `Your approval can clear the security check. ${merge}`));
}

function controls(item) {
  const manual = item.status === "external";
  if (item.pending) return h("span", { class: "caption" }, manual && !item.thread ? "opening T3…" : "checking eligibility…");
  const act = async (action) => {
    try {
      await api.securityAction(item, action);
      toast(action.startsWith("approve") ? "checking approval" : "review queued");
    } catch (error) {
      toast(error.message, "error");
    }
    await security.refresh();
  };
  if (item.investigation_token) {
    return h("button", { class: "btn small", type: "button", onclick: () => act("investigate") }, "Review in T3 Code");
  }
  if (!item.token) return null;
  if (item.status === "clean" || item.investigation === "complete") {
    return confirmButton({ label: "Approve as sgiath", question: approvalQuestion(item),
      confirm: "Submit approval", cancel: "Cancel", danger: false, focusCancel: manual,
      onConfirm: () => act(manual ? "approve_manual" : "approve") });
  }
  return h("button", { class: "btn small", type: "button", onclick: () => act("start") }, "Start review in T3");
}

function entry(item, detail) {
  const sha = item.head.slice(0, 10);
  const title = `${item.repo} #${item.number}`;
  const github = `https://github.com/CrazyEggInc/${encodeURIComponent(item.repo)}/pull/${item.number}/files`;
  const external = item.status === "external";
  const href = `#/security/${item.number}/${item.head}`;
  const thread = item.thread?.match(/(?:^|\()((?:https:\/\/app\.t3\.codes\/threads\/|t3-thread:\/\/v2\/)[\w%:-]+\/[\w%:-]+)\)?$/)?.[1];
  return h("article", { class: "security-review" },
    h("h2", null, detail ? title : external ? externalLink(github, title, "hi") : h("a", { href }, title),
      " · ", h("code", { title: item.head }, sha)),
    metaLine([reasons[item.reason] ?? "independent review required", h("strong", { class: "hi" }, investigations[item.investigation] ?? state[item.status]),
      !external && externalLink(github, "GitHub ↗"),
      !external && thread && externalLink(thread, "T3 thread ↗")]),
    (detail || external) && item.summary ? h("p", { class: "security-summary" }, item.summary) : null,
    item.error ? h("p", { class: "accent" }, item.error) : null,
    external ? h("div", { class: "actions" },
      thread && externalLink(thread, "Open in T3 Code ↗", "btn small"),
      controls(item),
      externalLink(github, "Review on GitHub ↗", "low")) :
      detail ? controls(item) : h("a", { href, class: "low" }, "view review →"));
}

export const security = {
  async mount(root, params, [number, head]) {
    const host = h("div");
    this.page = { host, number, head, cards: new Map() };
    replace(root, sectionHead("01", "security reviews", { tools: number ? h("a", { href: "#/security" }, "all holds") : null }),
      h("p", { class: "low" }, "Mythos 5.2 investigates the commit in T3. Read the report before approving. Only an independent writer can approve on GitHub."),
      host);
    await this.refresh();
  },

  async refresh() {
    const page = this.page;
    if (!page) return;
    try {
      const items = await api.security();
      if (page !== this.page) return;
      const { host, number, head } = page;
      const rows = number ? items.filter((r) => r.status !== "external" && String(r.number) === number && r.head === head) : items;
      const cards = new Map();
      for (const row of rows) {
        const key = JSON.stringify(row);
        cards.set(key, page.cards.get(key) ?? entry(row, !!number));
      }
      page.cards = cards;
      if (!cards.size) {
        replace(host, h("p", { class: "empty" }, number ? "No local review is available for this revision. Check the latest PR." : "No holds ready for independent review."));
        return;
      }
      const nodes = [...cards.values()];
      if (host.childElementCount === nodes.length && nodes.every((node, i) => node === host.children[i])) return;
      const focused = document.activeElement;
      host.replaceChildren(...nodes);
      if (host.contains(focused)) focused.focus({ preventScroll: true });
    } catch {
      if (page !== this.page) return;
      page.cards.clear();
      replace(page.host, h("p", { class: "empty accent" }, "Security review status is unavailable."));
    }
  },

  unmount() { this.page = null; },
};
