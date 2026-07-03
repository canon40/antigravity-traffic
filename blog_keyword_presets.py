# -*- coding: utf-8 -*-
import random
import tkinter as tk
from tkinter import messagebox, ttk

KEYWORD_CATEGORIES = {
    "1. 유리막·발수코팅의 진실 (폭로/어그로형)": [
        "유리막코팅 단점", "유리막코팅 부작용", "유리막코팅 효과 없음",
        "유리막코팅 잔사", "유리막코팅 얼룩", "유리막코팅 까짐",
        "신차 유리막코팅 서비스", "딜러 유리막코팅", "영업사원 유리막코팅",
        "저가형 유리막코팅", "덤핑 유리막코팅", "유리막코팅 가격 거품",
        "세차하면 지워지는 유리막", "일주일 짜리 유리막코팅", "유리막코팅 사기",
        "발수코팅 지속시간", "발수코팅 지속력", "발수코팅 안됨",
        "가짜 유리막코팅", "유리막코팅 눈속임", "유리막코팅 업체 비밀"
    ],
    "2. 화학 성분 및 제조의 비밀 (전문가/애드센스용)": [
        "폴리실라잔 경화", "폴리실라잔 등급", "폴리실라잔 함량",
        "SiO2 코팅제", "이산화규소 코팅", "자연경화형 유리막",
        "실란트 코팅제", "실란 기반 코팅", "시오투 코팅제",
        "침투형 코팅제 원리", "복합 조성물 코팅", "코팅제 배합비",
        "유리막코팅제 만들기", "셀프 코팅제 제조", "코팅제 원료",
        "무기질 코팅제", "유기질 코팅제", "세라믹 코팅제 성분",
        "친수 코팅 vs 발수 코팅", "비딩 쉬팅 차이", "슬릭감 원리"
    ],
    "3. 자동차 셀프 시공 및 관리제 대안 (구매 유도형)": [
        "유리막코팅 관리제", "유리막 관리제 추천", "유리막 코팅제 셀프",
        "자동차 관리제 효과", "셀프 세차 관리제", "물왁스 관리제 차이",
        "초발수 코팅제", "고성능 발수제", "자동차 슬릭감 개선",
        "셀프 유리막코팅 방법", "유리막코팅 유지 비용", "가성비 유리막코팅",
        "세차 미트질 유리막", "카샴푸 유리막 영향", "유리막코팅 후 세차"
    ],
    "4. 리빙 및 홈케어 영역 (2회차 교차 발행용)": [
        "리빙코팅제 효과", "셀프 홈케어 코팅", "홈코팅제 추천",
        "싱크대 상판 유리막코팅", "대리석 상판 코팅", "아일랜드 식탁 코팅",
        "싱크대 물때 방지", "인조대리석 코팅제", "싱크대 오염 방지",
        "욕실 발수코팅", "화장실 유리 코팅", "거울 김서림 방지",
        "샤워부스 물때", "세면대 코팅제", "양변기 코팅",
        "가구 코팅제", "원목 가구 유리막", "가구 스크래치 방지"
    ],
    "5. 잘못 알고 있는 세차/코팅 상식 (팩트 체크형)": [
        "신차 코팅 시기", "새 차 유리막코팅 언제", "신차 도장면 경화",
        "유리막코팅하면 세차 안 해도", "유리막코팅 스크래치 방지 오해",
        "왁스 위에 유리막", "유리막 위에 왁스", "코팅제 레이어링 순서",
        "경도 9H의 진실", "유리막코팅 경도 테스트", "9H 유리막코팅 사기"
    ],
    "6. 구글 안티그래비티 프로젝트 (테크/IT)": [
        "구글안티그래비티", "antigravity", "구글X프로젝트", "구글신기술", "반중력프로그램",
        "구글비밀연구소", "구글프로젝트", "미래기술트렌드", "과학기술상식", "구글실험"
    ]
}

KEYWORD_COMBOS = {
    "안티그래비티 (구글X코팅)": {
        "core": [
            "구글안티그래비티", "antigravity", "구글X프로젝트", "구글신기술", "반중력프로그램",
            "구글비밀연구소", "구글프로젝트", "미래기술트렌드", "과학기술상식", "구글실험",
            "유리막코팅단점", "유리막코팅부작용", "유리막코팅효과없음", "가짜유리막코팅", "유리막코팅눈속임",
            "유리막코팅사기", "일주일짜리유리막", "발수코팅지속력", "유리막코팅잔사", "유리막코팅업체비밀",
            "폴리실라잔", "폴리실라잔경화", "이산화규소코팅", "SiO2코팅제", "침투형코팅제원리",
            "복합조성물코팅", "화학코팅기술", "유리막코팅관리제", "자동차관리제효과", "셀프유리막코팅"
        ],
        "pools": []
    },
    "1회차 (자동차 폭로)": {
        "core": ["신차 유리막코팅 서비스", "유리막코팅 단점", "폴리실라잔 함량"],
        "pools": ["1. 유리막·발수코팅의 진실 (폭로/어그로형)", "2. 화학 성분 및 제조의 비밀 (전문가/애드센스용)", "3. 자동차 셀프 시공 및 관리제 대안 (구매 유도형)", "5. 잘못 알고 있는 세차/코팅 상식 (팩트 체크형)"]
    },
    "2회차 (리빙 확장)": {
        "core": ["싱크대 상판 유리막코팅", "리빙코팅제 효과", "싱크대 물때 방지"],
        "pools": ["4. 리빙 및 홈케어 영역 (2회차 교차 발행용)", "2. 화학 성분 및 제조의 비밀 (전문가/애드센스용)"]
    },
    "3회차 (팩트 체크)": {
        "core": ["신차 코팅 시기", "경도 9H의 진실"],
        "pools": ["5. 잘못 알고 있는 세차/코팅 상식 (팩트 체크형)", "2. 화학 성분 및 제조의 비밀 (전문가/애드센스용)", "3. 자동차 셀프 시공 및 관리제 대안 (구매 유도형)"]
    }
}


