var __defProp = Object.defineProperty;
var __getOwnPropDesc = Object.getOwnPropertyDescriptor;
var __getOwnPropNames = Object.getOwnPropertyNames;
var __hasOwnProp = Object.prototype.hasOwnProperty;
var __export = (target, all) => {
  for (var name in all)
    __defProp(target, name, { get: all[name], enumerable: true });
};
var __copyProps = (to, from, except, desc) => {
  if (from && typeof from === "object" || typeof from === "function") {
    for (let key of __getOwnPropNames(from))
      if (!__hasOwnProp.call(to, key) && key !== except)
        __defProp(to, key, { get: () => from[key], enumerable: !(desc = __getOwnPropDesc(from, key)) || desc.enumerable });
  }
  return to;
};
var __toCommonJS = (mod) => __copyProps(__defProp({}, "__esModule", { value: true }), mod);

// src/main.ts
var main_exports = {};
__export(main_exports, {
  default: () => KarpathyWikiCompanionPlugin
});
module.exports = __toCommonJS(main_exports);
var import_obsidian5 = require("obsidian");

// src/contextMeter.ts
var import_obsidian = require("obsidian");
var MODEL_WINDOWS = {
  "claude-sonnet-5": 1e6,
  "claude-opus-5.5": 1e6,
  "gemini-4": 1e6,
  "gpt-6-luna": 128e3,
  "qwen3:4b": 32768
};
function estimateCjkTokens(text) {
  const cjk = (text.match(/[\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]/g) || []).length;
  const ascii = text.replace(/[\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]/g, " ");
  const words = ascii.trim() ? ascii.trim().split(/\s+/).length : 0;
  return Math.round(cjk * 1.5 + words * 1.35);
}
async function detectModelName(app, overrideModel) {
  if (overrideModel && overrideModel !== "auto") {
    return { model: overrideModel, source: "plugin setting" };
  }
  try {
    const adapter = app.vault.adapter;
    if (await adapter.exists(".claude/settings.json")) {
      const raw = await adapter.read(".claude/settings.json");
      const parsed = JSON.parse(raw);
      if (parsed.model) {
        return { model: parsed.model, source: ".claude/settings.json" };
      }
    }
  } catch {
  }
  return { model: "claude-sonnet-5", source: "auto-detected default" };
}
async function computeContextEstimate(app, activeFile, overrideModel) {
  const { model, source } = await detectModelName(app, overrideModel);
  const key = Object.keys(MODEL_WINDOWS).find((k) => model.toLowerCase().includes(k)) || "claude-sonnet-5";
  const windowTokens = MODEL_WINDOWS[key] || 1e6;
  let usedTokens = 0;
  for (const corePath of ["CLAUDE.md", "wiki/00-index.md", "errata.md"]) {
    const f = app.vault.getAbstractFileByPath(corePath);
    if (f instanceof import_obsidian.TFile) {
      usedTokens += estimateCjkTokens(await app.vault.cachedRead(f));
    }
  }
  if (activeFile) {
    usedTokens += estimateCjkTokens(await app.vault.cachedRead(activeFile));
  }
  const percent = windowTokens > 0 ? Number((usedTokens / windowTokens * 100).toFixed(2)) : 0;
  return {
    model,
    windowTokens,
    usedTokens,
    percent,
    sourceLabel: source
  };
}

// src/credibilityView.ts
var import_obsidian4 = require("obsidian");

// src/questionsProgress.ts
var import_obsidian2 = require("obsidian");
async function readQuestionsSummary(app) {
  const f = app.vault.getAbstractFileByPath("questions.md");
  if (!(f instanceof import_obsidian2.TFile)) {
    return { open: [], answered: [], total: 0, percent: 0 };
  }
  const text = await app.vault.cachedRead(f);
  const open = [];
  const answered = [];
  for (const line of text.split("\n")) {
    const openMatch = line.match(/^\s*-\s*\[\s\]\s+(.+)$/);
    if (openMatch) open.push(openMatch[1].trim());
    const doneMatch = line.match(/^\s*-\s*\[[xX]\]\s+(.+)$/);
    if (doneMatch) answered.push(doneMatch[1].trim());
  }
  const total = open.length + answered.length;
  const percent = total > 0 ? Math.round(answered.length / total * 100) : 0;
  return { open, answered, total, percent };
}

