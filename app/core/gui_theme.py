"""AUTO BLOG v2.6 PRO GUI 테마."""

THEMES = {
    "dark": {
        "name": "dark",
        "bg": "#0b0e14",
        "surface": "#12171f",
        "surface2": "#1a2030",
        "surface3": "#222a3a",
        "border": "#2a3348",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "accent": "#7c3aed",
        "accent_hover": "#8b5cf6",
        "accent_fg": "#ffffff",
        "accent2": "#6366f1",
        "hero_from": "#1e1438",
        "hero_to": "#151a2e",
        "danger": "#f43f5e",
        "ok": "#22c55e",
        "warn": "#f59e0b",
        "gold": "#fbbf24",
        "badge_naver": "#22c55e",
        "badge_blogger": "#f59e0b",
        "badge_tistory": "#38bdf8",
        "console_bg": "#080b10",
        "console_fg": "#86efac",
        "nav_active_bg": "#7c3aed",
        "nav_active_fg": "#ffffff",
        "pill_bg": "#1a2332",
        "font_ui": ("Malgun Gothic", 10),
        "font_title": ("Malgun Gothic", 20, "bold"),
        "font_hero": ("Malgun Gothic", 22, "bold"),
        "font_card_title": ("Malgun Gothic", 11, "bold"),
        "font_mono": ("Cascadia Mono", 9),
    },
    "light": {
        "name": "light",
        "bg": "#f4f6fb",
        "surface": "#ffffff",
        "surface2": "#eef1f8",
        "surface3": "#e2e8f0",
        "border": "#d0d7e5",
        "text": "#0f172a",
        "muted": "#64748b",
        "accent": "#7c3aed",
        "accent_hover": "#6d28d9",
        "accent_fg": "#ffffff",
        "accent2": "#4f46e5",
        "hero_from": "#ede9fe",
        "hero_to": "#e0e7ff",
        "danger": "#e11d48",
        "ok": "#16a34a",
        "warn": "#d97706",
        "gold": "#b45309",
        "badge_naver": "#16a34a",
        "badge_blogger": "#d97706",
        "badge_tistory": "#0284c7",
        "console_bg": "#0f172a",
        "console_fg": "#bbf7d0",
        "nav_active_bg": "#7c3aed",
        "nav_active_fg": "#ffffff",
        "pill_bg": "#e2e8f0",
        "font_ui": ("Malgun Gothic", 10),
        "font_title": ("Malgun Gothic", 20, "bold"),
        "font_hero": ("Malgun Gothic", 22, "bold"),
        "font_card_title": ("Malgun Gothic", 11, "bold"),
        "font_mono": ("Cascadia Mono", 9),
    },
}


def badge_color(theme: dict, platform: str) -> str:
    p = (platform or "").upper()
    if "BLOG" in p:
        return theme["badge_blogger"]
    if "TIST" in p:
        return theme["badge_tistory"]
    return theme["badge_naver"]
