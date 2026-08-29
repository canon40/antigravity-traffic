"""앱 데이터 경로·상품 DB (APK에서 products.json 누락 시 내장 DB 사용)."""
import json
import os

from hub_runtime import uses_ephemeral_disk
from hub_paths import writable_root

# 스토어 실측 기준 3종 (2026-08-29 확인)
EMBEDDED = {
    "store_name": "나눔랩",
    "products": {
        "10713170202": "듀라코트 리빙코트",
        "12639296730": "퍼마코트 바이크",
        "12809532969": "퍼마코트 자동차",
    },
}


def get_storage_dir():
    """쓰기 가능한 앱 저장소 (클라우드: /tmp, EXE: %LOCALAPPDATA%, 소스: 프로젝트 폴더)."""
    if uses_ephemeral_disk():
        data = "/tmp/anty-traffic"
        os.makedirs(data, exist_ok=True)
        return data
    data = os.environ.get("FLET_APP_STORAGE_DATA") or os.environ.get("HUB_HOME")
    if data:
        os.makedirs(data, exist_ok=True)
        return data
    path = str(writable_root())
    os.makedirs(path, exist_ok=True)
    return path


def _read_json(path):
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_products():
    candidates = [
        os.path.join(os.getcwd(), "products.json"),
        "products.json",
    ]
    for path in candidates:
        data = _read_json(path)
        if data and data.get("products"):
            return data.get("store_name", "나눔랩"), data["products"]
    return EMBEDDED["store_name"], dict(EMBEDDED["products"])