// src/sourceViewer.ts
var import_obsidian3 = require("obsidian");
var FOOTNOTE_LINE_RE = /^\[\^([^\]]+)\]:\s*([^|\n]+?)\s*\|\s*"([^"]+)"(?:\s*\|\s*status:\s*(\w+))?/i;
function extractCitationsFromText(markdown) {
  const refs = [];
  for (const line of markdown.split("\n")) {
    const m = line.match(FOOTNOTE_LINE_RE);
    if (m) {
      refs.push({
        rawPath: m[2].trim(),
        quote: m[3].trim(),
        status: (m[4] || "unverified").toLowerCase()
      });
    }
  }
  return refs;
}
function findQuoteRange(content, quote) {
  const directIdx = content.indexOf(quote);
  if (directIdx !== -1) {
    return { start: directIdx, end: directIdx + quote.length };
  }
  const normQuote = quote.replace(/\s+/g, " ").trim();
  const escaped = normQuote.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/ /g, "\\s+");
  const re = new RegExp(escaped, "i");
  const match = re.exec(content);
  if (match && match.index !== void 0) {
    return { start: match.index, end: match.index + match[0].length };
  }
  return null;
}
async function openSourceSideBySide(app, rawPath, quote) {
  const normalized = rawPath.replace(/^\/+/, "");
  const file = app.vault.getAbstractFileByPath(normalized);
  if (!(file instanceof import_obsidian3.TFile)) {
    new import_obsidian3.Notice(`Source file not found in vault: ${normalized}`);
    return;
  }
  const leaf = app.workspace.getLeaf("split", "vertical");
  await leaf.openFile(file);
  const content = await app.vault.cachedRead(file);
  const range = findQuoteRange(content, quote);
  if (!range) {
    new import_obsidian3.Notice(`Opened ${file.name}, exact quote not found.`);
    return;
  }
  const view = leaf.view;
  if (view instanceof import_obsidian3.MarkdownView && view.editor) {
    const startPos = view.editor.offsetToPos(range.start);
    const endPos = view.editor.offsetToPos(range.end);
    view.editor.setSelection(startPos, endPos);
    view.editor.scrollIntoView({ from: startPos, to: endPos }, true);
  }
  window.setTimeout(() => {
    const container = leaf.view.containerEl.querySelector(".markdown-preview-view");
    if (!container) return;
    container.querySelectorAll("mark.kwc-quote-highlight").forEach((el) => {
      el.replaceWith(document.createTextNode(el.textContent || ""));
    });
    const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT);
    const needle = quote.slice(0, 60).trim();
    let node;
    while (node = walker.nextNode()) {
      const txt = node.nodeValue || "";
      const idx = txt.indexOf(needle);
      if (idx !== -1 && node.parentElement) {
        const before = document.createTextNode(txt.slice(0, idx));
        const mark = document.createElement("mark");
        mark.className = "kwc-quote-highlight";
        mark.textContent = txt.slice(idx, idx + Math.min(quote.length, txt.length - idx));
        const after = document.createTextNode(txt.slice(idx + mark.textContent.length));
        const parent = node.parentElement;
        parent.insertBefore(before, node);
        parent.insertBefore(mark, node);
        parent.insertBefore(after, node);
        parent.removeChild(node);
        mark.scrollIntoView({ behavior: "smooth", block: "center" });
        break;
      }
    }
  }, 150);
}
function registerCitationPostProcessor(app, registerFn) {
  registerFn((el, ctx) => {
    const footnotes = el.querySelectorAll(".footnotes li, li[id^='fn']");
    footnotes.forEach((li) => {
      const text = li.textContent || "";
      const match = text.match(/([^|\n]+?)\s*\|\s*"([^"]+)"/);
      if (!match) return;
      const rawPath = match[1].trim();
      const quote = match[2].trim();
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "kwc-open-source-btn";
      btn.textContent = "Inspect source";
      btn.addEventListener("click", (evt) => {
        evt.preventDefault();
        evt.stopPropagation();
        void openSourceSideBySide(app, rawPath, quote);
      });
      li.appendChild(btn);
    });
    const sourceFile = app.vault.getAbstractFileByPath(ctx.sourcePath);
    if (!(sourceFile instanceof import_obsidian3.TFile)) return;
    el.querySelectorAll("a.footnote-link").forEach((link) => {
      link.addEventListener("click", async (evt) => {
        if (!evt.altKey) return;
        evt.preventDefault();
        const rawText = await app.vault.cachedRead(sourceFile);
        const refs = extractCitationsFromText(rawText);
        if (refs.length > 0) {
          void openSourceSideBySide(app, refs[0].rawPath, refs[0].quote);
        }
      });
    });
  });
}

