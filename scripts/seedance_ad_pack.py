#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""씨댄스(=Kling 2.0/2.5)용 광고 영상 프롬프트 팩 생성기.

사용 예:
  python scripts/seedance_ad_pack.py "리빙코트 식탁 코팅"
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "ad_videos" / "seedance_prompts"


def _slug(text: str) -> str:
    return re.sub(r"[^\w가-힣]+", "_", (text or "").strip()).strip("_") or "ad"


def _make_prompts(topic: str) -> dict:
    # AUTO BLOG 현재 유입형 톤에 맞춘 광고형 숏폼 구성
    return {
        "topic": topic,
        "models": {
            "seedance_2_5": "kling-video-v2_5",
            "seedance_2_0": "kling-video-v2_6",
        },
        "clips": [
            {
                "name": "hook_5s",
                "duration": "5",
                "prompt": (
                    f"{topic} 문제 제기형 광고 오프닝, 전/후 비교 컷, "
                    "프리미엄 상업 광고 톤, 9:16 세로 영상, 고해상도 제품 광고 스타일"
                ),
            },
            {
                "name": "benefit_10s",
                "duration": "10",
                "prompt": (
                    f"{topic} 핵심 효용 3가지(오염방지/광택/관리시간 단축) 시각화, "
                    "식탁·유리·가전·수전 표면 디테일 클로즈업, 현실적인 라이프스타일 광고"
                ),
            },
            {
                "name": "cta_5s",
                "duration": "5",
                "prompt": (
                    f"{topic} 브랜드 마무리 컷, 신뢰감 있는 톤, "
                    "전문 시공 느낌이 아닌 셀프 사용 가능 메시지, 클릭 유도형 엔딩"
                ),
            },
        ],
        "notes": [
            "모델: 씨댄스 2.5 우선(kling-video-v2_5), 실패 시 2.0 폴백(kling-video-v2_6)",
            "길이: 5s/10s만 사용",
            "한 번에 과금되므로 clip 단위로 1개씩 생성 권장",
        ],
    }


def main() -> int:
    topic = " ".join(sys.argv[1:]).strip() if len(sys.argv) > 1 else "리빙코트 식탁 오염 방지"
    data = _make_prompts(topic)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    out = OUT_DIR / f"{ts}_{_slug(topic)}.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(str(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

