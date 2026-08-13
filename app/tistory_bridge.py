# -*- coding: utf-8 -*-
"""호환 shim -> app.publish.tistory_bridge"""
from __future__ import annotations
from app.publish.tistory_bridge import *  # noqa: F403
from app.publish.tistory_bridge import (  # noqa: F401
    _login2_root,
    tistory_login2_available as login2_available,
)

if __name__ == "__main__":
    import runpy
    runpy.run_module("app.publish.tistory_bridge", run_name="__main__")