// src/credibilityView.ts
var VIEW_TYPE_COMPANION = "karpathy-wiki-credibility";
var WikiCompanionView = class extends import_obsidian4.ItemView {
  constructor(leaf, getModelOverride) {
    super(leaf);
    this.filterToActive = true;
    this.getModelOverride = getModelOverride;
  }
  getViewType() {
    return VIEW_TYPE_COMPANION;
  }
  getDisplayText() {
    return "Wiki Companion";
  }
  async onOpen() {
    await this.render();
  }
  async render() {
    const root = this.containerEl.children[1];
    root.empty();
    root.addClass("kwc-panel");
    const activeFile = this.app.workspace.getActiveFile();
    const ctx = await computeContextEstimate(this.app, activeFile, this.getModelOverride());
    const qSum = await readQuestionsSummary(this.app);
    const ctxCard = root.createDiv({ cls: "kwc-card" });
    ctxCard.createEl("h4", { text: "Context Window & Cache" });
    ctxCard.createEl("div", {
      cls: "kwc-meta",
      text: `${ctx.model} (${ctx.sourceLabel}) \u2022 Prompt cache: ON`
    });
    const pctText = `${ctx.usedTokens.toLocaleString()} / ${ctx.windowTokens.toLocaleString()} tokens (${ctx.percent}%)`;
    ctxCard.createEl("div", { cls: "kwc-small", text: pctText });
    const ctxBar = ctxCard.createDiv({ cls: "kwc-bar-track" });
    const ctxFill = ctxBar.createDiv({ cls: "kwc-bar-fill kwc-bar-ok" });
    if (ctx.percent >= 70) ctxFill.addClass("kwc-bar-danger");
    else if (ctx.percent >= 40) ctxFill.addClass("kwc-bar-warn");
    ctxFill.style.width = `${Math.min(100, Math.max(2, ctx.percent))}%`;
    const qCard = root.createDiv({ cls: "kwc-card" });
    const qHead = qCard.createDiv({ cls: "kwc-row-between" });
    qHead.createEl("h4", { text: "Open Questions" });
    const qLink = qHead.createEl("a", { text: `${qSum.answered.length}/${qSum.total} (${qSum.percent}%)`, cls: "kwc-link" });
    qLink.addEventListener("click", () => {
      const f = this.app.vault.getAbstractFileByPath("questions.md");
      if (f instanceof import_obsidian4.TFile) void this.app.workspace.getLeaf(false).openFile(f);
    });
    const qBar = qCard.createDiv({ cls: "kwc-bar-track" });
    const qFill = qBar.createDiv({ cls: "kwc-bar-fill kwc-bar-ok" });
    qFill.style.width = `${qSum.percent}%`;
    if (qSum.open.length > 0) {
      const ul = qCard.createEl("ul", { cls: "kwc-q-list" });
      for (const q of qSum.open.slice(0, 4)) {
        ul.createEl("li", { text: q });
      }
    }
    if (activeFile) {
      const activeContent = await this.app.vault.cachedRead(activeFile);
      const refs = extractCitationsFromText(activeContent);
      if (refs.length > 0) {
        const citCard = root.createDiv({ cls: "kwc-card" });
        citCard.createEl("h4", { text: `Page Citations (${refs.length})` });
        for (const r of refs.slice(0, 8)) {
          const row = citCard.createDiv({ cls: "kwc-cit-row" });
          row.createSpan({ cls: `kwc-pill kwc-pill-${r.status}`, text: r.status });
          const link = row.createEl("a", {
            cls: "kwc-link",
            text: `${r.rawPath}: "${r.quote.slice(0, 46)}${r.quote.length > 46 ? "..." : ""}"`
          });
          link.addEventListener("click", () => void openSourceSideBySide(this.app, r.rawPath, r.quote));
        }
      }
    }
    const srcHeader = root.createDiv({ cls: "kwc-row-between kwc-section-title" });
    srcHeader.createEl("h4", { text: "Source Credibility" });
    const toggleBtn = srcHeader.createEl("button", {
      cls: "kwc-toggle-btn",
      text: this.filterToActive ? "Active Page" : "All Sources"
    });
    toggleBtn.addEventListener("click", () => {
      this.filterToActive = !this.filterToActive;
      void this.render();
    });
    const records = await this.loadSourceRecords();
    const activeRel = activeFile?.path || "";
    const shown = this.filterToActive && activeRel ? records.filter((r) => r.cited_in.includes(activeRel) || r.needs_recheck.includes(activeRel)) : records;
    if (shown.length === 0) {
      root.createEl("div", {
        cls: "kwc-meta",
        text: this.filterToActive ? "No tracked sources linked to this note yet. Click 'Active Page' to view all." : "No files in sources/ yet."
      });
      return;
    }
    for (const rec of shown) {
      const card = root.createDiv({ cls: "kwc-card" });
      const top = card.createDiv({ cls: "kwc-row-between" });
      const titleLink = top.createEl("a", { text: rec.name, cls: "kwc-source-title" });
      titleLink.addEventListener("click", () => {
        const f = this.app.vault.getAbstractFileByPath(rec.filePath);
        if (f instanceof import_obsidian4.TFile) void this.app.workspace.getLeaf(false).openFile(f);
      });
      top.createSpan({ cls: `kwc-pill kwc-pill-${rec.status}`, text: rec.status.toUpperCase() });
      card.createEl("div", {
        cls: "kwc-meta",
        text: `${rec.category} (${rec.platform}) \u2022 Author: ${rec.named_author ? "Yes" : "No"} \u2022 Corrections: ${rec.corrections_issued}`
      });
      const totalClaims = rec.counts.supported + rec.counts.contested + rec.counts.unverified + rec.counts.refuted;
      card.createEl("div", {
        cls: "kwc-small",
        text: `${totalClaims} claims (${rec.counts.supported} supported, ${rec.counts.contested} contested, ${rec.counts.unverified} unverified, ${rec.counts.refuted} refuted)`
      });
      if (rec.errata_ids.length > 0) {
        card.createEl("div", { cls: "kwc-warn-text", text: `Errata: ${rec.errata_ids.join(", ")}` });
      }
      if (rec.needs_recheck.length > 0) {
        card.createEl("div", {
          cls: "kwc-warn-text",
          text: `Recheck flagged: ${rec.needs_recheck.length} page(s)`
        });
      }
    }
  }
  async loadSourceRecords() {
    const out = [];
    for (const f of this.app.vault.getMarkdownFiles()) {
      if (!f.path.startsWith("sources/")) continue;
      const cache = this.app.metadataCache.getFileCache(f);
      const fm = cache?.frontmatter || {};
      const counts = fm.counts || {};
      out.push({
        id: String(fm.id || f.basename),
        name: String(fm.name || f.basename),
        category: String(fm.category || "website"),
        platform: String(fm.platform || "web"),
        status: String(fm.status || "unverified").toLowerCase(),
        named_author: Boolean(fm.named_author),
        corrections_policy: Boolean(fm.corrections_policy),
        corrections_issued: Number(fm.corrections_issued || 0),
        counts: {
          supported: Number(counts.supported || 0),
          contested: Number(counts.contested || 0),
          unverified: Number(counts.unverified || 0),
          refuted: Number(counts.refuted || 0)
        },
        cited_in: Array.isArray(fm.cited_in) ? fm.cited_in : [],
        needs_recheck: Array.isArray(fm.needs_recheck) ? fm.needs_recheck : [],
        errata_ids: Array.isArray(fm.errata_ids) ? fm.errata_ids : [],
        filePath: f.path
      });
    }
    return out.sort((a, b) => a.name.localeCompare(b.name));
  }
};

