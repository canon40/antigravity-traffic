# Permacoat SEO 허브 (antigravity-traffic)

네이버 쇼핑 **순위 추적**, **SEO 점검**, **블로그 초안 생성**을 한 화면에서 운영하는 프로그램입니다.

- **웹:** [permacoat.shop](https://permacoat.shop)
- **백엔드 24h:** Cloudtype (`app.py` + gunicorn)
- **프론트·블로그 API:** Vercel (`vercel.json`)

---

## 이 폴더에 남은 것 (핵심만)

```
login2/
├── app.py                 # Flask 메인 (순위·SEO·블로그 API)
├── templates/index.html   # 대시보드 UI
├── static/                # PWA manifest, service worker
├── api/hub_content.py     # Vercel 블로그 초안 API
├── vercel.json            # permacoat.shop 배포 설정
├── .cloudtype/app.yaml    # Cloudtype gunicorn 설정
├── config.defaults.json   # 기본 키워드·상품
├── data/                  # 프로그램 카탈로그·상태 시드
├── vercel_traffic/
│   └── traffic_session.py # HTTP 트래픽 1회 방문
└── scripts/               # 검증·일일 순위 스크립트
```

---

### Windows 설치파일 (다른 PC · Python 불필요)

이 PC에서 한 번 빌드한 뒤 설치 EXE만 복사합니다.

```bat
build_exe.bat
```

- `dist\PermacoatSEOHub_설치.exe` — 다른 PC에서 실행하면 `%LOCALAPPDATA%\PermacoatSEOHub`에 풀리고 바로 브라우저가 열립니다.
- 바탕화면·시작 메뉴에 바로가기가 생깁니다.
- 설정은 `%LOCALAPPDATA%\PermacoatSEOHub\.env` 에 넣습니다.

### 소스 폴더로 실행할 때

```bat
run_install.bat   :: 최초 1회 (타 PC 포함)
run.bat           :: http://127.0.0.1:5000
```

### 다른 PC에 복사할 때

1. 이 폴더를 복사합니다. **`.venv` 는 복사하지 마세요.** (다른 PC의 Python과 맞지 않습니다. `run_install.bat`이 새로 만듭니다.)
2. Python **3.10+** 를 설치하고 **Add python.exe to PATH** 를 켭니다.
3. `.env.example` 을 `.env` 로 복사한 뒤 API 키를 넣습니다. (`run_install.bat`이 `.env`가 없으면 복사해 줍니다.)
4. `run_install.bat` → `run.bat`

이 저장소에 `javis/` 가 있으면 그걸 씁니다. 외부 JARVIS만 쓸 때는 `.env`에 `JARVIS_ROOT=` 를 지정하세요.

| BAT | 용도 |
|-----|------|
| `run.bat` | 로컬 SEO 허브 서버 |
| `run_install.bat` | venv + 패키지 설치 |
| `run_seo_hub_verify.bat` | API 배포 검증 |
| `rank_daily.bat` | 순위 1회 추적 |
| `traffic_once.bat` | 트래픽 1회 테스트 |
| `run_programs_check.bat` | 모듈 점검 |

---

## 배포

- **Cloudtype Start command:** `gunicorn app:app -b 0.0.0.0:8000 --timeout 120 --workers 1 --access-logfile -`
- 문서: `docs/setup-cloudtype.md`, `docs/setup-vercel.md`

---

## 삭제된 것 (레거시)

Autoblog GUI, 숏츠 팩토리, Playwright 블로그 발행, 모바일 앱, 영상 스튜디오 등은 이 저장소에서 제거했습니다.  
JARVIS 전체 기능은 이 폴더의 `javis/` 또는 `JARVIS_ROOT` 경로를 사용하세요.
