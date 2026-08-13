# -*- coding: utf-8 -*-
"""검증 → 에러 수정 → 재검증. 라운드당 1000회. 에러 0이 될 때까지.

  python -m app.pipeline.verify_loop
"""
from __future__ import annotations

import ast
import importlib
import json
import py_compile
import sys
import time
import traceback
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

from app.paths import PROJECT_ROOT

CHECKS_PER_ROUND = 1000
MAX_ROUNDS = 1000  # 무한에 가깝게. 한 라운드가 깨끗하면 즉시 종료.
REPORT_PATH = PROJECT_ROOT / "data" / "verify_loop_report.json"

CheckFn = Callable[[], None]


def _ok(msg: str = "") -> None:
    if msg:
        return
    return


def check_seichu_order() -> None:
    from app.pipeline.daily_matrix import SEICHU_ORDER
    from app.social.seichu import normalize_seichu_slots

    assert SEICHU_ORDER == ["NAVER1", "NAVER2", "NAVER3", "TISTORY"]
    p = normalize_seichu_slots(["1", "2", "3", "TISTORY"])
    assert p["naver"] == ["1", "2", "3"]
    assert p["tistory"] is True
    assert p["blogger"] is False


def check_matrix_25() -> None:
    from app.pipeline.daily_matrix import TOPICS, PLATFORMS, _empty_cards, topic_id_for_slot, iter_write_pairs

    assert len(TOPICS) == 5 and len(PLATFORMS) == 5
    assert len(_empty_cards()) == 25
    assert topic_id_for_slot("living") == "living"
    assert topic_id_for_slot("traffic_home") == "life"
    assert topic_id_for_slot("car") == "car"
    assert topic_id_for_slot("bike") == "bike"
    vert = iter_write_pairs(order="vertical")
    horz = iter_write_pairs(order="horizontal")
    assert len(vert) == 25 and len(horz) == 25
    # 세로: 첫 5장이 같은 플랫폼(NAVER1)
    assert all(p["platform"] == "NAVER1" for p in vert[:5])
    assert [p["topic_id"] for p in vert[:5]] == [t["id"] for t in TOPICS]
    # 가로: 첫 5장이 같은 주제(living)
    assert all(p["topic_id"] == "living" for p in horz[:5])


def check_product_truth() -> None:
    from app.content.product_truth import LIVINGCOAT, PERMACOAT_CAR, PERMACOAT_BIKE, product_system_blurb

    assert "수전" in LIVINGCOAT["surfaces"]
    assert "욕실" in LIVINGCOAT["surfaces"]
    assert "타일" in LIVINGCOAT["surfaces"]
    assert "벽" in (LIVINGCOAT.get("not_for") or []) or "벽지" in (LIVINGCOAT.get("not_for") or [])
    assert "15%" in PERMACOAT_CAR["formula"]
    assert "6개월" in PERMACOAT_CAR["beading"]
    assert PERMACOAT_BIKE["grades"]["퀵"] == "일반용"
    car = product_system_blurb("car")
    assert "15%" in car and "6개월" in car
    assert "유입" in product_system_blurb("traffic_home")


def check_daily_batch() -> None:
    from app.content.copywriter import DynamicProductKeywordManager

    batch = DynamicProductKeywordManager.product3_traffic2_batch(exclude=set(), count=5)
    assert [b.get("slot") for b in batch] == ["living", "car", "bike", "traffic_home", "traffic_auto"]
    assert batch[0]["product"]["name"] == "듀라코트 리빙코트"


def check_sales_quota_math() -> None:
    from app.sales.playbook import DAILY_SALES_TARGET, DAILY_SLOTS, expected_closes, huddle_minutes

    assert DAILY_SALES_TARGET == 5
    assert len(DAILY_SLOTS) == 5
    assert expected_closes(1000) == 5
    h = huddle_minutes()
    assert h["commander"].startswith("AutoBlog GUI")
    assert "서이추 댓글에 스토어 URL" in h["forbidden"]


def check_sales_state() -> None:
    from app.sales.quota import load, remaining, summary

    s = summary()
    assert s["target"] == 5
    assert s["left"] >= 0
    data = load()
    assert len(data["slots"]) == 5
    assert remaining(data) == s["left"]