// src/main.ts
var DEFAULT_SETTINGS = {
  modelOverride: "auto"
};
var KarpathyWikiCompanionPlugin = class extends import_obsidian5.Plugin {
  constructor() {
    super(...arguments);
    this.settings = DEFAULT_SETTINGS;
    this.statusBarEl = null;
  }
  async onload() {
    await this.loadSettings();
    this.registerView(
      VIEW_TYPE_COMPANION,
      (leaf) => new WikiCompanionView(leaf, () => this.settings.modelOverride)
    );
    this.addRibbonIcon("shield-check", "Open Wiki Companion", () => {
      void this.activateView();
    });
    this.addCommand({
      id: "open-karpathy-wiki-companion",
      name: "Open Wiki Companion Panel",
      callback: () => void this.activateView()
    });
    this.statusBarEl = this.addStatusBarItem();
    registerCitationPostProcessor(this.app, (cb) => this.registerMarkdownPostProcessor(cb));
    this.addSettingTab(new CompanionSettingTab(this.app, this));
    this.registerEvent(this.app.workspace.on("file-open", () => void this.refreshAll()));
    this.registerEvent(this.app.vault.on("modify", () => void this.refreshAll()));
    await this.refreshAll();
  }
  async refreshAll() {
    const active = this.app.workspace.getActiveFile();
    const ctx = await computeContextEstimate(this.app, active, this.settings.modelOverride);
    const q = await readQuestionsSummary(this.app);
    if (this.statusBarEl) {
      this.statusBarEl.setText(`Ctx ${ctx.percent}% (${ctx.model}) | Q ${q.answered.length}/${q.total}`);
    }
    for (const leaf of this.app.workspace.getLeavesOfType(VIEW_TYPE_COMPANION)) {
      if (leaf.view instanceof WikiCompanionView) {
        await leaf.view.render();
      }
    }
  }
  async activateView() {
    const { workspace } = this.app;
    let leaf = workspace.getLeavesOfType(VIEW_TYPE_COMPANION)[0];
    if (!leaf) {
      const rightLeaf = workspace.getRightLeaf(false);
      if (!rightLeaf) return;
      leaf = rightLeaf;
      await leaf.setViewState({ type: VIEW_TYPE_COMPANION, active: true });
    }
    workspace.revealLeaf(leaf);
  }
  async loadSettings() {
    this.settings = Object.assign({}, DEFAULT_SETTINGS, await this.loadData());
  }
  async saveSettings() {
    await this.saveData(this.settings);
    await this.refreshAll();
  }
};
var CompanionSettingTab = class extends import_obsidian5.PluginSettingTab {
  constructor(app, plugin) {
    super(app, plugin);
    this.plugin = plugin;
  }
  display() {
    const { containerEl } = this;
    containerEl.empty();
    new import_obsidian5.Setting(containerEl).setName("Active Model (Context Meter)").setDesc("Auto-detect from .claude/settings.json or override manually.").addDropdown(
      (dd) => dd.addOption("auto", "Auto-detect").addOption("claude-sonnet-5", "Claude Sonnet 5 (1M)").addOption("claude-opus-5.5", "Claude Opus 5.5 (1M)").addOption("gemini-4", "Gemini 4 (1M)").addOption("gpt-6-luna", "GPT-6 Luna (128K)").addOption("qwen3:4b", "Local Ollama qwen3:4b (32K)").setValue(this.plugin.settings.modelOverride).onChange(async (val) => {
        this.plugin.settings.modelOverride = val;
        await this.plugin.saveSettings();
      })
    );
  }
};
