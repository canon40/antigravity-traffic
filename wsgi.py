# -*- coding: utf-8 -*-
"""Gunicorn 진입점.

저장소 루트에는 Flask 허브인 ``app.py`` 와 AutoBlog 코드 묶음인 ``app/``
패키지가 함께 있다. 파이썬은 패키지를 모듈보다 먼저 찾으므로 ``app:app`` 은
빈 패키지를 집어 Flask 객체를 찾지 못한다. 여기서는 파일 경로로 ``app.py`` 를
직접 적재해 그 충돌을 피한다.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_HUB_FILE = Path(__file__).resolve().parent / "app.py"
_MODULE_NAME = "seo_hub_app"


def _load_hub():
    cached = sys.modules.get(_MODULE_NAME)
    if cached is not None:
        return cached
    spec = importlib.util.spec_from_file_location(_MODULE_NAME, _HUB_FILE)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load Flask hub from {_HUB_FILE}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[_MODULE_NAME] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(_MODULE_NAME, None)
        raise
    return module


hub = _load_hub()
app = hub.app
