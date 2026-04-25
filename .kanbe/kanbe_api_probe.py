#!/usr/bin/env python3
"""Probe rapido da API Kanbe a partir de .kanbe/kanbe_api_config.yml.

Uso:
  python .kanbe/kanbe_api_probe.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        print(json.dumps({"ok": False, "error": f"Arquivo nao encontrado: {path}"}, ensure_ascii=True))
        sys.exit(1)


def _find_quoted(content: str, key: str, default: str = "") -> str:
    match = re.search(rf"^\s*{re.escape(key)}:\s*\"([^\"]*)\"", content, flags=re.MULTILINE)
    return match.group(1) if match else default


def _find_number(content: str, key: str, default: int = 0) -> int:
    match = re.search(rf"^\s*{re.escape(key)}:\s*(\d+)", content, flags=re.MULTILINE)
    return int(match.group(1)) if match else default


def _join_url(base_url: str, path: str) -> str:
    return base_url.rstrip("/") + "/" + path.lstrip("/")


def _http_get_json(url: str, headers: dict[str, str], timeout: int) -> tuple[int, dict]:
    req = Request(url, headers=headers, method="GET")
    with urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8", errors="ignore")
        if not body.strip():
            return resp.status, {}
        return resp.status, json.loads(body)


def main() -> int:
    cfg_path = Path(__file__).with_name("kanbe_api_config.yml")
    cfg = _read_text(cfg_path)

    mode = _find_quoted(cfg, "mode", "remote")
    remote_base = _find_quoted(cfg, "base_url", "")
    local_base = _find_quoted(cfg, "base_url", "")
    # Para diferenciar local.base_url, buscamos com ancora do bloco local
    local_match = re.search(r"^local:\s*(?:\n|\r\n)(?:\s+.*(?:\n|\r\n))*?\s+base_url:\s*\"([^\"]+)\"", cfg, flags=re.MULTILINE)
    if local_match:
        local_base = local_match.group(1)

    api_base_path = _find_quoted(cfg, "api_base_path", "/api/v1")
    api_key = _find_quoted(cfg, "api_key", "")
    timeout = _find_number(cfg, "request_timeout_seconds", 20)
    user_agent = _find_quoted(cfg, "user_agent", "Kanbe-API-Agent/1.0")
    board_id = _find_number(cfg, "default_board_id", 0)

    if not api_key:
        print(json.dumps({
            "ok": False,
            "error": "API key ausente",
            "hint": "Preencha kanbe.api_key no arquivo .kanbe/kanbe_api_config.yml",
        }, ensure_ascii=True, indent=2))
        return 2

    selected_base = local_base if mode == "local" else remote_base
    if not selected_base:
        print(json.dumps({"ok": False, "error": "base_url nao configurada"}, ensure_ascii=True))
        return 2

    base_api = _join_url(selected_base, api_base_path)
    me_url = _join_url(base_api, "/me")
    tasks_url = _join_url(base_api, f"/boards/{board_id}/tasks?{urlencode({'per_page': 50})}")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "User-Agent": user_agent,
    }

    result: dict[str, object] = {
        "ok": True,
        "mode": mode,
        "base_api": base_api,
        "board_id": board_id,
        "checks": [],
    }

    for label, url in (("me", me_url), ("tasks", tasks_url)):
        item = {"check": label, "url": url, "status": None, "ok": False}
        try:
            status, payload = _http_get_json(url, headers=headers, timeout=timeout)
            item["status"] = status
            item["ok"] = 200 <= status < 300
            if label == "tasks":
                tasks = []
                if isinstance(payload, list):
                    tasks = payload
                elif isinstance(payload, dict):
                    data = payload.get("data")
                    if isinstance(data, dict) and isinstance(data.get("tasks"), list):
                        tasks = data["tasks"]
                    elif isinstance(payload.get("tasks"), list):
                        tasks = payload["tasks"]
                item["tasks_count_preview"] = len(tasks)
        except HTTPError as exc:
            item["status"] = exc.code
            item["ok"] = False
            item["error"] = f"HTTPError {exc.code}"
        except URLError as exc:
            item["ok"] = False
            item["error"] = f"URLError {exc.reason}"
        except Exception as exc:  # noqa: BLE001
            item["ok"] = False
            item["error"] = f"{type(exc).__name__}: {exc}"
        result["checks"].append(item)

    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
