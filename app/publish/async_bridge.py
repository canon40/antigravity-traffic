# -*- coding: utf-8 -*-
"""동기 래퍼에서 코루틴 실행 — 이미 이벤트 루프가 있어도 안전."""
from __future__ import annotations

import asyncio
import concurrent.futures
from typing import Any, Coroutine, TypeVar

T = TypeVar("T")


def run_coro_blocking(coro: Coroutine[Any, Any, T]) -> T:
    """asyncio.run 대체. GUI/원클릭 배치처럼 이미 루프가 돌 때 ThreadPool에서 실행."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    def _runner() -> T:
        return asyncio.run(coro)

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(_runner).result()
