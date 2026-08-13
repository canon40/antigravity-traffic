# -*- coding: utf-8 -*-
"""호환 shim -> app.media.daily_social_ad"""
from __future__ import annotations
from app.media.daily_social_ad import *  # noqa: F403

if __name__ == "__main__":
    import runpy
    runpy.run_module("app.media.daily_social_ad", run_name="__main__")
