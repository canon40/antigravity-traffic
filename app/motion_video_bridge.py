# -*- coding: utf-8 -*-
"""선택 모듈 — 영상 파이프라인 파일이 없을 때 GUI가 죽지 않게 한다."""


def export_ad_package_to_motion(*_a, **_k):
    raise RuntimeError("motion_video_bridge 원본이 복구되지 않았습니다. 동영상 탭은 콘티 패키지 생성만 가능합니다.")


def run_motion_pipeline(*_a, **_k):
    raise RuntimeError("motion_video_bridge 원본이 복구되지 않았습니다.")
