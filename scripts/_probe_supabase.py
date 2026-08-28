# -*- coding: utf-8 -*-
"""Probe Supabase REST / SQL endpoints. Do not print secrets."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SQL_FILE = ROOT / "docs" / "sql" / "rank_hub.sql"


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if not path.is_file():
        return env
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def find_supabase() -> tuple[str, str, Path]:
    candidates = [
        Path(r"D:\@code\ai-video-studio\.env.local"),
        ROOT / ".env",
        Path.home() / "AppData" / "Local" / "PermacoatSEOHub" / ".env",
    ]
    for path in candidates:
        e = load_env(path)
        url = (e.get("SUPABASE_URL") or e.get("NEXT_PUBLIC_SUPABASE_URL") or "").rstrip("/")
        key = (
            e.get("SUPABASE_SERVICE_ROLE_KEY")
            or e.get("SUPABASE_SERVICE_KEY")
            or e.get("SUPABASE_SECRET_KEY")
            or e.get("SUPABASE_ANON_KEY")
            or e.get("SUPABASE_KEY")
            or ""
        )
        if url.startswith("https://") and "your-project-id" not in url and len(key) > 20:
            return url, key, path
    raise SystemExit("Supabase URL/KEY not found")


def request(url: str, key: str, path: str, method: str = "GET", body=None, extra=None, timeout=20):
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if extra:
        headers.update(extra)
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.status, raw
    except urllib.error.HTTPError as ex:
        return ex.code, ex.read().decode("utf-8", errors="replace")
    except Exception as ex:
        return 0, str(ex)


def main() -> int:
    url, key, src = find_supabase()
    print("source", src)
    print("host", url.split("//")[-1])

    code, raw = request(url, key, "/rest/v1/", extra={"Accept": "application/openapi+json"})
    print("openapi", code, "bytes", len(raw))
    if code == 200:
        spec = json.loads(raw)
        paths = sorted(spec.get("paths") or {})
        print("rest_paths", paths[:80])

    for table in ("rank_history", "rank_hub_state", "keywords"):
        c, b = request(url, key, f"/rest/v1/{table}?select=*&limit=1")
        print("table", table, c, b[:180].replace("\n", " "))

    sql = "select 1 as ok"
    for path, method, body in (
        ("/pg/query", "POST", {"query": sql}),
        ("/pg/v1/query", "POST", {"query": sql}),
        ("/postgres/v1/query", "POST", {"query": sql}),
        ("/database/v1/query", "POST", {"query": sql}),
        ("/sql", "POST", {"query": sql}),
        ("/rest/v1/rpc/exec_sql", "POST", {"query": sql}),
    ):
        c, b = request(url, key, path, method, body)
        print("ddl", path, c, b[:200].replace("\n", " "))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
