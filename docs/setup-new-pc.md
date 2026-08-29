# 다른 PC 로 옮기기

옮길 수 있다. 폴더를 복사하거나 저장소를 클론한 뒤 `run_install.bat` 하나만
실행하면 된다. 다만 API 키는 따라오지 않으니 직접 넣어야 한다.

## 순서

```bat
git clone https://github.com/canon40/antigravity-traffic.git
cd antigravity-traffic
run_install.bat
```

`run_install.bat` 이 하는 일은 이렇다.

1. 시스템 Python 을 찾아 `.venv` 생성 (Python 3.10 이상 필요)
2. `.env.example` → `.env` 복사
3. `requirements.txt`, `requirements-blog.txt` 설치
4. 프로그램 카탈로그 갱신
5. Playwright Chromium 설치
6. SEO 허브·트래픽 모듈 검증

끝나면 `run.bat` 으로 실행한다.

## 직접 채워야 하는 것 — `.env`

`.env` 는 저장소에 없다. 시크릿이라 일부러 제외했다. 설치 후 열어서 채운다.

| 키 | 없으면 | 
|---|---|
| `NAVER_CLIENT_ID` / `NAVER_CLIENT_SECRET` | 순위 조회가 HTML 스크래핑으로 돌아가 429 차단이 잦아진다 |
| `GEMINI_API_KEY` | 블로그 초안 생성이 안 된다 |
| `WEBHOOK_SECRET` / `CRON_SECRET` | 트래픽·오케스트레이션 API 가 인증 없이 열린다 |
| `SUPABASE_URL` / `SUPABASE_SERVICE_KEY` | 클라우드 재시작 시 상태가 초기화된다 (로컬만 쓰면 불필요) |

## 따라오는 것 / 안 따라오는 것

작업 결과 대부분은 저장소에 들어 있어서 그대로 이어서 쓸 수 있다.

**따라온다**

- `config.json` — 상품 ID 매핑, 키워드, 집중 공략 목록, 제외 목록
- `data/rank_history_rows.json` — 순위 측정 이력 전체 (736행)
- `data/rank_latest_summary.json` — 마지막 전수 스캔 결과
- `data/keyword_top5_plan.json` — 공략 플랜
- `n8n/seo_hub_cycle.json` — n8n 워크플로

**안 따라온다**

- `.env` — 위 표대로 직접 입력
- `rank_history.csv` — 이력의 레거시 사본이다. 실제 이력은
  `data/rank_history_rows.json` 에 있으니 없어도 손실이 없다.
- `data/keyword_demand.json` — `python keyword_demand.py` 로 다시 만든다
- `.venv` — `run_install.bat` 이 새로 만든다

## 확인

깨끗한 클론에서 `.env` 없이도 아래가 모두 동작하는 것을 확인했다.

```
GET  /api/health          -> 200
GET  /api/keyword/focus   -> 200
POST /api/n8n/cycle       -> 200  (동일한 플랜·집중 공략 산출)
python keyword_top5.py --target 5
```

순위 조회는 `.env` 없이도 HTML 스크래핑으로 동작한다. 다만 네이버가 IP 단위로
차단하므로 API 키를 넣는 편이 안정적이다.

## 알아둘 점

**블로그 GUI 는 다른 프로젝트를 참조한다.** `run_gui.bat` 은 이 PC 에 있는
`D:\@code\AUTO BLOG` 를 먼저 찾고, 없으면 이 저장소의 `blog_main.py` 로
넘어간다. 다른 PC 에서는 후자로 뜨는데 두 GUI 의 기능이 같지는 않다.

**네이버 차단은 IP 단위다.** PC 를 옮기면 차단 이력도 초기화된다. 반대로 같은
회선이면 PC 를 바꿔도 그대로 차단된 상태다.

**Python 3.14 에서 개발했다.** `requirements.txt` 는 3.10 이상을 전제하지만
검증한 것은 3.14 다. 3.10~3.12 에서 문제가 생기면 3.13 이상을 쓰는 편이 낫다.
