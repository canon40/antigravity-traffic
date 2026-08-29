# n8n 을 헤드로 쓰기

허브(Flask)는 실행 엔진이고, n8n 이 언제 무엇을 돌릴지 결정하는 머리 역할을
맡는다. 스케줄·분기·알림·재시도는 n8n 이 하고, 허브는 HTTP 로 명령을 받는다.

## 1. 허브에 시크릿 설정

**이걸 먼저 해야 한다.** 시크릿이 비어 있으면 트래픽·오케스트레이션
엔드포인트가 인증 없이 열려서 URL 만 알면 누구나 호출할 수 있다.

Cloudtype 콘솔 → 환경변수에 추가한다.

```
WEBHOOK_SECRET=<충분히 긴 무작위 문자열>
CRON_SECRET=<다른 무작위 문자열>
```

설정 후 재배포한다. 확인:

```bash
# 401 이어야 정상
curl.exe -X POST https://<허브>/api/n8n/cycle -H "Content-Type: application/json" -d "{}"
```

## 2. n8n 환경변수

n8n 인스턴스에 두 개를 넣는다.

| 변수 | 값 |
|---|---|
| `SEO_HUB_BASE` | 허브 주소 (뒤에 `/` 없이) |
| `SEO_HUB_SECRET` | 위에서 정한 `WEBHOOK_SECRET` |

n8n 을 도커로 돌린다면:

```bash
docker run -d --name n8n -p 5678:5678 \
  -e SEO_HUB_BASE="https://port-0-antigravity-traffic-mqg8473t248a0738.sel3.cloudtype.app" \
  -e SEO_HUB_SECRET="<WEBHOOK_SECRET 과 같은 값>" \
  -v n8n_data:/home/node/.n8n \
  docker.n8n.io/n8nio/n8n
```

## 3. 워크플로 가져오기

n8n → Workflows → Import from File → `n8n/seo_hub_cycle.json`

기본 동작은 이렇다. 6시간마다 공략 플랜을 갱신하고, 즉시 공략 대상이 있으면
그 순서대로 5분 간격으로 트래픽을 한 건씩 보내고, 없으면 리포트로 빠진다.

`리포트 문구` 노드 뒤에 Slack·Telegram·Gmail 노드를 붙이면 알림이 된다.

## 4. 허브가 제공하는 엔드포인트

인증이 필요한 것은 `Authorization: Bearer <WEBHOOK_SECRET>` 헤더를 붙인다.
`X-Webhook-Secret` 헤더도 받는다.

| 메서드 | 경로 | 인증 | 용도 |
|---|---|---|---|
| POST | `/api/n8n/cycle` | 필요 | 순위 확인 → 플랜 → 집중공략 지정을 한 번에 |
| GET | `/api/keyword/focus` | 불필요 | 현재 집중 공략 목록·제외 목록 조회 |
| POST | `/api/keyword/focus` | 필요 | 집중 공략 목록 직접 지정 |
| GET | `/api/keyword/top5` | 불필요 | 플랜 조회 (`?target=5&live=1&limit=40`) |
| POST | `/api/traffic` | 필요 | 트래픽 1회 (`target_url` 생략 시 허브가 선택) |
| POST | `/api/start`, `/api/stop` | 불필요 | 루프 토글 (`{"scope":"traffic"\|"rank"\|"all"}`) |
| GET | `/api/health` | 불필요 | 상태 확인 |
| GET | `/api/status` | 불필요 | 전체 현황 |
| GET | `/api/logs` | 불필요 | 최근 로그 |

### `/api/n8n/cycle` 요청

```json
{
  "target": 5,
  "live": false,
  "limit": 40,
  "set_focus": true
}
```

`live` 를 `true` 로 하면 네이버를 직접 조회해 최신 순위로 갱신한다. 느리고
차단 위험이 있으니 하루 1~2회로 제한하는 편이 낫다. `false` 면 저장된
이력과 마지막 전수 스캔 결과를 합쳐 즉시 응답한다.

### 응답

```json
{
  "success": true,
  "target": 5,
  "in_target": 7,
  "counts": { "locked": 7, "strike": 3, "near": 1, "mid": 5, "long": 129 },
  "focus_keywords": ["리빙코트 처음 사용법", "리빙코트"],
  "queue": [
    {
      "keyword": "리빙코트 처음 사용법",
      "rank": 7,
      "gap": 2,
      "tier": "strike",
      "product": "듀라코트 리빙코트",
      "action": "집중 트래픽 + 상품명·태그 정밀 교정"
    }
  ],
  "built_at": "2026-08-29 14:14:26"
}
```

`counts` 로 분기하고 `queue` 를 순회하면 된다. 티어는 목표 순위까지 남은
거리로 정해진다.

| 티어 | 뜻 |
|---|---|
| `locked` | 목표 달성 — 유지만 |
| `strike` | 10위 이내, 즉시 공략 |
| `near` | 30위 이내, 단기 |
| `mid` | 100위 이내, 중기 |
| `long` | 미노출, 장기 |

## 5. 주의할 점

**네이버 rate limit 이 실질적인 상한이다.** 허브의 백오프 하한이 5분
(`MIN_INTERVAL_SEC=300`)이고, 429 를 받으면 간격을 2배씩 늘려 최대 2시간
(`MAX_INTERVAL_SEC=7200`)까지 벌린다. n8n 에서 이보다 짧게 몰아치면 429 가
쌓여 오히려 전체 속도가 느려진다.

**허브의 자체 트래픽 루프와 겹치지 않게 한다.** n8n 이 머리를 맡는다면
`POST /api/stop` 에 `{"scope":"traffic"}` 을 보내 허브 내부 루프를 끄고 n8n 이
`/api/traffic` 만 호출하도록 하는 편이 간격 통제가 쉽다.

**`--workers 1` 을 유지한다.** 워커를 늘리면 각 워커가 트래픽 루프를 따로
돌려 네이버 요청이 배로 늘어난다.

**상품명 교정은 자동화 대상이 아니다.** 순위에 가장 크게 작용하는 상품명
필드는 판매자센터에서 직접 고쳐야 한다. n8n 으로 할 수 있는 건 순위 추적과
트래픽 배분, 그리고 알림까지다.
