# -*- coding: utf-8 -*-
"""Windows 클립보드에 이미지 넣기 — 에디터 Ctrl+V 삽입용."""
from __future__ import annotations

import os
import sys
from io import BytesIO


def copy_image_to_clipboard(file_path: str) -> bool:
    if sys.platform != "win32":
        return False
    if not file_path or not os.path.isfile(file_path):
        return False
    try:
        from PIL import Image
        import ctypes

        img = Image.open(file_path).convert("RGB")
        output = BytesIO()
        img.save(output, "BMP")
        data = output.getvalue()[14:]
        output.close()
        if not data:
            return False
        CF_DIB = 8
        GMEM_MOVEABLE = 0x0002
        kernel32 = ctypes.windll.kernel32
        user32 = ctypes.windll.user32
        msvcrt = ctypes.cdll.msvcrt
        global_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not global_mem:
            return False
        global_data = kernel32.GlobalLock(global_mem)
        if global_data:
            msvcrt.memcpy(ctypes.c_char_p(global_data), data, len(data))
            kernel32.GlobalUnlock(global_mem)
        user32.OpenClipboard(0)
        try:
            user32.EmptyClipboard()
            user32.SetClipboardData(CF_DIB, global_mem)
            return True
        finally:
            user32.CloseClipboard()
    except Exception:
        return False
