# -*- coding: utf-8 -*-
"""호환 shim -> app.core.self_heal_agent"""
from __future__ import annotations
from app.core.self_heal_agent import *  # noqa: F403

if __name__ == "__main__":
    import runpy
    runpy.run_module("app.core.self_heal_agent", run_name="__main__")
