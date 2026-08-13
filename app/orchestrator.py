import time
import random
import asyncio
from datetime import datetime
from app.config import settings
from app.database import db_manager
from app.copywriter import humanized_copywriter
from app.video_engine import video_engine

PRODUCTS = [
    {"name": "듀라코트 리빙코트", "type": "리빙/셀프광택 코팅제"},
    {"name": "퍼마코트 바이크", "type": "바이크 전용 유리막 코팅제"},
    {"name": "퍼마코트 자동차", "type": "자동차 전문 유리막 코팅제"},
]


class SelfHealingOrchestrator:
    """포스팅 루프 — 연속 실패 시 중단 (무한 재시도 금지)."""

    def __init__(self):
        self.is_running = False
        self.total_processed = 0
        self.failed_recoveries = 0
        self.logs = []
        self.max_consecutive_fails = 3
        self.max_cycle_recovers = 5

    def log(self, message: str):
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_entry = f"[{timestamp}] {message}"
        self.logs.append(log_entry)
        if len(self.logs) > 300:
            self.logs.pop(0)
        try:
            print(log_entry)
        except Exception:
            pass

    async def start_infinite_loop(self):
        from app.circuit_breaker import clear_stop, stop_requested, request_stop

        self.is_running = True
        clear_stop()
        self.log("[Orchestrator] 가동 (연속 실패 시 중단)")
        ages = ["20s", "30-40s", "50s+"]
        cycle_recovers = 0
        consecutive_item_fails = 0

        while self.is_running and not stop_requested():
            try:
                self.log("[루프 사이클] 키워드 포스팅 파이프라인")

                for idx in range(1, 41):
                    if not self.is_running or stop_requested():
                        break

                    prod = PRODUCTS[(idx - 1) % len(PRODUCTS)]
                    target_age = ages[(idx - 1) % len(ages)]
                    platform = "네이버 블로그" if idx <= 15 else ("티스토리" if idx <= 20 else "구글 블로그스팟")
                    keyword = f"{prod['name']} 셀프 디테일링 후기 #{idx}"

                    try:
                        db_manager.save_keyword_data(keyword)
                        post_data = humanized_copywriter.generate_humanized_article(
                            prod, keyword, platform, target_age
                        )
                        provider = (post_data.get("provider") or "").lower()
                        if provider == "offline" or len((post_data.get("content") or "")) < 400:
                            consecutive_item_fails += 1
                            self.log(
                                f"   - [{idx}/40] 원고 실패 provider={provider} "
                                f"(연속 {consecutive_item_fails}/{self.max_consecutive_fails})"
                            )
                            if consecutive_item_fails >= self.max_consecutive_fails:
                                request_stop("orchestrator: 원고 연속 실패")
                                self.log("[중단] 연속 원고 실패 — 루프 정지. LLM/원격 API를 고치세요.")
                                self.is_running = False
                                break
                            continue

                        await video_engine.create_30s_short_video(
                            prod["name"], post_data["title"], f"video_{idx}"
                        )
                        consecutive_item_fails = 0
                        self.total_processed += 1
                        self.log(
                            f"   - [{idx}/40] [{platform} | {target_age}] "
                            f"'{prod['name']}' 준비 (엔진: {post_data['provider']})"
                        )
                    except Exception as item_e:
                        consecutive_item_fails += 1
                        self.log(f"   - [{idx}/40] 예외: {item_e} (연속실패 {consecutive_item_fails})")
                        if consecutive_item_fails >= self.max_consecutive_fails:
                            request_stop(str(item_e))
                            self.is_running = False
                            break
                    await asyncio.sleep(0.01)

                if not self.is_running or stop_requested():
                    break
                self.log("[루프 사이클 완료]")
                await asyncio.sleep(1.0)

            except Exception as e:
                cycle_recovers += 1
                self.failed_recoveries += 1
                self.log(
                    f"[복구] 예외: {e} ({cycle_recovers}/{self.max_cycle_recovers})"
                )
                if cycle_recovers >= self.max_cycle_recovers:
                    self.log("[중단] 사이클 복구 한도 초과 — 무한 재시도 금지")
                    self.is_running = False
                    break
                await asyncio.sleep(3.0)

        self.log("[Orchestrator] 정지됨")

    def stop(self):
        from app.circuit_breaker import request_stop

        self.is_running = False
        request_stop("orchestrator.stop")
        self.log("[Orchestrator] 정지 요청")


orchestrator = SelfHealingOrchestrator()
