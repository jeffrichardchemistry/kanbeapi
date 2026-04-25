#!/usr/bin/env python3
"""Cria tasks no Kanbe com idempotencia por titulo.

Uso:
  python .kanbe/kanbe_api_upsert_tasks.py --tasks-file .kanbe/tasks_to_push.json
  python .kanbe/kanbe_api_upsert_tasks.py --tasks-file .kanbe/tasks_to_push.json --dry-run
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _find_quoted(content: str, key: str, default: str = "") -> str:
    match = re.search(rf"^\s*{re.escape(key)}:\s*\"([^\"]*)\"", content, flags=re.MULTILINE)
    return match.group(1) if match else default


def _find_number(content: str, key: str, default: int = 0) -> int:
    match = re.search(rf"^\s*{re.escape(key)}:\s*(\d+)", content, flags=re.MULTILINE)
    return int(match.group(1)) if match else default


def _extract_section_block(content: str, section: str) -> str:
    lines = content.splitlines()
    start_idx = -1
    marker = f"{section}:"

    for i, line in enumerate(lines):
        if line.strip() == marker:
            start_idx = i + 1
            break

    if start_idx < 0:
        return ""

    block_lines = []
    for line in lines[start_idx:]:
        stripped = line.strip()
        if not stripped:
            block_lines.append(line)
            continue
        if not line.startswith(" ") and not line.startswith("\t"):
            break
        block_lines.append(line)

    return "\n".join(block_lines)


def _parse_scalar(raw: str):
    token = raw.strip()
    if not token:
        return None
    if token.startswith('"') and token.endswith('"') and len(token) >= 2:
        return token[1:-1]
    lowered = token.lower()
    if lowered == "null":
        return None
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if re.fullmatch(r"-?\d+", token):
        return int(token)
    return token


def _find_scalar_in_block(block: str, key: str, default=None):
    match = re.search(rf"^\s*{re.escape(key)}:\s*(.+?)\s*$", block, flags=re.MULTILINE)
    if not match:
        return default
    return _parse_scalar(match.group(1))


def _join_url(base_url: str, path: str) -> str:
    return base_url.rstrip("/") + "/" + path.lstrip("/")


def _http_get_json(url: str, headers: dict[str, str], timeout: int) -> tuple[int, dict]:
    req = Request(url, headers=headers, method="GET")
    with urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8", errors="ignore")
        return resp.status, json.loads(body or "{}")


def _http_post_json(url: str, headers: dict[str, str], timeout: int, payload: dict) -> tuple[int, dict]:
    req = Request(
        url,
        headers=headers,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
    )
    with urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8", errors="ignore")
        return resp.status, json.loads(body or "{}")


def _resolved_value(item: dict, key: str, default_map: dict):
    if key in item:
        value = item.get(key)
    else:
        value = default_map.get(key)
    if value is None:
        return None
    if isinstance(value, str):
        trimmed = value.strip()
        return trimmed if trimmed else None
    return value


def _is_auto(value) -> bool:
    return isinstance(value, str) and value.strip().lower() in {"auto", "ai", "ia"}


def _clean_text(value) -> str:
    return str(value or "").strip()


def _infer_priority(title: str, description: str) -> str:
    text = (title + "\n" + description).lower()
    high_tokens = [
        "urgente", "critico", "crítico", "bloqueio", "incidente", "hotfix", "producao", "produção", "erro grave",
    ]
    low_tokens = [
        "ajuste fino", "refactor", "refator", "documentacao", "documentação", "cosmetico", "cosmético", "chore",
    ]
    if any(token in text for token in high_tokens):
        return "Alta"
    if any(token in text for token in low_tokens):
        return "Baixa"
    return "Media"


def _infer_task_size(title: str, description: str, subtasks_count: int, priority: str) -> str:
    text = (title + "\n" + description).lower()
    complexity_tokens = [
        "migracao", "migração", "arquitetura", "reestruturar", "paridade completa", "modulo", "módulo", "multi",
    ]
    score = 0
    if any(token in text for token in complexity_tokens):
        score += 2
    if len(description) > 360:
        score += 2
    elif len(description) > 180:
        score += 1
    if subtasks_count >= 6:
        score += 2
    elif subtasks_count >= 3:
        score += 1
    if str(priority).lower() == "alta":
        score += 1

    if score >= 5:
        return "GG"
    if score >= 3:
        return "G"
    if score >= 2:
        return "M"
    return "P"


def _infer_start_date() -> str:
    return date.today().isoformat()


def _infer_due_date(start_date_iso: str, priority: str, task_size: str) -> str:
    try:
        start_dt = date.fromisoformat(start_date_iso)
    except Exception:  # noqa: BLE001
        start_dt = date.today()

    pr = str(priority or "Media").strip().lower()
    sz = str(task_size or "P").strip().upper()

    day_map = {
        "alta": {"P": 1, "M": 2, "G": 3, "GG": 4},
        "media": {"P": 2, "M": 4, "G": 6, "GG": 8},
        "baixa": {"P": 5, "M": 8, "G": 12, "GG": 15},
    }
    pr_key = pr if pr in day_map else "media"
    days = day_map[pr_key].get(sz, day_map[pr_key]["P"])
    return (start_dt + timedelta(days=days)).isoformat()


def _infer_subtask_kind(task_title: str, task_description: str, subtask_title: str) -> str:
    text = (task_title + "\n" + task_description + "\n" + subtask_title).lower()
    if any(token in text for token in ["review", "revisao", "revisão", "qa", "teste", "validar"]):
        return "codereview"
    return "task"


def _infer_subtask_size(parent_task_size: str, subtask_title: str) -> str:
    size = str(parent_task_size or "P").upper()
    if size in {"GG", "G"}:
        return "M"
    if len(subtask_title or "") > 60:
        return "M"
    return "P"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tasks-file", required=True, help="Arquivo JSON com lista de tasks")
    parser.add_argument("--dry-run", action="store_true", help="Nao cria nada, apenas mostra plano")
    args = parser.parse_args()

    cfg_path = Path(__file__).with_name("kanbe_api_config.yml")
    cfg = _read_text(cfg_path)

    base_url = _find_quoted(cfg, "base_url", "")
    api_base_path = _find_quoted(cfg, "api_base_path", "/api/v1")
    api_key = _find_quoted(cfg, "api_key", "")
    user_agent = _find_quoted(cfg, "user_agent", "Kanbe-API-Agent/1.0")
    timeout = _find_number(cfg, "request_timeout_seconds", 20)
    board_id = _find_number(cfg, "default_board_id", 0)
    default_column_id = _find_number(cfg, "default_column_id", 0)
    task_defaults_block = _extract_section_block(cfg, "task_defaults")

    instruction_text = _find_scalar_in_block(task_defaults_block, "instruction_text", "")
    create_subtasks_when_needed = _find_scalar_in_block(task_defaults_block, "create_subtasks_when_needed", True)
    if not isinstance(create_subtasks_when_needed, bool):
        create_subtasks_when_needed = True

    task_default_fields = {
        "assignee_name": _find_scalar_in_block(task_defaults_block, "assignee_name", None),
        "client_label": _find_scalar_in_block(task_defaults_block, "client_label", None),
        "client_color": _find_scalar_in_block(task_defaults_block, "client_color", None),
        "priority": _find_scalar_in_block(task_defaults_block, "priority", None),
        "priority_color": _find_scalar_in_block(task_defaults_block, "priority_color", None),
        "product_label": _find_scalar_in_block(task_defaults_block, "product_label", None),
        "product_color": _find_scalar_in_block(task_defaults_block, "product_color", None),
        "task_size": _find_scalar_in_block(task_defaults_block, "task_size", None),
        "start_date": _find_scalar_in_block(task_defaults_block, "start_date", None),
        "due_date": _find_scalar_in_block(task_defaults_block, "due_date", None),
        "description": _find_scalar_in_block(task_defaults_block, "description_default", None),
    }
    default_subtask_kind = _find_scalar_in_block(task_defaults_block, "default_subtask_kind", "task")
    default_subtask_size = _find_scalar_in_block(task_defaults_block, "default_subtask_size", "P")

    if not base_url or not api_key or not board_id:
        print(json.dumps({
            "ok": False,
            "error": "Config incompleta: exige base_url, api_key e default_board_id",
        }, ensure_ascii=True, indent=2))
        return 2

    tasks_file = Path(args.tasks_file)
    tasks_payload = json.loads(_read_text(tasks_file))
    if not isinstance(tasks_payload, list):
        print(json.dumps({"ok": False, "error": "tasks-file deve conter uma lista JSON"}, ensure_ascii=True))
        return 2

    base_api = _join_url(base_url, api_base_path)
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": user_agent,
    }

    _, snapshot = _http_get_json(
        _join_url(base_api, f"/boards/{board_id}/tasks?{urlencode({'per_page': 200})}"),
        headers,
        timeout,
    )

    root = snapshot.get("data", snapshot) if isinstance(snapshot, dict) else {}
    columns = root.get("columns", []) if isinstance(root, dict) else []
    tasks = root.get("tasks", []) if isinstance(root, dict) else []
    if not isinstance(columns, list):
        columns = []
    if not isinstance(tasks, list):
        tasks = []

    column_id = default_column_id if default_column_id else (columns[0].get("id") if columns else None)
    if not column_id:
        print(json.dumps({"ok": False, "error": "Nao foi possivel determinar column_id"}, ensure_ascii=True))
        return 2

    existing_titles = {str(item.get("title", "")).strip() for item in tasks if isinstance(item, dict)}

    created = []
    skipped = []
    errors = []
    created_subtasks = []
    auto_decisions = []

    for item in tasks_payload:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title", "")).strip()
        if not title:
            continue

        if title in existing_titles:
            skipped.append(title)
            continue

        payload = {
            "title": title,
            "column_id": int(item.get("column_id", column_id)),
        }
        for key in (
            "description",
            "assignee_name",
            "client_label",
            "client_color",
            "priority",
            "priority_color",
            "product_label",
            "product_color",
            "task_size",
            "start_date",
            "due_date",
        ):
            value = _resolved_value(item, key, task_default_fields)
            if value is not None and not _is_auto(value):
                payload[key] = value

        title_text = _clean_text(payload.get("title"))
        description_text = _clean_text(payload.get("description"))
        subtasks = item.get("subtasks")
        subtasks_count = len(subtasks) if isinstance(subtasks, list) else 0

        if _is_auto(task_default_fields.get("priority")) and "priority" not in item:
            payload["priority"] = _infer_priority(title_text, description_text)
            auto_decisions.append({"title": title_text, "field": "priority", "value": payload["priority"]})

        if _is_auto(task_default_fields.get("task_size")) and "task_size" not in item:
            payload["task_size"] = _infer_task_size(title_text, description_text, subtasks_count, payload.get("priority", "Media"))
            auto_decisions.append({"title": title_text, "field": "task_size", "value": payload["task_size"]})

        if _is_auto(task_default_fields.get("start_date")) and "start_date" not in item:
            payload["start_date"] = _infer_start_date()
            auto_decisions.append({"title": title_text, "field": "start_date", "value": payload["start_date"]})

        if _is_auto(task_default_fields.get("due_date")) and "due_date" not in item:
            payload["due_date"] = _infer_due_date(
                str(payload.get("start_date") or _infer_start_date()),
                str(payload.get("priority") or "Media"),
                str(payload.get("task_size") or "P"),
            )
            auto_decisions.append({"title": title_text, "field": "due_date", "value": payload["due_date"]})

        if args.dry_run:
            created.append({"id": None, "title": title, "status_http": "DRY_RUN"})
            if create_subtasks_when_needed and isinstance(subtasks, list):
                created_subtasks.append({"task_title": title, "count": len(subtasks or [])})
            continue

        try:
            status, out = _http_post_json(_join_url(base_api, f"/boards/{board_id}/tasks"), headers, timeout, payload)
            data_obj = out.get("data", out) if isinstance(out, dict) else {}
            task_id = data_obj.get("id")
            created.append({
                "id": task_id,
                "title": data_obj.get("title") or title,
                "status_http": status,
            })

            if create_subtasks_when_needed and isinstance(subtasks, list) and task_id:
                subtask_count = 0
                for sub in subtasks:
                    if isinstance(sub, str):
                        sub_payload = {
                            "title": sub.strip(),
                        }
                    elif isinstance(sub, dict):
                        sub_title = str(sub.get("title", "")).strip()
                        if not sub_title:
                            continue
                        sub_payload = {"title": sub_title}
                        for sub_key in ("description", "due_date", "kind", "size"):
                            sub_value = sub.get(sub_key)
                            if sub_value is not None and str(sub_value).strip() != "":
                                sub_payload[sub_key] = sub_value
                    else:
                        continue

                    if "kind" not in sub_payload:
                        if _is_auto(default_subtask_kind):
                            inferred_kind = _infer_subtask_kind(title_text, description_text, str(sub_payload.get("title", "")))
                            sub_payload["kind"] = inferred_kind
                        elif default_subtask_kind is not None:
                            sub_payload["kind"] = default_subtask_kind

                    if "size" not in sub_payload:
                        if _is_auto(default_subtask_size):
                            inferred_size = _infer_subtask_size(str(payload.get("task_size", "P")), str(sub_payload.get("title", "")))
                            sub_payload["size"] = inferred_size
                        elif default_subtask_size is not None:
                            sub_payload["size"] = default_subtask_size
                    if not str(sub_payload.get("title", "")).strip():
                        continue

                    _http_post_json(
                        _join_url(base_api, f"/tasks/{task_id}/subtasks"),
                        headers,
                        timeout,
                        sub_payload,
                    )
                    subtask_count += 1

                if subtask_count:
                    created_subtasks.append({"task_id": task_id, "task_title": title, "count": subtask_count})
        except HTTPError as exc:
            errors.append({"title": title, "error": f"HTTP {exc.code}"})
        except Exception as exc:  # noqa: BLE001
            errors.append({"title": title, "error": f"{type(exc).__name__}: {exc}"})

    print(json.dumps({
        "ok": len(errors) == 0,
        "dry_run": args.dry_run,
        "board_id": board_id,
        "column_id": column_id,
        "instruction_text": instruction_text,
        "create_subtasks_when_needed": create_subtasks_when_needed,
        "created_count": len(created),
        "created_subtasks_count": sum(item.get("count", 0) for item in created_subtasks),
        "skipped_count": len(skipped),
        "error_count": len(errors),
        "created": created,
        "created_subtasks": created_subtasks,
        "auto_decisions": auto_decisions,
        "skipped": skipped,
        "errors": errors,
    }, ensure_ascii=True, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
