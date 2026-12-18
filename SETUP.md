# Setup Guide

Follow these steps to deploy your own private automated Research Wiki on GitHub Actions.

---

## 1. Prerequisites

- **GitHub account** (GitHub Free includes ~2,000 Linux minutes/month for private repositories).
- **Claude Pro subscription** + [Claude Code CLI](https://docs.anthropic.com/en/docs/claude-code) installed locally.
- **Google Drive** *(optional, for dropping new `.md` / `.txt` notes remotely without using git)*.
- **Obsidian** (for reading, searching, and editing your vault).
- **macOS / Linux tools** locally: `git`, Python 3.11+, `rclone` (`brew install rclone` on macOS, if syncing from Drive), and optionally `gh` (GitHub CLI).

---

## 2. Create Your Private Repository & Clone Locally

> [!IMPORTANT]
> **Keep the repository Private.** Published wiki pages and personal notes belong in a private repo unless you explicitly intend to make them public.

1. On GitHub, click **Use this template → Create a new repository**, set visibility to **Private** (with default **SHA-1** git hashing), and create your repo.
2. Clone it locally (for example to `~/WikiVault`):
   ```bash
   git clone https://github.com/<OWNER>/<REPO>.git ~/WikiVault
   cd ~/WikiVault
   ```
3. *(Optional, for running tests or manual scripts locally)* Create a Python virtual environment and install dependencies:
   ```bash
   python3 -m venv ~/.wiki-venv
   ~/.wiki-venv/bin/python -m pip install -r requirements.txt pytest
   ```
4. Copy `.env.example` to `.env` (`.env` is git-ignored—never commit secrets):
   ```bash
   cp .env.example .env
   ```

---

## 3. Configure Google Drive Sync (`rclone`) *(Optional)*

If you drop `.md` or `.txt` files directly into `~/WikiVault/raw/` and let Obsidian Git push them, you can skip this step and leave `WIKI_DRIVE_RAW` unset. Otherwise:

1. Create a Google Drive folder for incoming raw `.md` / `.txt` files (for example `My Drive/Wiki/raw`).
2. Create a read-only `rclone` remote locally:
   ```bash
   rclone config create gdrive drive scope=drive.readonly
   ```
   Complete Google sign-in in the browser window that opens.
3. Test listing your `raw/` folder:
   - **If your folder is in My Drive:**
     ```bash
     rclone lsf "gdrive:Wiki/raw"
     ```
     Your `WIKI_DRIVE_RAW` value will be `gdrive:Wiki/raw`.
   - **If your folder is synced via Google Drive for Desktop (`Computers` tab):**
     Open the parent `Wiki` folder in Drive in your browser, copy its folder ID from `https://drive.google.com/drive/folders/<FOLDER_ID>`, and test:
     ```bash
     rclone lsf "gdrive,root_folder_id=<FOLDER_ID>:raw"
     ```
     Your `WIKI_DRIVE_RAW` value will be `gdrive,root_folder_id=<FOLDER_ID>:raw`.
4. Print or copy your `rclone` config file path for Step 4:
   ```bash
   rclone config file
   ```

---

## 4. Add GitHub Secrets & Variables

Open your repository on GitHub → **Settings → Secrets and variables → Actions**.

### Repository Secrets (*Secrets* tab → *New repository secret*)

| Secret Name | How to Get It |
|---|---|
| `CLAUDE_CODE_OAUTH_TOKEN` | Run `claude setup-token` in your local terminal, sign in with your Claude Pro account, and paste the printed token. *(Never set `ANTHROPIC_API_KEY` unless you intentionally want pay-per-token API billing.)* |
| `RCLONE_CONFIG` | *(Required only if using Google Drive)* Paste the entire contents of the `rclone.conf` file shown by `rclone config file` (e.g. `cat "$(rclone config file | tail -1)" \| pbcopy` on macOS). |

### Repository Variable (*Variables* tab → *New repository variable*)

| Variable Name | Value |
|---|---|
| `WIKI_DRIVE_RAW` | *(Required only if using Google Drive)* The exact remote path that worked in Step 3 (e.g. `gdrive:Wiki/raw` or `gdrive,root_folder_id=<ID>:raw`). |

---

## 5. Customize Schedule & Run First Cloud Test

1. Open [`.github/workflows/wiki.yml`](.github/workflows/wiki.yml) and uncomment the `schedule:` block (after adding your secrets), adjusting the UTC `cron` times (both under `on.schedule` **and** in the `Pick the action` `case` block) to match your local timezone:
   - `17 */4 * * *` — Ingest check every 4 hours (exits in seconds if nothing is new)
   - `0 1 * * 0` — Weekly lint (Sunday 09:00 UTC+8)
   - `0 2 * * 0` — Weekly newsletter (Sunday 10:00 UTC+8)
2. Drop one small `.md` test note into Google Drive `raw/` (or local `~/WikiVault/raw/` and push).
3. On GitHub: **Actions → Wiki runner → Run workflow → `action: ingest`**.
4. Confirm:
   - Workflow completes with `success` (or exit code `42` cleanly if Claude hits its 5-hour Pro limit).
   - Commit `Auto-ingest (1 source(s))` is pushed to `main`.

---

## 6. Connect Obsidian (`~/WikiVault`)

1. Open Obsidian → **Open folder as vault** → select **`~/WikiVault`** (click **Trust author and enable plugins** when prompted).
2. In **Settings → Community plugins**, verify **`Karpathy Wiki Companion`** is enabled.
3. Install **`Git`** (by Vinzent) from Community plugins and configure **Settings → Git**:
   - **Automatic → Auto commit-and-sync interval (minutes):** `10`
   - **Automatic → Auto commit-and-sync after stopping file edits:** On
   - **Automatic → Auto pull interval (minutes):** `10`
   - **Sync → Pull on startup:** On
4. Test sync once via **`Cmd/Ctrl + P` → `Git: Pull`**.
5. *(Optional, recommended for web articles)* Install the **Obsidian Web Clipper** browser extension (configured to save new clips into `raw/`) paired with the **Auto Download Images After Web Clipping** community plugin so clipped remote images save locally into `raw/assets/`.

---

## 7. Common Commands & Tests

Run the full test suite (using an isolated temp state directory so `.wiki-state/` stays untouched):

```bash
TMP_STATE=$(mktemp -d)
cd ~/WikiVault/scripts
WIKI_ROOT=~/WikiVault WIKI_GIT_DIR=~/WikiVault/.git WIKI_STATE_DIR="$TMP_STATE" \
  ~/.wiki-venv/bin/python -m pytest tests -q
rm -rf "$TMP_STATE"
```

Useful manual maintenance commands (locally or via GitHub Actions `Run workflow`):

- **Ingest new sources:** `python scripts/wiki_runner.py ingest`
- **Weekly lint + connect:** `python scripts/wiki_runner.py lint`
- **Cross-link least-connected pages:** `python scripts/wiki_runner.py connect --limit 20`
- **Ask a question across the wiki:** `python scripts/wiki_runner.py ask "What do these papers say about ...?"`
- **Check link graph health:** `python scripts/link_graph.py --write-report`
- **Safely fix a renamed link target:** `python scripts/fix_link.py OLD_SLUG NEW_SLUG --apply`