def open_keyword_preset_dialog(app):
    dialog = tk.Toplevel(app.root)
    dialog.title("💡 키워드 프리셋 선택기 (30개 매칭)")
    dialog.geometry("1050x780")
    dialog.configure(bg=app.color_bg)
    dialog.transient(app.root)
    dialog.grab_set()

    # 윈도우 중앙 정렬
    dialog.update_idletasks()
    w = dialog.winfo_width()
    h = dialog.winfo_height()
    x = app.root.winfo_x() + (app.root.winfo_width() - w) // 2
    y = app.root.winfo_y() + (app.root.winfo_height() - h) // 2
    dialog.geometry(f"+{x}+{y}")

    # 타이틀
    header = tk.Frame(dialog, bg=app.color_bg, pady=15)
    header.pack(fill="x")
    tk.Label(header, text="📋 키워드 프리셋 조합기", font=("Malgun Gothic", 16, "bold"), bg=app.color_bg, fg="white").pack()
    tk.Label(header, text="선택한 키워드를 자동으로 조합해 총 30개의 키워드 세트를 채워줍니다.", font=("Malgun Gothic", 10), bg=app.color_bg, fg="#a3a3a3").pack(pady=2)

    # 메인 바디 프레임
    main_frame = tk.Frame(dialog, bg=app.color_bg)
    main_frame.pack(fill="both", expand=True, padx=20, pady=5)

    # 좌측: 카테고리별 키워드 리스트 (스크롤)
    left_frame = tk.LabelFrame(main_frame, text=" 📂 카테고리별 키워드 목록 ", font=app.font_bold, bg=app.color_bg, fg="white", bd=1, padx=10, pady=10)
    left_frame.pack(side="left", fill="both", expand=True, padx=(0, 10))

    # 스크롤 캔버스
    canvas = tk.Canvas(left_frame, bg=app.color_bg, highlightthickness=0)
    scrollbar = ttk.Scrollbar(left_frame, orient="vertical", command=canvas.yview)
    scroll_content = tk.Frame(canvas, bg=app.color_bg)

    scroll_content.bind(
        "<Configure>",
        lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
    )
    canvas.create_window((0, 0), window=scroll_content, anchor="nw")
    canvas.configure(yscrollcommand=scrollbar.set)

    canvas.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")

    # 키워드 체크박스 변수 보관용
    keyword_vars = {}

    for cat_name, kw_list in KEYWORD_CATEGORIES.items():
        cat_lbl = tk.Label(scroll_content, text=cat_name, font=("Malgun Gothic", 11, "bold"), bg=app.color_bg, fg="#3b82f6", anchor="w")
        cat_lbl.pack(fill="x", pady=(10, 5))

        grid_frame = tk.Frame(scroll_content, bg=app.color_bg)
        grid_frame.pack(fill="x", padx=10, pady=5)

        cols = 3
        for idx, kw in enumerate(kw_list):
            var = tk.BooleanVar(value=False)
            keyword_vars[kw] = var

            cb = tk.Checkbutton(
                grid_frame, text=kw, variable=var,
                font=app.font_main, bg=app.color_bg, fg="white",
                selectcolor="#1e293b", activebackground=app.color_bg,
                activeforeground="white"
            )
            r = idx // cols
            c = idx % cols
            cb.grid(row=r, column=c, sticky="w", padx=8, pady=4)

    # 우측: 퀵 조합기 및 선택 개수 안내
    right_frame = tk.Frame(main_frame, bg=app.color_bg, width=320)
    right_frame.pack(side="right", fill="both", padx=(10, 0))
    right_frame.pack_propagate(False)

    # 퀵 조합 카드
    combo_card = tk.LabelFrame(right_frame, text=" ⚡ 원클릭 30개 자동 완성 ", font=app.font_bold, bg=app.color_card, fg="white", bd=1, padx=15, pady=15)
    combo_card.pack(fill="x", pady=(0, 15))

    def apply_combo(name):
        # 1. 기존 선택 초기화
        for var in keyword_vars.values():
            var.set(False)

        combo = KEYWORD_COMBOS[name]
        core = combo["core"]
        pools_names = combo["pools"]

        if name == "안티그래비티 (구글X코팅)":
            app.entry_keywords.delete(0, tk.END)
            app.entry_keywords.insert(0, ", ".join(core))
            dialog.destroy()
            return

        # 핵심 키워드는 체크
        for kw in core:
            if kw in keyword_vars:
                keyword_vars[kw].set(True)

        # 풀에서 중복 없이 나머지 27/28개 랜덤 추출
        pool_kws = []
        for p_name in pools_names:
            pool_kws.extend(KEYWORD_CATEGORIES[p_name])

        pool_kws = list(set(pool_kws))
        pool_kws = [k for k in pool_kws if k not in core]

        target_total = 30
        need = target_total - len(core)
        sampled = random.sample(pool_kws, min(len(pool_kws), need))

        for kw in sampled:
            if kw in keyword_vars:
                keyword_vars[kw].set(True)

        update_selected_count()

    for name in KEYWORD_COMBOS.keys():
        btn = tk.Button(
            combo_card, text=f"{name} 완성", font=app.font_bold,
            bg="#2563eb", fg="white", bd=0, activebackground="#1d4ed8",
            activeforeground="white", cursor="hand2", pady=8,
            command=lambda n=name: apply_combo(n)
        )
        btn.pack(fill="x", pady=5)

    # 전체 랜덤 버튼
    def apply_total_random():
        for var in keyword_vars.values():
            var.set(False)

        all_kws = list(keyword_vars.keys())
        sampled = random.sample(all_kws, min(len(all_kws), 30))
        for kw in sampled:
            keyword_vars[kw].set(True)
        update_selected_count()

    rnd_btn = tk.Button(
        combo_card, text="🎲 전체 랜덤 30개 조합", font=app.font_bold,
        bg="#10b981", fg="white", bd=0, activebackground="#059669",
        activeforeground="white", cursor="hand2", pady=8,
        command=apply_total_random
    )
    rnd_btn.pack(fill="x", pady=(15, 0))

    # 하단 선택 상태 카드
    status_card = tk.LabelFrame(right_frame, text=" 📊 선택한 키워드 현황 ", font=app.font_bold, bg=app.color_card, fg="white", bd=1, padx=15, pady=15)
    status_card.pack(fill="both", expand=True)

    lbl_count = tk.Label(status_card, text="선택된 키워드: 0개", font=("Malgun Gothic", 12, "bold"), bg=app.color_card, fg="#60a5fa")
    lbl_count.pack(anchor="w", pady=(0, 10))

    info_lbl = tk.Label(
        status_card, text="💡 권장수량: 30개\n\n직접 여러 개를 골라 체크한 뒤 아래 완료 버튼을 누르거나, 위의 원클릭 완성 버튼을 활용하세요.",
        font=app.font_main, bg=app.color_card, fg="#9ca3af", justify="left", wraplength=260
    )
    info_lbl.pack(fill="x", anchor="w")

    def update_selected_count():
        selected = [kw for kw, var in keyword_vars.items() if var.get()]
        lbl_count.config(text=f"선택된 키워드: {len(selected)}개")

    # 모든 체크박스에 카운터 업데이트 바인딩
    for var in keyword_vars.values():
        var.trace_add("write", lambda *args: update_selected_count())

    # 전체 해제 버튼
    def clear_all():
        for var in keyword_vars.values():
            var.set(False)
        update_selected_count()

    clear_btn = tk.Button(
        status_card, text="❌ 전체 선택 해제", font=app.font_bold,
        bg="#4b5563", fg="white", bd=0, activebackground="#374151",
        cursor="hand2", command=clear_all
    )
    clear_btn.pack(side="bottom", fill="x", pady=5)

    # 하단 액션 버튼 프레임
    bottom_frame = tk.Frame(dialog, bg=app.color_bg, pady=15)
    bottom_frame.pack(fill="x", side="bottom")

    def confirm_selection():
        selected = [kw for kw, var in keyword_vars.items() if var.get()]
        if not selected:
            messagebox.showwarning("경고", "키워드를 하나 이상 선택해 주세요.")
            return

        if len(selected) != 30:
            if not messagebox.askyesno("알림", f"현재 선택된 키워드는 {len(selected)}개입니다.\n권장 사항인 30개를 채우지 않고 적용하시겠습니까?"):
                return

        app.entry_keywords.delete(0, tk.END)
        app.entry_keywords.insert(0, ", ".join(selected))
        dialog.destroy()

    confirm_btn = tk.Button(
        bottom_frame, text="✅ 선택 완료 및 적용하기", font=("Malgun Gothic", 12, "bold"),
        bg="black", fg="white", bd=0, activebackground="#1e293b",
        cursor="hand2", padx=50, pady=10, command=confirm_selection
    )
    confirm_btn.pack()
