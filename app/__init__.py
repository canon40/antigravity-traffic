# AutoBlog Enterprise OS App Package
#
# 모듈 구조 (실패 격리):
#   app/core/      — 설정·회로차단·Self-Heal·테마
#   app/content/   — 원고·아카이브·SEO·LLM
#   app/publish/   — 네이버/티스토리/블로거 발행
#   app/media/     — 이미지·영상·일일 숏폼
#   app/social/    — 서이추·SNS 업로드
#
# 구 경로(app/copywriter.py 등)는 호환 shim.
# 새 코드는 app.content / app.publish / app.media / app.social 를 권장.
#
# ISOLATE_PLATFORM_FAILS=1 (기본) → 한 플랫폼 실패가 전체를 중단하지 않음.


def __getattr__(name):
    """``gunicorn app:app`` 폴백.

    이 패키지가 루트의 ``app.py`` 를 가리기 때문에 WSGI 서버가 Flask 객체를
    찾지 못한다. 속성 접근 시점에만 허브를 적재해 기존 배포 명령을 살린다.
    """
    if name == "app":
        from wsgi import app as _flask_app

        return _flask_app
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
