import { App, Plugin, PluginSettingTab, Setting } from "obsidian";
import { computeContextEstimate } from "./contextMeter";
import { VIEW_TYPE_COMPANION, WikiCompanionView } from "./credibilityView";
import { readQuestionsSummary } from "./questionsProgress";
import { registerCitationPostProcessor } from "./sourceViewer";

interface CompanionSettings {
  modelOverride: string;
}

const DEFAULT_SETTINGS: CompanionSettings = {
  modelOverride: "auto",
};

export default class KarpathyWikiCompanionPlugin extends Plugin {
  settings: CompanionSettings = DEFAULT_SETTINGS;
  private statusBarEl: HTMLElement | null = null;

  async onload(): Promise<void> {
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
      callback: () => void this.activateView(),
    });

    this.statusBarEl = this.addStatusBarItem();
    registerCitationPostProcessor(this.app, (cb) => this.registerMarkdownPostProcessor(cb));
    this.addSettingTab(new CompanionSettingTab(this.app, this));

    this.registerEvent(this.app.workspace.on("file-open", () => void this.refreshAll()));
    this.registerEvent(this.app.vault.on("modify", () => void this.refreshAll()));

    await this.refreshAll();
  }

  async refreshAll(): Promise<void> {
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

  async activateView(): Promise<void> {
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

  async loadSettings(): Promise<void> {
    this.settings = Object.assign({}, DEFAULT_SETTINGS, await this.loadData());
  }

  async saveSettings(): Promise<void> {
    await this.saveData(this.settings);
    await this.refreshAll();
  }
}

class CompanionSettingTab extends PluginSettingTab {
  plugin: KarpathyWikiCompanionPlugin;

  constructor(app: App, plugin: KarpathyWikiCompanionPlugin) {
    super(app, plugin);
    this.plugin = plugin;
  }

  display(): void {
    const { containerEl } = this;
    containerEl.empty();
    new Setting(containerEl)
      .setName("Active Model (Context Meter)")
      .setDesc("Auto-detect from .claude/settings.json or override manually.")
      .addDropdown((dd) =>
        dd
          .addOption("auto", "Auto-detect")
          .addOption("claude-sonnet-5", "Claude Sonnet 5 (1M)")
          .addOption("claude-opus-5.5", "Claude Opus 5.5 (1M)")
          .addOption("gemini-4", "Gemini 4 (1M)")
          .addOption("gpt-6-luna", "GPT-6 Luna (128K)")
          .addOption("qwen3:4b", "Local Ollama qwen3:4b (32K)")
          .setValue(this.plugin.settings.modelOverride)
          .onChange(async (val) => {
            this.plugin.settings.modelOverride = val;
            await this.plugin.saveSettings();
          })
      );
  }
}
