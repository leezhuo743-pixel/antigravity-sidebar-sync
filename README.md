<p align="center">
  <img src="assets/logo.svg" width="96" height="96" alt="Sidebar Sync Logo" />
</p>

<h1 align="center">Antigravity Sidebar Sync</h1>

<p align="center">
  <strong>Never lose context when you switch back from Antigravity's sidebar quote chat (<code>@[Quote]</code>) to your main conversation.</strong>
</p>

<p align="center">
  <a href="README_zh.md">简体中文</a> ·
  <a href="#installation">Installation</a> ·
  <a href="#how-it-works">How It Works</a> ·
  <a href="#configuration">Configuration</a> ·
  <a href="#privacy--performance">Privacy</a>
</p>

---

## Why This Exists

In **Google Antigravity**, highlighting text to open a sidebar quote chat (`@[Quote]`) forks a one-way ephemeral child session:

- **Main → Sidebar**: Works (the sidebar sees your main conversation history).
- **Sidebar → Main**: Isolated (when you switch back to the main chat, the main agent has **zero awareness** of what you just discussed in the sidebar).

**Antigravity Sidebar Sync** bridges that gap automatically using Antigravity's native `Stop` and `PreInvocation` lifecycle hooks — no manual copy-paste, no external servers, no third-party dependencies.

## Features

- **Automatic two-way continuity**: Ask as many follow-ups as you want in the sidebar; switch back to your main conversation and keep talking naturally.
- **100% local & private**: Pure Python standard library (`Python 3.10+`). Zero network requests, zero API keys, zero telemetry.
- **Zero overhead when idle**: When there are no new sidebar questions, the hook exits in milliseconds with zero extra tokens.
- **Workspace & conversation isolation**: Matches sidebar turns by workspace and parent step proximity so different projects never bleed into each other, and subagents never consume your queue.
- **Deduplicated & configurable**: Every sidebar Q&A is injected once (never repeated). Supports `full` (default, verbatim), `summary` (custom length limit), or `question_only` modes, plus auto Chinese/English formatting.

## How It Works

```text
  [Sidebar Quote Chat (@[Quote])]
                │
                │  Answer completes → Stop Hook fires
                ▼
     Capture quote + question + answer
     into workspace-scoped local queue
                │
                │  Switch back to Main Chat & send next message
                │  → PreInvocation Hook fires (invocationNum == 0)
                ▼
     Inject unsynced Q&A once into Main Chat context
     and mark as synced (zero repeat tokens)
```

## Installation

### Windows (PowerShell)

```powershell
git clone https://github.com/leezhuo743-pixel/antigravity-sidebar-sync.git
cd antigravity-sidebar-sync
.\install.ps1
```

*(No Git installed? Click **Code → Download ZIP**, unzip it, and run `.\install.ps1` in PowerShell.)*

### macOS / Linux

```bash
git clone https://github.com/leezhuo743-pixel/antigravity-sidebar-sync.git
cd antigravity-sidebar-sync
chmod +x install.sh
./install.sh
```

Antigravity automatically discovers plugins in `~/.gemini/config/plugins/sidebar-sync` — **no restart required**.

### Verify Installation

```bash
python ~/.gemini/config/plugins/sidebar-sync/scripts/sidebar_sync.py --doctor
```

Then try it live: highlight any text in an Antigravity main conversation → ask a question in the sidebar → wait for the reply → switch back to the main chat and ask *"What did I just ask in the sidebar?"*.

## Configuration

Works out of the box with zero configuration. To customize, copy `config.example.json` to `~/.gemini/config/plugins/sidebar-sync/config.json`:

| Option | Default | Description |
| :--- | :--- | :--- |
| `sync_mode` | `"full"` | `"full"` (full verbatim answer), `"summary"` (truncate to `max_answer_chars`), or `"question_only"` |
| `max_answer_chars` | `0` | Per-answer character cap (`0` = unlimited in `full` mode; defaults to `800` in `summary` mode) |
| `max_total_inject_chars` | `40000` | Batch total cap across multiple turns (the newest turn is always kept whole) |
| `max_items_per_sync` | `10` | Maximum sidebar turns injected in one batch |
| `max_age_hours` | `24` | Ignore unsynced sidebar turns older than N hours |
| `show_badge` | `true` | Show a one-line `🔗 Synced N sidebar Q&A(s)` indicator at the top of the main reply |
| `language` | `"auto"` | `"auto"` (detects Chinese/English automatically), `"zh"`, or `"en"` |

## CLI Utilities

```bash
# Inspect environment, config, and recent queue status
python ~/.gemini/config/plugins/sidebar-sync/scripts/sidebar_sync.py --doctor

# Clear the local sync queue
python ~/.gemini/config/plugins/sidebar-sync/scripts/sidebar_sync.py --clear
```

## Uninstall

- **Windows**: `.\uninstall.ps1`
- **macOS / Linux**: `./uninstall.sh`
- Or toggle it off anytime from Antigravity's **Plugins / Customizations** page.

## Privacy & Performance

- Runs **100% locally** on your machine using only the Python standard library.
- Reads only local Antigravity `transcript.jsonl` files passed by the official Hook payload.
- Stores lightweight queue metadata under Antigravity's plugin data directory (`PLUGIN_DATA`) and automatically prunes items older than 7 days.
- Fails open (`{}`) on any unexpected error so it never blocks or interrupts your chat.

## Running Tests

```bash
python -m unittest discover -s tests -v
```

## License

[MIT](LICENSE) © 2026 [Oymmm](https://github.com/leezhuo743-pixel)
