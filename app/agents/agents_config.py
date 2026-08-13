# -*- coding: utf-8 -*-
"""호환 — 루트 agents_config 재수출."""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from agents_config import *  # noqa: F403,E402
