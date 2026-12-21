import { h, replace, sectionHead, externalLink } from "../lib/dom.js";
import { confirmButton, toast } from "../lib/ui.js";
import { api } from "../api.js";
import { metaLine } from "./rows.js";

const reasons = { diff_size: "large diff", source_size: "large source files", paths: "many changed files" };
const state = { ready: "awaiting review", running: "reviewing", clean: "no malicious intent detected",
  malicious: "possible malicious change", unsure: "unable to determine intent", failed: "review incomplete", submitted: "check GitHub" };

function controls(item) {
  if (item.pending) return h("span", { class: "caption" }, "checking eligibility…");
  if (!item.token) return null;
  const act = async (action) => {
    try {
      await api.securityAction(item, action);
      toast(action === "start" ? "review queued" : "checking approval");
    } catch (error) {
      toast(error.message, "error");
    }
    await security.refresh();
  };
  if (item.status === "clean") {
    return confirmButton({ label: "Approve as sgiath", question: `Approve #${item.number} at ${item.head.slice(0, 10)} on GitHub?`,
      confirm: "Submit approval", cancel: "Cancel", danger: false, onConfirm: () => act("approve") });
  }
  return h("button", { class: "btn small", type: "button", onclick: () => act("start") }, "Start review in T3");
}

function entry(item, detail) {
  const sha = item.head.slice(0, 10);
  const title = `ce #${item.number}`;
  const href = `#/security/${item.number}/${item.head}`;
  const thread = item.thread?.match(/(?:^|\()((?:https:\/\/app\.t3\.codes\/threads\/|t3-thread:\/\/v2\/)[\w%:-]+\/[\w%:-]+)\)?$/)?.[1];
  return h("article", { class: "security-review" },
    h("h2", null, detail ? title : h("a", { href }, title), " · ", h("code", { title: item.head }, sha)),
    metaLine([reasons[item.reason], h("strong", { class: "hi" }, state[item.status]),
      externalLink(`https://github.com/CrazyEggInc/ce/pull/${item.number}/files`, "GitHub ↗"),
      thread && externalLink(thread, "T3 thread ↗")]),
    detail && item.summary ? h("p", { class: "security-summary" }, item.summary) : null,
    item.error ? h("p", { class: "accent" }, item.error) : null,
    detail ? controls(item) : h("a", { href, class: "low" }, "view review →"));
}

export const security = {
  async mount(root, params, [number, head]) {
    const host = h("div");
    this.page = { host, number, head };
    replace(root, sectionHead("01", "security reviews", { tools: number ? h("a", { href: "#/security" }, "all holds") : null }),
      h("p", { class: "low" }, "Mythos 5.2 high reviews the complete change for signs of abuse. Only an independent writer can approve on GitHub."),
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
      const rows = number ? items.filter((r) => String(r.number) === number && r.head === head) : items;
      const sig = JSON.stringify(rows);
      if (page.sig === sig) return;
      page.sig = sig;
      replace(host, rows.length ? rows.map((r) => entry(r, !!number)) :
        h("p", { class: "empty" }, number ? "No active size hold on this revision. Check the latest PR." : "No size holds awaiting review."));
    } catch {
      page.sig = null;
      replace(page.host, h("p", { class: "empty accent" }, "Security review status is unavailable."));
    }
  },

  unmount() { this.page = null; },
};
