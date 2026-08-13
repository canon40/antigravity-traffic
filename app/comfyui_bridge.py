# -*- coding: utf-8 -*-
"""호환 shim -> app.media.comfyui_bridge"""
from __future__ import annotations
from app.media.comfyui_bridge import *  # noqa: F403
from app.media.comfyui_bridge import main

if __name__ == "__main__":
    raise SystemExit(main())
