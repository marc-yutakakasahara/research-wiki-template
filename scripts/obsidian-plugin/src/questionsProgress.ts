import { App, TFile } from "obsidian";
import { QuestionsSummary } from "./types";

export async function readQuestionsSummary(app: App): Promise<QuestionsSummary> {
  const f = app.vault.getAbstractFileByPath("questions.md");
  if (!(f instanceof TFile)) {
    return { open: [], answered: [], total: 0, percent: 0 };
  }
  const text = await app.vault.cachedRead(f);
  const open: string[] = [];
  const answered: string[] = [];
  for (const line of text.split("\n")) {
    const openMatch = line.match(/^\s*-\s*\[\s\]\s+(.+)$/);
    if (openMatch) open.push(openMatch[1].trim());
    const doneMatch = line.match(/^\s*-\s*\[[xX]\]\s+(.+)$/);
    if (doneMatch) answered.push(doneMatch[1].trim());
  }
  const total = open.length + answered.length;
  const percent = total > 0 ? Math.round((answered.length / total) * 100) : 0;
  return { open, answered, total, percent };
}