def check_store_links_api() -> None:
    from app.content.product_links import product_key, purchase_cta_block, comment_funnel_text

    assert product_key("듀라코트 리빙코트", "식탁") == "living"
    assert product_key("퍼마코트 자동차", "발수") == "car"
    assert product_key("퍼마코트 바이크", "헬멧") == "bike"
    cta = purchase_cta_block("듀라코트 리빙코트", "식탁", "https://smartstore.naver.com/demo")
    assert "smartstore" in cta.lower()
    funnel = comment_funnel_text("퍼마코트 자동차", "발수", "https://smartstore.naver.com/demo")
    assert "스토어" in funnel


def check_one_click_schema() -> None:
    schema = PROJECT_ROOT / ".agents" / "schemas" / "one_click_pipeline.schema.json"
    assert schema.is_file(), "one_click schema missing"
    data = json.loads(schema.read_text(encoding="utf-8"))
    assert "one_click_plan_v1" in json.dumps(data)


def check_gui_syntax() -> None:
    py_compile.compile(str(PROJECT_ROOT / "apps" / "autoblog_gui.py"), doraise=True)
    py_compile.compile(str(PROJECT_ROOT / "app" / "pipeline" / "one_click_pipeline.py"), doraise=True)
    py_compile.compile(str(PROJECT_ROOT / "app" / "sales" / "playbook.py"), doraise=True)
    py_compile.compile(str(PROJECT_ROOT / "app" / "content_memory.py"), doraise=True)


def check_gui_pages_exist() -> None:
    src = (PROJECT_ROOT / "apps" / "autoblog_gui.py").read_text(encoding="utf-8")
    for name in (
        "def _build_page_agents",
        "def _build_page_heal",
        "def _build_page_sales",
        "def _run_one_click_heal",
        "def _run_verify_loop",
        "지금 자동 포스팅 시작",
    ):
        assert name in src, f"GUI missing {name}"


def check_content_memory_shim() -> None:
    from app.content_memory import MIN_CHARS, MAX_CHARS, enforce_char_range, is_duplicate

    assert MIN_CHARS == 1500
    assert MAX_CHARS == 3000
    assert len(enforce_char_range("가" * 4000)) <= MAX_CHARS
    assert is_duplicate(keyword="___never_used_xyz___") in (True, False)


def check_core_imports() -> None:
    mods = [
        "app.content.copywriter",
        "app.content.product_truth",
        "app.content.product_links",
        "app.pipeline.daily_matrix",
        "app.pipeline.one_click_pipeline",
        "app.social.seichu",
        "app.sales.playbook",
        "app.sales.quota",
        "app.content_memory",
        "app.copywriter",
        "app.circuit_breaker",
    ]
    for m in mods:
        importlib.import_module(m)


def check_llm_skips_qwen34b() -> None:
    from app.content import llm_router

    src = Path(llm_router.__file__).read_text(encoding="utf-8")
    assert "qwen3:8b" in src
    # blog_copy 목록 앞쪽에 4b가 오면 안 됨
    assert '"ollama:qwen3:4b"' not in src.split('"blog_copy"')[1].split("]")[0]


def check_no_syntax_in_app() -> None:
    root = PROJECT_ROOT / "app"
    bad = []
    for p in root.rglob("*.py"):
        if "__pycache__" in str(p):
            continue
        try:
            ast.parse(p.read_text(encoding="utf-8"))
        except SyntaxError as e:
            bad.append(f"{p}: {e}")
    assert not bad, "; ".join(bad[:5])


def check_run_gui_bat() -> None:
    bat = (PROJECT_ROOT / "run_gui.bat").read_text(encoding="utf-8", errors="ignore")
    assert "autoblog_gui.py" in bat
    assert "v2.6" in bat or "AUTO BLOG" in bat


def check_shorts_folder() -> None:
    from app.paths import shorts_video_dir
    from app.media.shorts_folder import list_mp4s

    d = shorts_video_dir()
    assert d.is_dir(), f"쇼츠 폴더 없음: {d}"
    # 파일이 없어도 폴더는 있어야 함. 있으면 mp4 목록 API 동작 확인
    _ = list_mp4s()


