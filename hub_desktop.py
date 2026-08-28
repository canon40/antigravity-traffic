# -*- coding: utf-8 -*-
"""더블클릭용 SEO 허브. 브라우저를 열고 Flask를 띄웁니다."""

from __future__ import annotations

import os
import sys
import threading
import webbrowser


def _prepare() -> None:
    os.environ.setdefault("AUTO_START_SCHEDULER", "1")
    os.environ.setdefault("PORT", "5000")
    os.environ.setdefault("HUB_CLOUD_PLATFORM", "local")
    root = os.path.dirname(os.path.abspath(__file__))
    if getattr(sys, "frozen", False):
        root = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    if root not in sys.path:
        sys.path.insert(0, root)
    from hub_paths import bootstrap_user_files, resource_root, writable_root

    bootstrap_user_files()
    res = resource_root()
    if str(res) not in sys.path:
        sys.path.insert(0, str(res))
    os.environ.setdefault("JARVIS_ROOT", str(res / "javis"))
    os.chdir(str(writable_root()))


def main() -> int:
    _prepare()
    port = int(os.environ.get("PORT", "5000"))
    url = f"http://127.0.0.1:{port}"

    def _open() -> None:
        webbrowser.open(url)

    threading.Timer(1.4, _open).start()
    from app import app

    print(f"Permacoat SEO Hub  http://127.0.0.1:{port}", flush=True)
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
