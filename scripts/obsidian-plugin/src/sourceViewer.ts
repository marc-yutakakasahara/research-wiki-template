import { App, MarkdownPostProcessorContext, MarkdownView, Notice, TFile } from "obsidian";
import { CitationRef } from "./types";

const FOOTNOTE_LINE_RE =
  /^\[\^([^\]]+)\]:\s*([^|\n]+?)\s*\|\s*"([^"]+)"(?:\s*\|\s*status:\s*(\w+))?/i;

export function extractCitationsFromText(markdown: string): CitationRef[] {
  const refs: CitationRef[] = [];
  for (const line of markdown.split("\n")) {
    const m = line.match(FOOTNOTE_LINE_RE);
    if (m) {
      refs.push({
        rawPath: m[2].trim(),
        quote: m[3].trim(),
        status: (m[4] || "unverified").toLowerCase(),
      });
    }
  }
  return refs;
}

function findQuoteRange(content: string, quote: string): { start: number; end: number } | null {
  const directIdx = content.indexOf(quote);
  if (directIdx !== -1) {
    return { start: directIdx, end: directIdx + quote.length };
  }
  // Whitespace-normalized fallback
  const normQuote = quote.replace(/\s+/g, " ").trim();
  const escaped = normQuote.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/ /g, "\\s+");
  const re = new RegExp(escaped, "i");
  const match = re.exec(content);
  if (match && match.index !== undefined) {
    return { start: match.index, end: match.index + match[0].length };
  }
  return null;
}

export async function openSourceSideBySide(app: App, rawPath: string, quote: string): Promise<void> {
  const normalized = rawPath.replace(/^\/+/, "");
  const file = app.vault.getAbstractFileByPath(normalized);
  if (!(file instanceof TFile)) {
    new Notice(`Source file not found in vault: ${normalized}`);
    return;
  }

  const leaf = app.workspace.getLeaf("split", "vertical");
  await leaf.openFile(file);

  const content = await app.vault.cachedRead(file);
  const range = findQuoteRange(content, quote);
  if (!range) {
    new Notice(`Opened ${file.name}, exact quote not found.`);
    return;
  }

  const view = leaf.view;
  if (view instanceof MarkdownView && view.editor) {
    const startPos = view.editor.offsetToPos(range.start);
    const endPos = view.editor.offsetToPos(range.end);
    view.editor.setSelection(startPos, endPos);
    view.editor.scrollIntoView({ from: startPos, to: endPos }, true);
  }

  // Also highlight matching text in reading mode container if present
  window.setTimeout(() => {
    const container = leaf.view.containerEl.querySelector(".markdown-preview-view");
    if (!container) return;
    container.querySelectorAll("mark.kwc-quote-highlight").forEach((el) => {
      el.replaceWith(document.createTextNode(el.textContent || ""));
    });
    const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT);
    const needle = quote.slice(0, 60).trim();
    let node: Node | null;
    while ((node = walker.nextNode())) {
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

export function registerCitationPostProcessor(
  app: App,
  registerFn: (cb: (el: HTMLElement, ctx: MarkdownPostProcessorContext) => void) => void
): void {
  registerFn((el: HTMLElement, ctx: MarkdownPostProcessorContext) => {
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

    // Make inline footnote links also jump to side-by-side source on Alt+Click
    const sourceFile = app.vault.getAbstractFileByPath(ctx.sourcePath);
    if (!(sourceFile instanceof TFile)) return;
    el.querySelectorAll("a.footnote-link").forEach((link) => {
      link.addEventListener("click", async (evt) => {
        if (!(evt as MouseEvent).altKey) return;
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