CHECK_CATALOG: List[Tuple[str, CheckFn]] = [
    ("seichu_order", check_seichu_order),
    ("matrix_25", check_matrix_25),
    ("product_truth", check_product_truth),
    ("daily_batch", check_daily_batch),
    ("sales_quota_math", check_sales_quota_math),
    ("sales_state", check_sales_state),
    ("store_links", check_store_links_api),
    ("one_click_schema", check_one_click_schema),
    ("gui_syntax", check_gui_syntax),
    ("gui_pages", check_gui_pages_exist),
    ("content_memory", check_content_memory_shim),
    ("core_imports", check_core_imports),
    ("llm_skip_4b", check_llm_skips_qwen34b),
    ("app_ast", check_no_syntax_in_app),
    ("run_gui_bat", check_run_gui_bat),
    ("shorts_folder", check_shorts_folder),
]


def _heal(name: str, err: str) -> List[str]:
    """알려진 구멍만 자동 메움. 고칠까요? 묻지 않음."""
    applied: List[str] = []
    if "No module named 'app.content_memory'" in err or name == "content_memory":
        shim = PROJECT_ROOT / "app" / "content_memory.py"
        if not shim.is_file():
            shim.write_text(
                "# -*- coding: utf-8 -*-\n"
                '"""호환 shim -> app.content.content_memory"""\n'
                "from app.content.content_memory import *  # noqa: F403\n",
                encoding="utf-8",
            )
            applied.append("wrote app/content_memory.py")
    if "def _build_page_sales" in err or name == "gui_pages":
        applied.append("gui_pages: 코드 패치 필요(호출측)")
    try:
        from app.self_heal_agent import run_self_heal

        report = run_self_heal(f"verify_loop:{name}")
        n = len((report or {}).get("applied") or [])
        if n:
            applied.append(f"self_heal {n}")
    except Exception:
        pass
    return applied


def run_round(n: int = CHECKS_PER_ROUND) -> Dict[str, Any]:
    catalog = CHECK_CATALOG
    fails: List[Dict[str, str]] = []
    seen = set()
    t0 = time.time()
    for i in range(max(1, int(n))):
        name, fn = catalog[i % len(catalog)]
        try:
            fn()
        except Exception as e:
            key = f"{name}:{type(e).__name__}:{str(e)[:160]}"
            if key not in seen:
                seen.add(key)
                fails.append({"check": name, "error": str(e)[:400], "tb": traceback.format_exc()[-500:]})
    return {
        "checks": n,
        "unique_fails": len(fails),
        "fails": fails,
        "elapsed_sec": round(time.time() - t0, 3),
        "ok": not fails,
    }


def run_until_clean(
    *,
    checks_per_round: int = CHECKS_PER_ROUND,
    max_rounds: int = MAX_ROUNDS,
) -> Dict[str, Any]:
    history: List[Dict[str, Any]] = []
    round_i = 0
    while round_i < max_rounds:
        round_i += 1
        result = run_round(checks_per_round)
        heals: List[str] = []
        if not result["ok"]:
            for f in result["fails"]:
                heals.extend(_heal(f["check"], f["error"]))
        history.append({"round": round_i, **{k: result[k] for k in ("checks", "unique_fails", "ok", "elapsed_sec")}, "heals": heals, "fails": result["fails"]})
        print(
            f"[verify] round {round_i}/{max_rounds} checks={result['checks']} "
            f"fails={result['unique_fails']} heals={len(heals)} {result['elapsed_sec']}s",
            flush=True,
        )
        if result["ok"]:
            break
    report = {
        "ok": bool(history and history[-1]["ok"]),
        "rounds": round_i,
        "checks_per_round": checks_per_round,
        "history": history[-20:],
        "stopped": "clean" if history and history[-1]["ok"] else "max_rounds",
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main(argv: List[str] | None = None) -> int:
    n = CHECKS_PER_ROUND
    rounds = MAX_ROUNDS
    args = list(argv or sys.argv[1:])
    if "--quick" in args:
        n, rounds = 15, 3
    report = run_until_clean(checks_per_round=n, max_rounds=rounds)
    print(json.dumps({k: report[k] for k in ("ok", "rounds", "stopped", "checks_per_round")}, ensure_ascii=False), flush=True)
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
