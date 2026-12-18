import { ItemView, TFile, WorkspaceLeaf } from "obsidian";
import { computeContextEstimate } from "./contextMeter";
import { readQuestionsSummary } from "./questionsProgress";
import { extractCitationsFromText, openSourceSideBySide } from "./sourceViewer";
import { SourceRecord } from "./types";

export const VIEW_TYPE_COMPANION = "karpathy-wiki-credibility";

export class WikiCompanionView extends ItemView {
  private filterToActive = true;
  private getModelOverride: () => string;

  constructor(leaf: WorkspaceLeaf, getModelOverride: () => string) {
    super(leaf);
    this.getModelOverride = getModelOverride;
  }

  getViewType(): string {
    return VIEW_TYPE_COMPANION;
  }

  getDisplayText(): string {
    return "Wiki Companion";
  }

  async onOpen(): Promise<void> {
    await this.render();
  }

  async render(): Promise<void> {
    const root = this.containerEl.children[1] as HTMLElement;
    root.empty();
    root.addClass("kwc-panel");

    const activeFile = this.app.workspace.getActiveFile();
    const ctx = await computeContextEstimate(this.app, activeFile, this.getModelOverride());
    const qSum = await readQuestionsSummary(this.app);

    // 1. Context Window Meter
    const ctxCard = root.createDiv({ cls: "kwc-card" });
    ctxCard.createEl("h4", { text: "Context Window & Cache" });
    ctxCard.createEl("div", {
      cls: "kwc-meta",
      text: `${ctx.model} (${ctx.sourceLabel}) • Prompt cache: ON`,
    });
    const pctText = `${ctx.usedTokens.toLocaleString()} / ${ctx.windowTokens.toLocaleString()} tokens (${ctx.percent}%)`;
    ctxCard.createEl("div", { cls: "kwc-small", text: pctText });
    const ctxBar = ctxCard.createDiv({ cls: "kwc-bar-track" });
    const ctxFill = ctxBar.createDiv({ cls: "kwc-bar-fill kwc-bar-ok" });
    if (ctx.percent >= 70) ctxFill.addClass("kwc-bar-danger");
    else if (ctx.percent >= 40) ctxFill.addClass("kwc-bar-warn");
    ctxFill.style.width = `${Math.min(100, Math.max(2, ctx.percent))}%`;

    // 2. Open-Questions Progress Bar
    const qCard = root.createDiv({ cls: "kwc-card" });
    const qHead = qCard.createDiv({ cls: "kwc-row-between" });
    qHead.createEl("h4", { text: "Open Questions" });
    const qLink = qHead.createEl("a", { text: `${qSum.answered.length}/${qSum.total} (${qSum.percent}%)`, cls: "kwc-link" });
    qLink.addEventListener("click", () => {
      const f = this.app.vault.getAbstractFileByPath("questions.md");
      if (f instanceof TFile) void this.app.workspace.getLeaf(false).openFile(f);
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

    // 3. Citations in Active Note (Side-by-Side Launcher)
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
            text: `${r.rawPath}: "${r.quote.slice(0, 46)}${r.quote.length > 46 ? "..." : ""}"`,
          });
          link.addEventListener("click", () => void openSourceSideBySide(this.app, r.rawPath, r.quote));
        }
      }
    }

    // 4. Source Credibility Cards
    const srcHeader = root.createDiv({ cls: "kwc-row-between kwc-section-title" });
    srcHeader.createEl("h4", { text: "Source Credibility" });
    const toggleBtn = srcHeader.createEl("button", {
      cls: "kwc-toggle-btn",
      text: this.filterToActive ? "Active Page" : "All Sources",
    });
    toggleBtn.addEventListener("click", () => {
      this.filterToActive = !this.filterToActive;
      void this.render();
    });

    const records = await this.loadSourceRecords();
    const activeRel = activeFile?.path || "";
    const shown = this.filterToActive && activeRel
      ? records.filter((r) => r.cited_in.includes(activeRel) || r.needs_recheck.includes(activeRel))
      : records;

    if (shown.length === 0) {
      root.createEl("div", {
        cls: "kwc-meta",
        text: this.filterToActive
          ? "No tracked sources linked to this note yet. Click 'Active Page' to view all."
          : "No files in sources/ yet.",
      });
      return;
    }

    for (const rec of shown) {
      const card = root.createDiv({ cls: "kwc-card" });
      const top = card.createDiv({ cls: "kwc-row-between" });
      const titleLink = top.createEl("a", { text: rec.name, cls: "kwc-source-title" });
      titleLink.addEventListener("click", () => {
        const f = this.app.vault.getAbstractFileByPath(rec.filePath);
        if (f instanceof TFile) void this.app.workspace.getLeaf(false).openFile(f);
      });
      top.createSpan({ cls: `kwc-pill kwc-pill-${rec.status}`, text: rec.status.toUpperCase() });

      card.createEl("div", {
        cls: "kwc-meta",
        text: `${rec.category} (${rec.platform}) • Author: ${rec.named_author ? "Yes" : "No"} • Corrections: ${rec.corrections_issued}`,
      });

      const totalClaims =
        rec.counts.supported + rec.counts.contested + rec.counts.unverified + rec.counts.refuted;
      card.createEl("div", {
        cls: "kwc-small",
        text: `${totalClaims} claims (${rec.counts.supported} supported, ${rec.counts.contested} contested, ${rec.counts.unverified} unverified, ${rec.counts.refuted} refuted)`,
      });

      if (rec.errata_ids.length > 0) {
        card.createEl("div", { cls: "kwc-warn-text", text: `Errata: ${rec.errata_ids.join(", ")}` });
      }
      if (rec.needs_recheck.length > 0) {
        card.createEl("div", {
          cls: "kwc-warn-text",
          text: `Recheck flagged: ${rec.needs_recheck.length} page(s)`,
        });
      }
    }
  }

  private async loadSourceRecords(): Promise<SourceRecord[]> {
    const out: SourceRecord[] = [];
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
          refuted: Number(counts.refuted || 0),
        },
        cited_in: Array.isArray(fm.cited_in) ? fm.cited_in : [],
        needs_recheck: Array.isArray(fm.needs_recheck) ? fm.needs_recheck : [],
        errata_ids: Array.isArray(fm.errata_ids) ? fm.errata_ids : [],
        filePath: f.path,
      });
    }
    return out.sort((a, b) => a.name.localeCompare(b.name));
  }
}
