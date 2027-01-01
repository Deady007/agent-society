"""3D White-Box Notice Board Room backend with setup-triggered note collection and strict scope isolation."""

from __future__ import annotations

import datetime as dt
import http.server
import json
import mimetypes
import re
import signal
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from core.board import list_tasks, load_board as load_column_board
from core.memory_engine import connect_db, enabled_agents, sync_index
from core.panel import detect_runtime_cli, list_live_claude_sessions
from core.paths import SocietyPaths, load_society_config
from core.secret_guard import redact

VALID_PANELS = ("left", "right")
VALID_COLORS = ("yellow", "orange", "red", "blue", "green", "purple")
WALL_BOUNDS = {"x_min": -5.35, "x_max": 5.35, "y_min": -2.1, "y_max": 2.15}
PANEL_CENTERS = {"left": -2.90, "right": 2.90}

AGENT_NOTE_COLORS: dict[str, str] = {
    "atlas": "yellow",
    "scout": "blue",
    "penny": "green",
    "nirvana": "purple",
    "studio": "orange",
    "bridge": "yellow",
}


def room_board_file(paths: SocietyPaths) -> Path:
    return paths.state_dir / "board_room.json"


def room_ui_dir(paths: SocietyPaths) -> Path:
    return paths.package_root / "core" / "board_ui"


def _now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _clamp_float(val: Any, low: float, high: float, default: float) -> float:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return default
    return round(max(low, min(high, num)), 3)


