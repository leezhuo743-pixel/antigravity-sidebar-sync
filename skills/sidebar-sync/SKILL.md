---
name: sidebar-sync
description: Manage and inspect the Sidebar Sync plugin — check sync status, view recent sidebar Q&As, clear pending queue, or switch sync modes (full / summary / question_only). Use when the user asks about sidebar-sync status, settings, or troubleshooting.
---

# Sidebar Sync Management

`sidebar-sync` automatically syncs Antigravity sidebar quote (`@[Quote]`) Q&A turns back into the main conversation context using `Stop` and `PreInvocation` lifecycle hooks.

## Common Operations

### 1. Check Status & Recent Synced Items
Run the built-in diagnostic command:
```bash
python "<PLUGIN_ROOT>/scripts/sidebar_sync.py" --doctor
```
(Replace `<PLUGIN_ROOT>` with `~/.gemini/config/plugins/sidebar-sync`.)

### 2. Clear Pending Queue
```bash
python "<PLUGIN_ROOT>/scripts/sidebar_sync.py" --clear
```

### 3. Configure Sync Mode
Edit or create `config.json` in `~/.gemini/config/plugins/sidebar-sync/config.json` (or `$PLUGIN_DATA/config.json`):

```json
{
  "sync_mode": "full",
  "max_answer_chars": 0,
  "max_total_inject_chars": 40000,
  "max_items_per_sync": 10,
  "max_age_hours": 24,
  "show_badge": true,
  "language": "auto"
}
```

- `sync_mode`: `"full"` (full verbatim sidebar answers, default), `"summary"` (truncate each answer to `max_answer_chars`), or `"question_only"` (only inject the quoted text and user's question).
- `show_badge`: `true` to show the one-line `🔗` sync indicator at the top of the reply, or `false` for silent sync.
- `language`: `"auto"` (detects Chinese/English automatically), `"zh"`, or `"en"`.
