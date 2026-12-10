"""Antigravity Sidebar Sync Hook (Stop + PreInvocation).

Automatically captures completed Q&A turns from forked sidebar quote
conversations (@[Quote]) on Stop, and injects unsynced turns once into the
matching main conversation on PreInvocation (invocationNum == 0).

100% local, Python standard library only, zero external dependencies.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(
    os.environ.get("SIDEBAR_SYNC_DATA_DIR")
    or os.environ.get("PLUGIN_DATA")
    or (PLUGIN_ROOT / "data")
)
STATE_FILE = DATA_DIR / "state.json"
QUEUE_FILE = DATA_DIR / "queue.jsonl"

DEFAULT_CONFIG: dict[str, Any] = {
    "sync_mode": "full",            # "full" | "summary" | "question_only"
    "max_answer_chars": 0,          # 0 = unlimited; used when sync_mode == "summary"
    "max_total_inject_chars": 40000,
    "max_items_per_sync": 10,
    "max_age_hours": 24,
    "keep_days": 7,
    "max_quote_chars": 500,
    "max_question_chars": 2000,
    "show_badge": True,
    "language": "auto",             # "auto" | "zh" | "en"
}


def _configure_stdio() -> None:
    try:
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def load_config() -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    for candidate in (PLUGIN_ROOT / "config.json", DATA_DIR / "config.json"):
        if candidate.exists():
            try:
                user_cfg = json.loads(candidate.read_text(encoding="utf-8"))
                if isinstance(user_cfg, dict):
                    cfg.update(user_cfg)
            except Exception:
                pass
    return cfg


def normalize_workspace(payload: dict[str, Any]) -> str:
    ws_list = payload.get("workspacePaths") or []
    raw = ws_list[0] if ws_list else (payload.get("cwd") or "")
    if not raw:
        return "__global__"
    norm = os.path.normcase(os.path.normpath(str(raw).strip()))
    return norm or "__global__"


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    for _ in range(5):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.03)
    try:
        tmp.unlink(missing_ok=True)
    except Exception:
        pass


def load_state() -> dict[str, Any]:
    if not STATE_FILE.exists():
        return {"workspaces": {}}
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("workspaces"), dict):
            return data
    except Exception:
        pass
    return {"workspaces": {}}


def save_state(state: dict[str, Any]) -> None:
    atomic_write_text(STATE_FILE, json.dumps(state, ensure_ascii=False, indent=2))


def load_queue() -> list[dict[str, Any]]:
    if not QUEUE_FILE.exists():
        return []
    items: list[dict[str, Any]] = []
    try:
        for line in QUEUE_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    items.append(obj)
            except json.JSONDecodeError:
                continue
    except Exception:
        return []
    return items


def save_queue(items: list[dict[str, Any]], keep_days: int = 7) -> None:
    now = time.time()
    keep_sec = max(1, int(keep_days)) * 24 * 3600
    kept = [it for it in items if now - float(it.get("created_at", 0)) <= keep_sec]
    lines = [json.dumps(it, ensure_ascii=False) for it in kept]
    atomic_write_text(QUEUE_FILE, "\n".join(lines) + ("\n" if lines else ""))


def parse_user_content(raw_content: str) -> tuple[str, str]:
    """Extract (question, quote_block) from a USER_INPUT step."""
    m_req = re.search(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", raw_content, flags=re.S)
    question = m_req.group(1).strip() if m_req else raw_content.strip()
    question = re.sub(r"^@\[Quote\]\s*", "", question).strip()

    quote = ""
    m_quote = re.search(
        r"@\[Quote\]\s+is\s+a\s+\[[^\]]+\]:\s*(.*?)(?:\n</ADDITIONAL_METADATA>|\Z)",
        raw_content,
        flags=re.S,
    )
    if m_quote:
        quote = m_quote.group(1).strip()
    return question, quote


def truncate(text: str, limit: int, suffix: str = "...") -> str:
    text = (text or "").strip()
    if limit <= 0 or len(text) <= limit:
        return text
    return text[:limit].rstrip() + suffix


def contains_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def inspect_transcript(transcript_path: str) -> dict[str, Any]:
    """Classify a conversation (main / sidebar / subagent) and extract Q&A turns."""
    result: dict[str, Any] = {
        "kind": "unknown",
        "first_user_step": 0,
        "max_step": 0,
        "turns": [],
    }
    if not transcript_path or not os.path.exists(transcript_path):
        return result

    steps: list[dict[str, Any]] = []
    try:
        with open(transcript_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    steps.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    except Exception:
        return result

    if not steps:
        return result

    result["max_step"] = max(int(s.get("step_index", 0)) for s in steps)

    explicit_users = [
        s for s in steps
        if s.get("type") == "USER_INPUT" and s.get("source") == "USER_EXPLICIT"
    ]
    if not explicit_users:
        result["kind"] = "subagent"
        return result

    first_user = explicit_users[0]
    first_idx = int(first_user.get("step_index", 0))
    first_content = first_user.get("content", "") or ""
    result["first_user_step"] = first_idx

    # Sidebar quote conversations fork from a parent conversation (step_index > 2)
    # and/or begin with an @[Quote] mention.
    if first_idx > 2 or "@[Quote]" in first_content:
        result["kind"] = "sidebar"
    else:
        result["kind"] = "main"

    turns: list[dict[str, Any]] = []
    current_turn: dict[str, Any] | None = None
    for s in steps:
        stype = s.get("type")
        if stype == "USER_INPUT" and s.get("source") == "USER_EXPLICIT":
            if current_turn is not None:
                turns.append(current_turn)
            q, quote = parse_user_content(s.get("content", "") or "")
            current_turn = {
                "user_step_index": int(s.get("step_index", 0)),
                "created_at_iso": s.get("created_at", ""),
                "question": q,
                "quote": quote,
                "answer": "",
            }
        elif stype == "PLANNER_RESPONSE" and current_turn is not None:
            ans = (s.get("content") or "").strip()
            if ans:
                current_turn["answer"] = ans
    if current_turn is not None:
        turns.append(current_turn)

    result["turns"] = turns
    return result


def record_main_activity(state: dict[str, Any], ws_key: str, cid: str, max_step: int) -> None:
    ws_entry = state["workspaces"].setdefault(ws_key, {"mains": {}, "last_main_cid": None})
    mains = ws_entry.setdefault("mains", {})
    now = time.time()
    mains[cid] = {"last_step": int(max_step), "updated_at": now}
    ws_entry["last_main_cid"] = cid
    if len(mains) > 20:
        sorted_ids = sorted(mains.keys(), key=lambda k: mains[k].get("updated_at", 0), reverse=True)
        for old_id in sorted_ids[20:]:
            mains.pop(old_id, None)


def resolve_target_main(state: dict[str, Any], ws_key: str, sidebar_first_step: int) -> str | None:
    ws_entry = state.get("workspaces", {}).get(ws_key)
    if not ws_entry:
        return None
    mains = ws_entry.get("mains") or {}
    now = time.time()
    recent = {
        k: v for k, v in mains.items()
        if now - float(v.get("updated_at", 0)) <= 48 * 3600
    }
    if not recent:
        return ws_entry.get("last_main_cid")

    candidates = []
    for mid, info in recent.items():
        mstep = int(info.get("last_step", 0))
        if mstep <= sidebar_first_step + 15:
            diff = abs(sidebar_first_step - mstep)
            candidates.append((diff, -float(info.get("updated_at", 0)), mid))
    if candidates:
        candidates.sort()
        return candidates[0][2]

    return ws_entry.get("last_main_cid")


def handle_stop(payload: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    cid = payload.get("conversationId") or ""
    transcript_path = payload.get("transcriptPath") or ""
    if not cid or not transcript_path:
        return {}

    ws_key = normalize_workspace(payload)
    info = inspect_transcript(transcript_path)
    kind = info["kind"]

    if kind == "main":
        state = load_state()
        record_main_activity(state, ws_key, cid, info["max_step"])
        save_state(state)
        return {}

    if kind != "sidebar":
        return {}

    turns = [t for t in info["turns"] if t.get("question")]
    if not turns:
        return {}

    state = load_state()
    target_main = resolve_target_main(state, ws_key, info["first_user_step"])

    queue = load_queue()
    existing_ids = {item.get("id") for item in queue}
    now = time.time()
    added = False

    root_quote = next((t["quote"] for t in turns if t.get("quote")), "")
    max_q = int(cfg.get("max_question_chars", 2000))
    max_quote = int(cfg.get("max_quote_chars", 500))

    for t in turns:
        entry_id = f"{cid}:{t['user_step_index']}"
        if entry_id in existing_ids:
            continue
        ans = t.get("answer", "")
        if not ans:
            continue
        queue.append({
            "id": entry_id,
            "sidebar_cid": cid,
            "user_step_index": t["user_step_index"],
            "sidebar_first_step": info["first_user_step"],
            "workspace_key": ws_key,
            "target_main_cid": target_main,
            "quote": truncate(t.get("quote") or root_quote, max_quote),
            "question": truncate(t["question"], max_q),
            "answer": ans,
            "transcript_path": transcript_path,
            "created_at": now,
            "created_at_local": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "synced_to": None,
        })
        existing_ids.add(entry_id)
        added = True

    if added:
        save_queue(queue, keep_days=int(cfg.get("keep_days", 7)))
    return {}


def format_sync_message(synced_items: list[dict[str, Any]], cfg: dict[str, Any]) -> str:
    sync_mode = str(cfg.get("sync_mode", "full")).lower()
    max_ans = int(cfg.get("max_answer_chars", 0))
    if sync_mode == "summary" and max_ans <= 0:
        max_ans = 800
    max_total = int(cfg.get("max_total_inject_chars", 40000))
    show_badge = bool(cfg.get("show_badge", True))
    lang_cfg = str(cfg.get("language", "auto")).lower()

    if lang_cfg == "auto":
        sample = " ".join(it.get("question", "") + " " + it.get("quote", "") for it in synced_items)
        use_zh = contains_cjk(sample)
    else:
        use_zh = lang_cfg.startswith("zh")

    if use_zh:
        header_lines = [
            "<SIDEBAR_SYNC>",
            "用户在侧边栏追问（@[Quote]）中刚刚进行了以下讨论，现已切回当前主对话。",
            "请自然衔接这些讨论结论（不要说没看到，也不要重复侧边栏已讲清的基础内容，除非用户要求展开）。",
            "",
        ]
    else:
        header_lines = [
            "<SIDEBAR_SYNC>",
            "The user just had the following sidebar quote (@[Quote]) discussion and switched back to this main conversation.",
            "Continue naturally incorporating these points without claiming you cannot see them or repeating already-explained basics unless asked.",
            "",
        ]

    total_len = sum(len(x) for x in header_lines)
    body_lines: list[str] = []
    previews: list[str] = []

    for i, it in enumerate(synced_items, start=1):
        q = it.get("question", "")
        previews.append(truncate(q.replace("\n", " "), 28))
        quote = it.get("quote", "")
        ts = it.get("created_at_local", "")
        ans_raw = it.get("answer", "")
        tpath = it.get("transcript_path", "")

        if use_zh:
            header = f"[侧边栏追问 #{i}" + (f" | {ts}" if ts else "") + "]"
            block_lines = [header]
            if quote:
                block_lines.append(f"- 引用片段：{quote}")
            block_lines.append(f"- 用户提问：{q}")
            if sync_mode != "question_only":
                ans_text = (
                    truncate(ans_raw, max_ans, suffix=f"\n...（完整回答见日志：{tpath}）")
                    if (sync_mode == "summary" or max_ans > 0)
                    else ans_raw
                )
                block_lines.append(f"- 侧边栏回答：{ans_text}")
            block_lines.append("")
        else:
            header = f"[Sidebar Q&A #{i}" + (f" | {ts}" if ts else "") + "]"
            block_lines = [header]
            if quote:
                block_lines.append(f"- Quoted text: {quote}")
            block_lines.append(f"- User question: {q}")
            if sync_mode != "question_only":
                ans_text = (
                    truncate(ans_raw, max_ans, suffix=f"\n...(full answer in log: {tpath})")
                    if (sync_mode == "summary" or max_ans > 0)
                    else ans_raw
                )
                block_lines.append(f"- Sidebar answer: {ans_text}")
            block_lines.append("")

        block = "\n".join(block_lines)
        if i > 1 and max_total > 0 and total_len + len(block) > max_total:
            if use_zh:
                body_lines.append(
                    f"（其余 {len(synced_items) - i + 1} 条已省略，完整记录可按需读取：{tpath}）"
                )
            else:
                body_lines.append(
                    f"({len(synced_items) - i + 1} more item(s) omitted; full log: {tpath})"
                )
            break
        body_lines.append(block)
        total_len += len(block)

    footer_lines: list[str] = []
    if show_badge:
        if use_zh:
            preview_str = "、".join(f"`{p}`" for p in previews[:3])
            if len(previews) > 3:
                preview_str += f" 等 {len(previews)} 条"
            footer_lines.append(
                f"提示：请在回复最开头用一行极简提示告知用户已同步："
                f"`> 🔗 已自动同步 {len(synced_items)} 条侧边栏追问（{preview_str}）`，然后直接回答用户问题。"
            )
        else:
            preview_str = ", ".join(f"`{p}`" for p in previews[:3])
            if len(previews) > 3:
                preview_str += f" (+{len(previews) - 3} more)"
            footer_lines.append(
                f"Note: Start your reply with a one-line sync indicator: "
                f"`> 🔗 Synced {len(synced_items)} sidebar Q&A(s) ({preview_str})`, then answer the user directly."
            )

    footer_lines.append("</SIDEBAR_SYNC>")
    return "\n".join(header_lines + body_lines + footer_lines)


def handle_pre(payload: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    if int(payload.get("invocationNum", 0)) != 0:
        return {}

    cid = payload.get("conversationId") or ""
    transcript_path = payload.get("transcriptPath") or ""
    if not cid or not transcript_path:
        return {}

    ws_key = normalize_workspace(payload)
    info = inspect_transcript(transcript_path)
    if info["kind"] != "main":
        return {}

    initial_steps = int(payload.get("initialNumSteps", info["max_step"]))
    state = load_state()
    record_main_activity(state, ws_key, cid, max(info["max_step"], initial_steps))
    save_state(state)

    queue = load_queue()
    if not queue:
        return {}

    now = time.time()
    max_age_sec = max(1, int(cfg.get("max_age_hours", 24))) * 3600
    matched_indices = []
    for idx, item in enumerate(queue):
        if item.get("synced_to") is not None:
            continue
        if now - float(item.get("created_at", 0)) > max_age_sec:
            continue
        if item.get("workspace_key") != ws_key:
            continue
        target = item.get("target_main_cid")
        step_hint = int(item.get("sidebar_first_step", 0))
        step_close = step_hint > 0 and abs(step_hint - initial_steps) <= 25
        if target == cid or target is None or step_close:
            matched_indices.append(idx)

    if not matched_indices:
        return {}

    max_items = max(1, int(cfg.get("max_items_per_sync", 10)))
    selected = set(matched_indices[-max_items:])
    synced_items = []
    for idx in matched_indices:
        queue[idx]["synced_to"] = cid
        if idx in selected:
            synced_items.append(queue[idx])

    save_queue(queue, keep_days=int(cfg.get("keep_days", 7)))
    sys_msg = format_sync_message(synced_items, cfg)

    return {
        "injectSteps": [
            {
                "ephemeralMessage": sys_msg,
            }
        ]
    }


def run_doctor() -> int:
    cfg = load_config()
    queue = load_queue()
    state = load_state()
    pending = [it for it in queue if it.get("synced_to") is None]
    synced = [it for it in queue if it.get("synced_to") is not None]
    report = {
        "python": sys.executable,
        "python_version": sys.version.split()[0],
        "plugin_root": str(PLUGIN_ROOT),
        "data_dir": str(DATA_DIR),
        "config": cfg,
        "tracked_workspaces": len(state.get("workspaces", {})),
        "queue_total": len(queue),
        "queue_pending": len(pending),
        "queue_synced": len(synced),
        "recent_items": [
            {
                "time": it.get("created_at_local"),
                "quote": truncate(it.get("quote", ""), 40),
                "question": truncate(it.get("question", ""), 60),
                "synced": it.get("synced_to") is not None,
            }
            for it in queue[-5:]
        ],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def run_clear() -> int:
    if QUEUE_FILE.exists():
        save_queue([])
    print("Sidebar Sync queue cleared.")
    return 0


def main() -> None:
    _configure_stdio()
    mode = sys.argv[1] if len(sys.argv) > 1 else ""

    if mode == "--doctor":
        sys.exit(run_doctor())
    if mode == "--clear":
        sys.exit(run_clear())

    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        print("{}")
        return

    try:
        cfg = load_config()
        if mode == "stop":
            out = handle_stop(payload, cfg)
        elif mode == "pre":
            out = handle_pre(payload, cfg)
        else:
            out = {}
        # Always emit pure 7-bit ASCII JSON so Windows codepages never break protojson parsing
        print(json.dumps(out, ensure_ascii=True))
    except Exception:
        print("{}")


if __name__ == "__main__":
    main()
