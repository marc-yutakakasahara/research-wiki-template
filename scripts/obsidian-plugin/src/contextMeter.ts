import { App, TFile } from "obsidian";
import { ContextEstimate } from "./types";

export const MODEL_WINDOWS: Record<string, number> = {
  "claude-sonnet-5": 1_000_000,
  "claude-opus-5.5": 1_000_000,
  "gemini-4": 1_000_000,
  "gpt-6-luna": 128_000,
  "qwen3:4b": 32_768,
};

export function estimateCjkTokens(text: string): number {
  const cjk = (text.match(/[\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]/g) || []).length;
  const ascii = text.replace(/[\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]/g, " ");
  const words = ascii.trim() ? ascii.trim().split(/\s+/).length : 0;
  return Math.round(cjk * 1.5 + words * 1.35);
}

export async function detectModelName(app: App, overrideModel: string): Promise<{ model: string; source: string }> {
  if (overrideModel && overrideModel !== "auto") {
    return { model: overrideModel, source: "plugin setting" };
  }
  try {
    const adapter = app.vault.adapter;
    if (await adapter.exists(".claude/settings.json")) {
      const raw = await adapter.read(".claude/settings.json");
      const parsed = JSON.parse(raw) as { model?: string };
      if (parsed.model) {
        return { model: parsed.model, source: ".claude/settings.json" };
      }
    }
  } catch {
    // Fallback cleanly to Claude Code default
  }
  return { model: "claude-sonnet-5", source: "auto-detected default" };
}

export async function computeContextEstimate(
  app: App,
  activeFile: TFile | null,
  overrideModel: string
): Promise<ContextEstimate> {
  const { model, source } = await detectModelName(app, overrideModel);
  const key = Object.keys(MODEL_WINDOWS).find((k) => model.toLowerCase().includes(k)) || "claude-sonnet-5";
  const windowTokens = MODEL_WINDOWS[key] || 1_000_000;

  let usedTokens = 0;
  for (const corePath of ["CLAUDE.md", "wiki/00-index.md", "errata.md"]) {
    const f = app.vault.getAbstractFileByPath(corePath);
    if (f instanceof TFile) {
      usedTokens += estimateCjkTokens(await app.vault.cachedRead(f));
    }
  }
  if (activeFile) {
    usedTokens += estimateCjkTokens(await app.vault.cachedRead(activeFile));
  }

  const percent = windowTokens > 0 ? Number(((usedTokens / windowTokens) * 100).toFixed(2)) : 0;
  return {
    model,
    windowTokens,
    usedTokens,
    percent,
    sourceLabel: source,
  };
}