def slot_coordinates(panel: str, slot_idx: int) -> tuple[float, float, float]:
    """Place sticky notes organically across 7x5 wall slots (with cascaded overlap past 35/panel)."""
    cols = 7
    rows = 5
    col = slot_idx % cols
    row = (slot_idx // cols) % rows
    cycle = slot_idx // (cols * rows)

    step_x = 0.72
    step_y = 0.68
    cx = PANEL_CENTERS.get(panel, 2.90)
    base_x = cx + (col - (cols - 1) / 2) * step_x
    base_y = 1.40 - row * step_y

    jitter_x = ((slot_idx * 37) % 11 - 5) * 0.008 + cycle * 0.14
    jitter_y = ((slot_idx * 53) % 11 - 5) * 0.008 - cycle * 0.12
    rot = round((((slot_idx * 19) % 9) - 4) * 0.009, 3)

    x = _clamp_float(base_x + jitter_x, WALL_BOUNDS["x_min"], WALL_BOUNDS["x_max"], cx)
    y = _clamp_float(base_y + jitter_y, WALL_BOUNDS["y_min"], WALL_BOUNDS["y_max"], 0.0)
    return x, y, rot


def default_room_panels(scope: str = "all") -> dict[str, dict[str, str]]:
    if scope == "personal":
        return {
            "left": {
                "id": "left",
                "title": "01 · Personal Priorities",
                "subtitle": "Active personal goals & reminders (work context isolated)",
            },
            "right": {
                "id": "right",
                "title": "02 · Squad & Custom Notes",
                "subtitle": "Career, finance, study, creator & adapter stickies",
            },
        }
    return {
        "left": {
            "id": "left",
            "title": "01 · Work Focus & Priorities",
            "subtitle": "Work deliverables, confidentiality rules & linked repos (atlas)",
        },
        "right": {
            "id": "right",
            "title": "02 · Personal & Squad Wall",
            "subtitle": "Scout, Penny, Nirvana, Studio, Bridge & custom sticky notes",
        },
    }


def _scope_for_note(raw: dict[str, Any], panel: str) -> str:
    explicit = str(raw.get("scope") or "").strip().lower()
    if explicit in {"work", "personal"}:
        return explicit
    return "work" if panel == "left" else "personal"


def normalize_room_note(raw: dict[str, Any], fallback_order: int = 0) -> dict[str, Any]:
    panel = raw.get("panel") if raw.get("panel") in VALID_PANELS else "left"
    if "x" in raw and raw["x"] is not None:
        try:
            panel = "left" if float(raw["x"]) < 0 else "right"
        except (TypeError, ValueError):
            pass
    color = raw.get("color") if raw.get("color") in VALID_COLORS else "yellow"
    title = redact(str(raw.get("title", "")).strip() or "Untitled Note")
    raw_bullets = raw.get("bullets", [])
    if isinstance(raw_bullets, str):
        bullets = [redact(line.strip(" -*\t")) for line in raw_bullets.splitlines() if line.strip()]
    elif isinstance(raw_bullets, list):
        bullets = [redact(str(item).strip()) for item in raw_bullets if str(item).strip()]
    else:
        bullets = []

    def_x, def_y, def_rot = slot_coordinates(panel, fallback_order)
    x = _clamp_float(raw.get("x"), WALL_BOUNDS["x_min"], WALL_BOUNDS["x_max"], def_x) if raw.get("x") is not None else def_x
    y = _clamp_float(raw.get("y"), WALL_BOUNDS["y_min"], WALL_BOUNDS["y_max"], def_y) if raw.get("y") is not None else def_y
    rot = _clamp_float(raw.get("rot"), -0.35, 0.35, def_rot) if raw.get("rot") is not None else def_rot
    z_order = int(raw.get("zOrder", fallback_order))

    return {
        "id": str(raw.get("id") or f"note-{uuid.uuid4().hex[:8]}"),
        "panel": panel,
        "scope": _scope_for_note(raw, panel),
        "owner": str(raw.get("owner") or ("atlas" if panel == "left" else "bridge")).strip().lower(),
        "order": int(raw.get("order", fallback_order)),
        "x": x,
        "y": y,
        "zOrder": z_order,
        "rot": rot,
        "color": color,
        "pinned": bool(raw.get("pinned", False)),
        "source": "auto" if raw.get("source") == "auto" else "custom",
        "tag": redact(str(raw.get("tag", "Keynote")).strip())[:32] or "Keynote",
        "title": title[:120],
        "bullets": bullets[:12],
        "updatedAt": str(raw.get("updatedAt") or _now_iso()),
    }


def _normalize_layers(notes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(notes, key=lambda item: (item["zOrder"], item["id"]))
    for idx, note in enumerate(ordered):
        note["zOrder"] = idx
        note["order"] = idx
    return ordered


def _assign_freeform_positions(notes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    counts = {"left": 0, "right": 0}
    for idx, note in enumerate(notes):
        panel = note.get("panel") if note.get("panel") in VALID_PANELS else "left"
        if note.get("x") is None or note.get("y") is None:
            sx, sy, srot = slot_coordinates(panel, counts[panel])
            note["x"], note["y"], note["rot"] = sx, sy, srot
        note.setdefault("zOrder", idx)
        counts[panel] += 1
    return notes


def suggest_free_spot(notes: list[dict[str, Any]], panel: str) -> tuple[float, float, float]:
    panel_notes = [n for n in notes if n["panel"] == panel]
    for slot in range(len(panel_notes) + 35):
        cx, cy, crot = slot_coordinates(panel, slot)
        occupied = any(abs(n["x"] - cx) < 0.56 and abs(n["y"] - cy) < 0.52 for n in panel_notes)
        if not occupied:
            return cx, cy, crot
    return slot_coordinates(panel, len(panel_notes))


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(path)


def _sync_room_memory_mirrors(paths: SocietyPaths, cfg: dict[str, Any], notes: list[dict[str, Any]], *, reindex: bool = True) -> dict[str, str]:
    paths.memory_dir.mkdir(parents=True, exist_ok=True)

    def render_md(title: str, scope_val: str) -> str:
        lines = [f"# {title}", ""]
        scoped = [n for n in notes if n.get("scope") == scope_val]
        if not scoped:
            lines.append("- No sticky notes pinned in this scope yet.")
            return "\n".join(lines) + "\n"
        for n in scoped:
            pin_s = "Pinned · " if n.get("pinned") else ""
            lines.append(f"## {pin_s}{n['title']} ({n.get('tag', 'Keynote')})")
            for b in n.get("bullets") or []:
                lines.append(f"- {b}")
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"

    work_md = paths.memory_dir / "work-room.md"
    pers_md = paths.memory_dir / "personal-room.md"
    work_md.write_text(render_md("3D Notice Room — Work Stickies", "work"), encoding="utf-8")
    pers_md.write_text(render_md("3D Notice Room — Personal Stickies", "personal"), encoding="utf-8")

    if reindex:
        con = connect_db(paths.db_path)
        try:
            sync_index(con, paths, cfg)
        finally:
            con.close()
    return {"work_room_md": str(work_md), "personal_room_md": str(pers_md)}


def _build_collected_auto_notes(
    paths: SocietyPaths,
    cfg: dict[str, Any],
    handover: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Collect initial and live workspace sticky notes cleanly across work and personal lanes."""
    ts = _now_iso()
    active = enabled_agents(cfg)
    auto_notes: list[dict[str, Any]] = []

    if "atlas" in active:
        work_in = (handover or {}).get("work") or {}
        work_tasks = [t for t in list_tasks(paths, cfg=cfg, scope="work", agent="atlas", include_done=False)]
        bullets: list[str] = []
        summary = redact(str(work_in.get("summary") or active["atlas"].get("role_summary") or "")).strip()
        if summary:
            bullets.append(f"Focus: {summary[:110]}")
        for item in work_in.get("active_tasks") or []:
            clean_item = redact(str(item)).strip()
            if clean_item and all(clean_item not in b for b in bullets):
                bullets.append(clean_item[:120])
        for t in work_tasks:
            txt = redact(str(t["text"])).strip()
            if txt and all(txt not in b for b in bullets):
                bullets.append(txt[:120])
        refs = paths.referenced_repos_for("atlas", cfg)
        if refs:
            bullets.append("Referenced repos: " + ", ".join(r.name for r in refs[:4]))
        if not bullets:
            bullets.append("Add active priorities in ops/NOW.md or press N to pin a card.")

        auto_notes.append(
            {
                "id": "setup-work-focus",
                "panel": "left",
                "scope": "work",
                "owner": "atlas",
                "color": "yellow",
                "pinned": True,
                "source": "auto",
                "tag": "Work Ops",
                "title": "Atlas — Work Focus & Queue",
                "bullets": bullets[:6],
                "updatedAt": ts,
            }
        )

        conf_rules = [redact(str(r)).strip() for r in ((cfg.get("user") or {}).get("confidentiality_rules") or []) if str(r).strip()]
        if conf_rules:
            auto_notes.append(
                {
                    "id": "setup-privacy-rules",
                    "panel": "left",
                    "scope": "work",
                    "owner": "atlas",
                    "color": "green",
                    "pinned": False,
                    "source": "auto",
                    "tag": "Guardrails",
                    "title": "Confidentiality & Isolation Rules",
                    "bullets": [r[:120] for r in conf_rules[:5]] + ["Work memory & MCPs stay locked inside atlas only."],
                    "updatedAt": ts,
                }
            )

    # Also mirror active Notice Board column cards onto the 3D wall cleanly
    for pin in load_column_board(paths, scope="all", include_done=False)[:8]:
        pin_scope = "work" if pin.get("scope") == "work" else "personal"
        pin_panel = "left" if pin_scope == "work" else "right"
        cat_colors = {"urgent": "red", "waiting": "orange", "decisions": "yellow", "reminders": "blue"}
        due_s = f"Due: {pin['due']}" if pin.get("due") else ""
        pin_bullets = [b for b in (due_s, str(pin.get("body") or "").strip(), f"Owner: {pin.get('owner', 'atlas')}") if b]
        auto_notes.append(
            {
                "id": f"pin-{pin['id']}",
                "panel": pin_panel,
                "scope": pin_scope,
                "owner": str(pin.get("owner") or "atlas"),
                "color": cat_colors.get(str(pin.get("category")), "yellow"),
                "pinned": pin.get("category") == "urgent",
                "source": "auto",
                "tag": str(pin.get("category") or "Pin").title(),
                "title": str(pin.get("title") or "Pinned Note")[:120],
                "bullets": pin_bullets[:5],
                "updatedAt": ts,
            }
        )

    for agent, meta in active.items():
        if agent == "atlas":
            continue
        ag_tasks = list_tasks(paths, cfg=cfg, scope="personal", agent=agent, include_done=False)
        bullets = [redact(str(t["text"]))[:120] for t in ag_tasks[:5]]
        if not bullets:
            bullets = [redact(str(meta.get("role_summary") or "Ready for personal goals"))[:120]]
        auto_notes.append(
            {
                "id": f"setup-{agent}",
                "panel": "right",
                "scope": "personal",
                "owner": agent,
                "color": AGENT_NOTE_COLORS.get(agent, "blue"),
                "pinned": agent in {"scout", "bridge"},
                "source": "auto",
                "tag": agent.title(),
                "title": f"{agent.title()} — Personal Lane",
                "bullets": bullets,
                "updatedAt": ts,
            }
        )

    return auto_notes


def load_room_board(paths: SocietyPaths, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    bf = room_board_file(paths)
    cfg_data = cfg if isinstance(cfg, dict) else load_society_config(paths)
    if not bf.is_file():
        return collect_setup_notes(paths, cfg=cfg_data, reindex=False)

    data = json.loads(bf.read_text(encoding="utf-8"))
    panels = default_room_panels("all")
    if isinstance(data.get("panels"), dict):
        for key in VALID_PANELS:
            if isinstance(data["panels"].get(key), dict):
                panels[key].update({k: str(v) for k, v in data["panels"][key].items() if v is not None})

    raw_notes = [n for n in (data.get("notes") or []) if isinstance(n, dict)]
    needs_xy = any(n.get("x") is None or n.get("y") is None for n in raw_notes)
    if needs_xy:
        raw_notes = _assign_freeform_positions(raw_notes)
    notes = _normalize_layers([normalize_room_note(n, i) for i, n in enumerate(raw_notes)])
    board = {
        "version": 2,
        "updatedAt": str(data.get("updatedAt") or _now_iso()),
        "lastSynced": str(data.get("lastSynced") or _now_iso()),
        "panels": panels,
        "notes": notes,
    }
    if needs_xy:
        save_room_board(paths, board, cfg=cfg_data, reindex=False)
    return board


def save_room_board(
    paths: SocietyPaths,
    board: dict[str, Any],
    cfg: dict[str, Any] | None = None,
    *,
    reindex: bool = True,
) -> dict[str, Any]:
    cfg_data = cfg if isinstance(cfg, dict) else load_society_config(paths)
    notes = _normalize_layers([normalize_room_note(n, i) for i, n in enumerate(board.get("notes") or [])])
    clean = {
        "version": 2,
        "updatedAt": _now_iso(),
        "lastSynced": str(board.get("lastSynced") or _now_iso()),
        "panels": board.get("panels") or default_room_panels("all"),
        "notes": notes,
    }
    _atomic_write(room_board_file(paths), json.dumps(clean, indent=2, ensure_ascii=False) + "\n")
    _sync_room_memory_mirrors(paths, cfg_data, notes, reindex=reindex)
    return clean


def collect_setup_notes(
    paths: SocietyPaths,
    cfg: dict[str, Any] | None = None,
    handover: dict[str, Any] | None = None,
    *,
    reindex: bool = False,
) -> dict[str, Any]:
    """Collect initial and live workspace sticky notes onto the 3D wall without losing custom notes or placements."""
    cfg_data = cfg if isinstance(cfg, dict) else load_society_config(paths)
    bf = room_board_file(paths)
    existing_raw: list[dict[str, Any]] = []
    panels = default_room_panels("all")
    if bf.is_file():
        try:
            loaded = json.loads(bf.read_text(encoding="utf-8"))
            existing_raw = [n for n in (loaded.get("notes") or []) if isinstance(n, dict)]
        except (OSError, json.JSONDecodeError):
            existing_raw = []

    existing_by_id = {str(n.get("id")): n for n in existing_raw if n.get("id")}
    collected = _build_collected_auto_notes(paths, cfg_data, handover=handover)
    collected_ids = {n["id"] for n in collected}

    merged: list[dict[str, Any]] = []
    for n in collected:
        prev = existing_by_id.get(n["id"])
        if prev:
            if prev.get("source") == "custom":
                merged.append(prev)
                continue
            for keep_field in ("x", "y", "rot", "zOrder", "panel", "color", "pinned"):
                if prev.get(keep_field) is not None:
                    n[keep_field] = prev[keep_field]
        merged.append(n)

    for prev in existing_raw:
        pid = str(prev.get("id") or "")
        if prev.get("source") == "custom" or (pid and pid not in collected_ids and not pid.startswith(("setup-", "pin-"))):
            merged.append(prev)

    if not any(n.get("id") == "custom-wall-slot" or n.get("source") == "custom" for n in merged):
        merged.append(
            {
                "id": "custom-wall-slot",
                "panel": "right",
                "scope": "personal",
                "owner": "bridge",
                "color": "yellow",
                "pinned": False,
                "source": "custom",
                "tag": "Quick Guide",
                "title": "3D Notice Room Shortcuts",
                "bullets": [
                    "Hold Ctrl for HUD toolbar · Press N to add a sticky note",
                    "Press L to toggle Focus Light (follows cursor; locks on viewed note)",
                    "Press M or Shift+Drag to move & overlap notes anywhere on the wall",
                ],
                "updatedAt": _now_iso(),
            }
        )

    merged = _assign_freeform_positions(merged)
    board = {
        "version": 2,
        "updatedAt": _now_iso(),
        "lastSynced": _now_iso(),
        "panels": panels,
        "notes": merged,
    }
    return save_room_board(paths, board, cfg=cfg_data, reindex=reindex)


def filter_room_board(board: dict[str, Any], scope: str = "all") -> dict[str, Any]:
    if scope not in {"work", "personal"}:
        out = dict(board)
        out["scope"] = "all"
        return out
    filtered = [
        n
        for n in (board.get("notes") or [])
        if (n.get("scope") == "work") == (scope == "work")
    ]
    out = dict(board)
    out["scope"] = scope
    out["panels"] = default_room_panels(scope)
    out["notes"] = filtered
    return out


def create_room_note(
    paths: SocietyPaths,
    payload: dict[str, Any],
    *,
    scope: str = "all",
    cfg: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    cfg_data = cfg if isinstance(cfg, dict) else load_society_config(paths)
    board = load_room_board(paths, cfg=cfg_data)
    title = redact(str(payload.get("title") or "")).strip()
    if not title:
        raise ValueError("Title is required")

    panel = str(payload.get("panel") or ("left" if scope == "work" else "right"))
    if panel not in VALID_PANELS:
        panel = "right"
    note_scope = "work" if (scope == "work" or (scope == "all" and panel == "left")) else "personal"
    if scope == "personal":
        note_scope = "personal"

    if payload.get("x") is not None and payload.get("y") is not None:
        nx, ny, nrot = payload["x"], payload["y"], payload.get("rot", 0.0)
    else:
        nx, ny, nrot = suggest_free_spot(board["notes"], panel)

    max_z = max((n["zOrder"] for n in board["notes"]), default=-1)
    new_note = normalize_room_note(
        {
            "id": f"note-{uuid.uuid4().hex[:8]}",
            "panel": panel,
            "scope": note_scope,
            "owner": str(payload.get("owner") or ("atlas" if note_scope == "work" else "bridge")),
            "order": max_z + 1,
            "x": nx,
            "y": ny,
            "zOrder": max_z + 1,
            "rot": nrot,
            "color": payload.get("color", "yellow"),
            "pinned": bool(payload.get("pinned", False)),
            "source": "custom",
            "tag": payload.get("tag", "Custom"),
            "title": title,
            "bullets": payload.get("bullets", []),
        },
        fallback_order=max_z + 1,
    )
    board["notes"].append(new_note)
    saved = save_room_board(paths, board, cfg=cfg_data)
    return new_note, filter_room_board(saved, scope=scope)


def update_room_note(
    paths: SocietyPaths,
    note_id: str,
    payload: dict[str, Any],
    *,
    scope: str = "all",
    cfg: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    cfg_data = cfg if isinstance(cfg, dict) else load_society_config(paths)
    board = load_room_board(paths, cfg=cfg_data)
    for idx, existing in enumerate(board["notes"]):
        if existing["id"] != note_id:
            continue
        if scope in {"work", "personal"} and (existing.get("scope") == "work") != (scope == "work"):
            raise PermissionError("Note is outside current isolation scope")
        merged = {**existing}
        for field in ("title", "bullets", "panel", "color", "tag", "pinned", "order", "x", "y", "zOrder", "rot"):
            if field in payload:
                merged[field] = payload[field]
        if "panel" in payload and "x" not in payload and payload["panel"] in VALID_PANELS and payload["panel"] != existing["panel"]:
            sx, sy, srot = suggest_free_spot(board["notes"], payload["panel"])
            merged["x"], merged["y"], merged["rot"] = sx, sy, srot
        if payload.get("bringFront"):
            merged["zOrder"] = max((n["zOrder"] for n in board["notes"]), default=-1) + 1
        if payload.get("markCustom", True) and any(k in payload for k in ("title", "bullets", "tag")):
            merged["source"] = "custom"
        merged["updatedAt"] = _now_iso()
        board["notes"][idx] = normalize_room_note(merged, existing["zOrder"])
        saved = save_room_board(paths, board, cfg=cfg_data)
        updated = next((n for n in saved["notes"] if n["id"] == note_id), board["notes"][idx])
        return updated, filter_room_board(saved, scope=scope)
    raise FileNotFoundError(f"Note '{note_id}' not found")


def delete_room_note(
    paths: SocietyPaths,
    note_id: str,
    *,
    scope: str = "all",
    cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cfg_data = cfg if isinstance(cfg, dict) else load_society_config(paths)
    board = load_room_board(paths, cfg=cfg_data)
    kept: list[dict[str, Any]] = []
    removed = False
    for n in board["notes"]:
        if n["id"] == note_id:
            if scope in {"work", "personal"} and (n.get("scope") == "work") != (scope == "work"):
                raise PermissionError("Note is outside current isolation scope")
            removed = True
            continue
        kept.append(n)
    if not removed:
        raise FileNotFoundError(f"Note '{note_id}' not found")
    board["notes"] = kept
    saved = save_room_board(paths, board, cfg=cfg_data)
    return filter_room_board(saved, scope=scope)


def collect_squad_state(paths: SocietyPaths, cfg: dict[str, Any] | None = None, scope: str = "all") -> dict[str, Any]:
    cfg_data = cfg if isinstance(cfg, dict) else load_society_config(paths)
    active = enabled_agents(cfg_data)
    live = list_live_claude_sessions(paths, include_all=True)
    runtime_cli = detect_runtime_cli(cfg_data, "auto")
    hub_cmd = "agy agentview" if runtime_cli == "agy" else ("./bin/society view --split" if runtime_cli == "claude" else "./bin/society panel")

    agents_out: list[dict[str, Any]] = []
    for agent, meta in active.items():
        ag_scope = "work" if meta.get("scope") == "work" else "personal"
        if scope in {"work", "personal"} and ag_scope != scope:
            continue
        ws = paths.workspace_for(agent, cfg_data)
        open_tasks = list_tasks(paths, cfg=cfg_data, scope=ag_scope, agent=agent, include_done=False)
        sess = live.get(agent) or {}
        st_raw = str(sess.get("state") or "idle").lower()
        is_running = st_raw in {"running", "working", "blocked"}
        first_task = open_tasks[0]["text"] if open_tasks else ""
        agents_out.append(
            {
                "id": agent,
                "name": agent.title(),
                "short": agent[:2].upper() if agent == "bridge" else agent[0].upper(),
                "scope": ag_scope,
                "role": str(meta.get("role_summary") or f"{agent.title()} workspace"),
                "workspace": str(ws),
                "launchCmd": f"python3 {paths.cli_entrypoint} --root {paths.root} run --agent {agent}",
                "state": "RUNNING" if is_running else "IDLE",
                "threadId": str(sess.get("id") or ""),
                "threadTitle": f"{len(open_tasks)} open task(s)",
                "summary": first_task[:120],
            }
        )

    return {
        "source": runtime_cli,
        "hubCommand": hub_cmd,
        "conversationCount": len(agents_out),
        "agents": agents_out,
    }


def render_room_snapshot(paths: SocietyPaths, scope: str = "all") -> str:
    cfg = load_society_config(paths)
    board = filter_room_board(load_room_board(paths, cfg=cfg), scope=scope)
    lines = [
        f"Agent Society 3D Notice Room (scope={scope}, stickies={len(board['notes'])})",
        f"Store: {room_board_file(paths)}",
        "",
    ]
    for pkey in VALID_PANELS:
        pmeta = board["panels"][pkey]
        pnotes = [n for n in board["notes"] if n["panel"] == pkey]
        lines.append(f"{pmeta['title']} ({len(pnotes)}):")
        for n in pnotes:
            pin = "[PIN] " if n.get("pinned") else ""
            lines.append(f"  - {pin}{n['title']} [{n['tag']}/{n['color']}] ({n['x']}, {n['y']})")
    return "\n".join(lines)


def serve_room(paths: SocietyPaths, host: str = "127.0.0.1", port: int = 4747, scope: str = "all") -> None:
    """Serve the 3D White-Box Notice Board Room Web UI locally."""
    cfg = load_society_config(paths)
    collect_setup_notes(paths, cfg=cfg, reindex=True)
    ui_dir = room_ui_dir(paths)
    if not (ui_dir / "index.html").is_file():
        raise FileNotFoundError(f"3D Notice Room UI directory missing: {ui_dir}")

    class Handler(http.server.BaseHTTPRequestHandler):
        def _send_json(self, code: int, obj: Any) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or "0")
            raw = self.rfile.read(length).decode("utf-8") if length else "{}"
            data = json.loads(raw or "{}")
            if not isinstance(data, dict):
                raise ValueError("Expected JSON object")
            return data

        def do_GET(self) -> None:  # noqa: N802
            p = urlparse(self.path).path
            if p == "/api/health":
                self._send_json(200, {"ok": True, "root": str(paths.root), "scope": scope})
                return
            if p == "/api/board":
                board = filter_room_board(load_room_board(paths), scope=scope)
                self._send_json(200, board)
                return
            if p == "/api/squad":
                self._send_json(200, collect_squad_state(paths, scope=scope))
                return

            rel = "index.html" if p in ("", "/") else p.lstrip("/")
            candidate = (ui_dir / unquote(rel)).resolve()
            if not str(candidate).startswith(str(ui_dir.resolve())) or not candidate.is_file():
                self.send_error(404, "Not found")
                return
            ctype, _ = mimetypes.guess_type(str(candidate))
            data = candidate.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", f"{ctype or 'application/octet-stream'}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self) -> None:  # noqa: N802
            p = urlparse(self.path).path
            try:
                if p == "/api/sync":
                    synced = collect_setup_notes(paths, reindex=True)
                    self._send_json(200, filter_room_board(synced, scope=scope))
                    return
                body = self._read_body()
                if p == "/api/notes":
                    created, updated_board = create_room_note(paths, body, scope=scope)
                    self._send_json(201, {"note": created, "board": updated_board})
                    return
                if p == "/api/reorder":
                    board = load_room_board(paths)
                    by_id = {n["id"]: n for n in board["notes"]}
                    for item in body.get("order") or []:
                        if isinstance(item, dict) and str(item.get("id")) in by_id:
                            target = by_id[str(item["id"])]
                            if item.get("panel") in VALID_PANELS:
                                target["panel"] = item["panel"]
                            if "order" in item:
                                target["order"] = int(item["order"])
                            if "pinned" in item:
                                target["pinned"] = bool(item["pinned"])
                    saved = save_room_board(paths, board)
                    self._send_json(200, filter_room_board(saved, scope=scope))
                    return
                self.send_error(404, "Endpoint not found")
            except Exception as exc:
                self._send_json(400, {"error": str(exc)})

        def do_PUT(self) -> None:  # noqa: N802
            match = re.fullmatch(r"/api/notes/([^/]+)", urlparse(self.path).path)
            if not match:
                self.send_error(404, "Endpoint not found")
                return
            try:
                note_id = unquote(match.group(1))
                updated, board = update_room_note(paths, note_id, self._read_body(), scope=scope)
                self._send_json(200, {"note": updated, "board": board})
            except FileNotFoundError as exc:
                self._send_json(404, {"error": str(exc)})
            except Exception as exc:
                self._send_json(400, {"error": str(exc)})

        def do_DELETE(self) -> None:  # noqa: N802
            match = re.fullmatch(r"/api/notes/([^/]+)", urlparse(self.path).path)
            if not match:
                self.send_error(404, "Endpoint not found")
                return
            try:
                note_id = unquote(match.group(1))
                board = delete_room_note(paths, note_id, scope=scope)
                self._send_json(200, {"deletedId": note_id, "board": board})
            except FileNotFoundError as exc:
                self._send_json(404, {"error": str(exc)})
            except Exception as exc:
                self._send_json(400, {"error": str(exc)})

        def log_message(self, format: str, *args: Any) -> None:
            return

    httpd = http.server.ThreadingHTTPServer((host, port), Handler)

    def _handle_sig(_sig: int, _frame: Any) -> None:
        httpd.shutdown()

    signal.signal(signal.SIGINT, _handle_sig)
    signal.signal(signal.SIGTERM, _handle_sig)
    print(f"Agent Society 3D Notice Room live at http://{host}:{port} (scope={scope}, Ctrl+C to stop)", flush=True)
    print(f"SSH port-forward hint: ssh -L {port}:{host}:{port} <user>@<host>", flush=True)
    try:
        httpd.serve_forever()
    finally:
        httpd.server_close()
