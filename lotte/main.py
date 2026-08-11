import os
import sqlite3
import random
import requests
import threading
import urllib.parse
import webbrowser
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.scrollview import ScrollView
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.uix.popup import Popup
from kivy.graphics import Color, RoundedRectangle, Rectangle, Ellipse
from kivy.core.window import Window
from kivy.clock import Clock
from kivy.utils import platform

# Set database path safe for android
if platform == 'android':
    try:
        from android.storage import app_storage_path
        db_dir = app_storage_path()
    except Exception:
        db_dir = "."
else:
    db_dir = "."
DB_NAME = os.path.join(db_dir, "lotto_history.db")
APP_VERSION = "1.0"
VERSION_CHECK_URL = "https://raw.githubusercontent.com/canon40/antigravity-traffic/main/lotte/version.json"

def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS lotto_history (
            drwNo INTEGER PRIMARY KEY,
            drwNoDate TEXT,
            num1 INTEGER,
            num2 INTEGER,
            num3 INTEGER,
            num4 INTEGER,
            num5 INTEGER,
            num6 INTEGER,
            bonus INTEGER
        )
    """)
    conn.commit()
    conn.close()

def save_draw_to_db(drwNo, drwNoDate, nums, bonus):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR REPLACE INTO lotto_history (drwNo, drwNoDate, num1, num2, num3, num4, num5, num6, bonus)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (drwNo, drwNoDate, nums[0], nums[1], nums[2], nums[3], nums[4], nums[5], bonus))
    conn.commit()
    conn.close()

def get_latest_stored_draw():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT MAX(drwNo) FROM lotto_history")
        res = cursor.fetchone()
        return res[0] if res[0] is not None else 0
    except Exception:
        return 0
    finally:
        conn.close()

def get_recent_draws(limit=10):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT drwNo, drwNoDate, num1, num2, num3, num4, num5, num6, bonus FROM lotto_history ORDER BY drwNo DESC LIMIT ?", (limit,))
        return cursor.fetchall()
    except Exception:
        return []
    finally:
        conn.close()

def get_draw_data(drwNo):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT num1, num2, num3, num4, num5, num6, bonus FROM lotto_history WHERE drwNo = ?", (drwNo,))
        return cursor.fetchone()
    except Exception:
        return None
    finally:
        conn.close()

def fetch_lotto_draw(draw_no):
    try:
        url = f"https://www.dhlottery.co.kr/common.do?method=getLottoNumber&drwNo={draw_no}"
        resp = requests.get(url, timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            if data.get("returnValue") == "success":
                nums = [data[f"drwtNo{i}"] for i in range(1, 7)]
                bonus = data["bnusNo"]
                date = data["drwNoDate"]
                return {
                    "drwNo": draw_no,
                    "drwNoDate": date,
                    "nums": nums,
                    "bonus": bonus
                }
    except Exception as e:
        print(f"Error fetching draw {draw_no}: {e}")
    return None

def calculate_ac(numbers):
    if len(numbers) != 6:
        return 0
    diffs = set()
    for i in range(len(numbers)):
        for j in range(i + 1, len(numbers)):
            diffs.add(abs(numbers[i] - numbers[j]))
    return len(diffs) - 5

def check_winning_rank(user_nums, draw_nums, bonus_num):
    user_set = set(user_nums)
    draw_set = set(draw_nums)
    matches = len(user_set & draw_set)
    if matches == 6:
        return 1
    elif matches == 5:
        if bonus_num in user_set:
            return 2
        else:
            return 3
    elif matches == 4:
        return 4
    elif matches == 3:
        return 5
    return 0

class StyledButton(Button):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.background_normal = ''
        self.background_color = (0, 0, 0, 0)
        self.color = (1, 1, 1, 1)
        self.bold = True
        self.bind(pos=self.update_canvas, size=self.update_canvas)

    def update_canvas(self, *args):
        self.canvas.before.clear()
        with self.canvas.before:
            if self.state == 'normal':
                Color(0.09, 0.45, 0.8, 1)
            else:
                Color(0.07, 0.35, 0.6, 1)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[8])

class NeonButton(Button):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.background_normal = ''
        self.background_color = (0, 0, 0, 0)
        self.color = (0, 1, 0.9, 1)
        self.bold = True
        self.bind(pos=self.update_canvas, size=self.update_canvas)

    def update_canvas(self, *args):
        self.canvas.before.clear()
        with self.canvas.before:
            if self.state == 'normal':
                Color(0.07, 0.13, 0.22, 1)
            else:
                Color(0.09, 0.22, 0.35, 1)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[8])
            Color(0, 0.8, 0.7, 0.5)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[8], border=(1, 1, 1, 1))

class LottoBall(Label):
    def __init__(self, number, **kwargs):
        super().__init__(**kwargs)
        self.text = str(number)
        self.bold = True
        self.font_size = '18sp'
        self.color = (1, 1, 1, 1)
        self.size_hint = (None, None)
        self.size = (45, 45)
        self.number = number
        self.bind(pos=self.update_canvas, size=self.update_canvas)

    def update_canvas(self, *args):
        self.canvas.before.clear()
        n = self.number
        if n <= 10:
            color = (0.95, 0.7, 0.1, 1)   # Yellow
        elif n <= 20:
            color = (0.1, 0.5, 0.85, 1)   # Blue
        elif n <= 30:
            color = (0.9, 0.25, 0.25, 1)  # Red
        elif n <= 40:
            color = (0.5, 0.5, 0.5, 1)     # Grey
        else:
            color = (0.2, 0.7, 0.2, 1)     # Green

        with self.canvas.before:
            Color(*color)
            Ellipse(pos=self.pos, size=self.size)

class HeaderWidget(BoxLayout):
    def __init__(self, title_text, version_text="", **kwargs):
        super().__init__(**kwargs)
        self.orientation = 'horizontal'
        self.padding = [15, 15]
        self.size_hint_y = None
        self.height = 70
        self.bind(pos=self.update_canvas, size=self.update_canvas)
        
        title_lbl = Label(text=title_text, font_size='20sp', bold=True, color=(0.1, 0.8, 1, 1), halign='left', size_hint_x=0.7)
        title_lbl.bind(size=title_lbl.setter('text_size'))
        self.add_widget(title_lbl)
        
        if version_text:
            v_lbl = Label(text=f"v{version_text}", font_size='12sp', color=(0.5, 0.5, 0.5, 1), halign='right', size_hint_x=0.3)
            v_lbl.bind(size=v_lbl.setter('text_size'))
            self.add_widget(v_lbl)

    def update_canvas(self, *args):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(0.08, 0.12, 0.2, 1)
            Rectangle(pos=self.pos, size=self.size)

class HomeScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            Color(0.05, 0.07, 0.12, 1)
            Rectangle(pos=(0, 0), size=(Window.width, Window.height))
            
        layout = BoxLayout(orientation='vertical')
        
        header = HeaderWidget(title_text="🛸 Lotto Antigravity", version_text=APP_VERSION)
        layout.add_widget(header)
        
        self.balls_layout = BoxLayout(orientation='horizontal', spacing=10, size_hint_y=None, height=60, padding=[20, 0])
        self.balls_layout.add_widget(Label(text="눌러서 번호를 생성해 보세요.", color=(0.6, 0.6, 0.6, 1)))
        layout.add_widget(self.balls_layout)
        
        self.diag_info_label = Label(text="총합: -  |  AC값: -  |  홀짝: -", size_hint_y=None, height=30, color=(0.6, 0.8, 1, 1))
        layout.add_widget(self.diag_info_label)
        
        self.status_label = Label(text="데이터베이스 연동 완료.", size_hint_y=None, height=30, color=(0.4, 0.8, 0.4, 1))
        layout.add_widget(self.status_label)
        
        btn_layout = GridLayout(cols=2, spacing=10, padding=15, size_hint_y=None, height=200)
        
        btn_gen = StyledButton(text="🎯 번호 자동 생성")
        btn_gen.bind(on_press=self.generate_numbers)
        
        btn_sync = StyledButton(text="🔄 API DB 동기화")
        btn_sync.bind(on_press=self.sync_database)
        
        btn_stats = StyledButton(text="📊 당첨 조회 및 이력")
        btn_stats.bind(on_press=self.go_to_stats)
        
        btn_settings = StyledButton(text="⚙️ 과학적 필터 설정")
        btn_settings.bind(on_press=self.go_to_settings)
        
        btn_qr = NeonButton(text="📷 QR 당첨 스캔")
        btn_qr.bind(on_press=self.go_to_qr)
        
        btn_layout.add_widget(btn_gen)
        btn_layout.add_widget(btn_sync)
        btn_layout.add_widget(btn_stats)
        btn_layout.add_widget(btn_settings)
        btn_layout.add_widget(btn_qr)
        btn_layout.add_widget(Label(text="")) # Placeholder
        
        layout.add_widget(btn_layout)
        
        # Results scroll area
        self.results_scroll = ScrollView()
        self.results_layout = GridLayout(cols=1, spacing=5, size_hint_y=None, padding=[10, 10])
        self.results_layout.bind(minimum_height=self.results_layout.setter('height'))
        self.results_scroll.add_widget(self.results_layout)
        layout.add_widget(self.results_scroll)
        
        self.add_widget(layout)
        
        # Trigger update check in background thread
        threading.Thread(target=self.check_for_updates, daemon=True).start()
        
        # Trigger database sync automatically at startup in background
        Clock.schedule_once(lambda dt: self.sync_database(None), 0.5)

    def check_for_updates(self):
        try:
            resp = requests.get(VERSION_CHECK_URL, timeout=4)
            if resp.status_code == 200:
                data = resp.json()
                online_version = data.get("version", APP_VERSION)
                apk_url = data.get("apk_url", "")
                changelog = data.get("changelog", "")
                
                # Compare versions (simple float comparison)
                if float(online_version) > float(APP_VERSION):
                    Clock.schedule_once(lambda dt: self.show_update_popup(online_version, apk_url, changelog), 1.0)
        except Exception as e:
            print("Auto-update check failed:", e)

    def show_update_popup(self, version, apk_url, changelog):
        content = BoxLayout(orientation='vertical', padding=10, spacing=10)
        content.add_widget(Label(text=f"새로운 버전 v{version}이 출시되었습니다!\n(현재 버전: v{APP_VERSION})", halign='center', color=(1, 1, 1, 1)))
        content.add_widget(Label(text=f"업데이트 내역:\n{changelog}", size_hint_y=0.4, color=(0.7, 0.7, 0.7, 1), halign='center'))
        
        btn_layout = BoxLayout(size_hint_y=0.3, spacing=10)
        btn_update = StyledButton(text="지금 업데이트")
        btn_close = Button(text="나중에")
        
        popup = Popup(title="앱 업데이트 알림", content=content, size_hint=(0.85, 0.55), auto_dismiss=False)
        
        def do_update(instance):
            popup.dismiss()
            webbrowser.open(apk_url)
            
        btn_update.bind(on_press=do_update)
        btn_close.bind(on_press=popup.dismiss)
        
        btn_layout.add_widget(btn_update)
        btn_layout.add_widget(btn_close)
        content.add_widget(btn_layout)
        
        popup.open()

    def sync_database(self, instance):
        self.status_label.text = "인터넷 동기화 진행 중..."
        self.status_label.color = (1, 0.7, 0.1, 1)
        threading.Thread(target=self._sync_thread_run, daemon=True).start()

    def _sync_thread_run(self):
        init_db()
        latest = get_latest_stored_draw()
        next_draw = latest + 1
        synced_count = 0
        
        while True:
            data = fetch_lotto_draw(next_draw)
            if data:
                save_draw_to_db(data["drwNo"], data["drwNoDate"], data["nums"], data["bonus"])
                latest = next_draw
                next_draw += 1
                synced_count += 1
                # UI feedback every 10 draws
                if synced_count % 10 == 0:
                    self._update_status(f"동기화 중... #{latest} 완료", (1, 0.7, 0.1, 1))
            else:
                break
                
        if synced_count > 0:
            self._update_status(f"동기화 완료! 최신 회차: #{latest} (+{synced_count}개 추가)", (0.3, 0.9, 0.3, 1))
        else:
            self._update_status(f"이미 최신 상태입니다. 최신 회차: #{latest}", (0.3, 0.9, 0.3, 1))

    def _update_status(self, text, color):
        Clock.schedule_once(lambda dt: self._set_status_ui(text, color), 0)

    def _set_status_ui(self, text, color):
        self.status_label.text = text
        self.status_label.color = color

    def generate_numbers(self, instance):
        app = App.get_running_app()
        sum_min = app.config_data.get('sum_min', 120)
        sum_max = app.config_data.get('sum_max', 160)
        ac_min = app.config_data.get('ac_min', 3)
        ac_max = app.config_data.get('ac_max', 5)
        odd_min = app.config_data.get('odd_min', 2) # i.e. 2:4, 3:3, 4:2
        odd_max = app.config_data.get('odd_max', 4)
        
        recent = get_recent_draws(1)
        prev_numbers = []
        if recent:
            prev_numbers = list(recent[0][2:8])
            
        valid_set = None
        for _ in range(5000):
            cand = sorted(random.sample(range(1, 46), 6))
            
            # Check sum
            s = sum(cand)
            if not (sum_min <= s <= sum_max):
                continue
                
            # Check AC value
            ac = calculate_ac(cand)
            if not (ac_min <= ac <= ac_max):
                continue
                
            # Check odd/even count
            odds = sum(1 for n in cand if n % 2 != 0)
            if not (odd_min <= odds <= odd_max):
                continue
                
            # Check consecutive
            consec = 0
            for i in range(len(cand)-1):
                if cand[i+1] - cand[i] == 1:
                    consec += 1
            if consec > 2:
                continue
                
            valid_set = cand
            break
            
        if valid_set:
            self.balls_layout.clear_widgets()
            for n in valid_set:
                self.balls_layout.add_widget(LottoBall(number=n))
                
            # Display metrics
            odds_cnt = sum(1 for n in valid_set if n % 2 != 0)
            evens_cnt = 6 - odds_cnt
            self.diag_info_label.text = f"총합: {sum(valid_set)}  |  AC값: {calculate_ac(valid_set)}  |  홀짝: {odds_cnt}:{evens_cnt}"
            
            # Query in DB
            history = get_recent_draws(1000) # Query past 1000 draws
            rank_counts = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
            matches = []
            for draw in history:
                drw_no, date, n1, n2, n3, n4, n5, n6, bonus = draw
                rank = check_winning_rank(valid_set, [n1, n2, n3, n4, n5, n6], bonus)
                if rank > 0:
                    rank_counts[rank] += 1
                    matches.append((drw_no, rank))
            
            # Add to list
            row_layout = BoxLayout(orientation='horizontal', size_hint_y=None, height=45, spacing=8)
            for n in valid_set:
                lbl = LottoBall(number=n)
                lbl.size = (35, 35)
                lbl.font_size = '14sp'
                row_layout.add_widget(lbl)
                
            res_str = ""
            if matches:
                highest_win = min(m[1] for m in matches)
                res_str = f" [역대 {highest_win}등 당첨이력 있음!]"
            else:
                res_str = " [역대 당첨이력 없음]"
                
            info_lbl = Label(text=res_str, color=(1, 0.8, 0, 1) if matches else (0.5, 0.5, 0.5, 1), font_size='12sp')
            row_layout.add_widget(info_lbl)
            self.results_layout.add_widget(row_layout)
            self.status_label.text = "새로운 밸런스 조합 번호가 성공적으로 생성되었습니다!"
            self.status_label.color = (0.3, 0.9, 0.3, 1)
        else:
            self.status_label.text = "조합을 찾는 데 실패했습니다. 필터 조정을 권장합니다."
            self.status_label.color = (0.9, 0.3, 0.3, 1)

    def go_to_stats(self, instance):
        self.manager.current = 'stats'

    def go_to_settings(self, instance):
        self.manager.current = 'settings'

    def go_to_qr(self, instance):
        self.manager.current = 'qr'

class StatsScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            Color(0.05, 0.07, 0.12, 1)
            Rectangle(pos=(0, 0), size=(Window.width, Window.height))
            
        layout = BoxLayout(orientation='vertical')
        
        header = HeaderWidget(title_text="📊 당첨 조회 및 이력")
        layout.add_widget(header)
        
        # Test custom combination lookup
        lookup_layout = BoxLayout(orientation='horizontal', size_hint_y=None, height=50, padding=[10, 5], spacing=10)
        self.in_numbers = TextInput(hint_text="번호 6개 입력 (예: 1 2 3 4 5 6)", multiline=False, size_hint_x=0.7)
        btn_lookup = StyledButton(text="과거 이력조회", size_hint_x=0.3)
        btn_lookup.bind(on_press=self.lookup_numbers)
        lookup_layout.add_widget(self.in_numbers)
        lookup_layout.add_widget(btn_lookup)
        layout.add_widget(lookup_layout)
        
        self.info_label = Label(text="역대 당첨 번호 목록 (최근 15회차)", size_hint_y=None, height=30, bold=True, color=(0.8, 0.8, 0.8, 1))
        layout.add_widget(self.info_label)
        
        self.scroll = ScrollView()
        self.list_layout = GridLayout(cols=1, spacing=10, size_hint_y=None, padding=[15, 10])
        self.list_layout.bind(minimum_height=self.list_layout.setter('height'))
        self.scroll.add_widget(self.list_layout)
        layout.add_widget(self.scroll)
        
        btn_back = StyledButton(text="◀ 메인 대시보드로 돌아가기", size_hint_y=None, height=50)
        btn_back.bind(on_press=self.go_back)
        layout.add_widget(btn_back)
        
        self.add_widget(layout)

    def lookup_numbers(self, instance):
        input_text = self.in_numbers.text.strip()
        try:
            nums = [int(x) for x in input_text.split()]
            if len(nums) != 6 or any(x < 1 or x > 45 for x in nums) or len(set(nums)) != 6:
                raise ValueError()
            nums = sorted(nums)
        except ValueError:
            self.show_error_popup("올바른 형식의 중복 없는 6개 숫자(1~45)를 입력하세요.")
            return

        # Perform analysis popup
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("SELECT drwNo, drwNoDate, num1, num2, num3, num4, num5, num6, bonus FROM lotto_history ORDER BY drwNo DESC")
        draws = cursor.fetchall()
        conn.close()
        
        matches = []
        rank_counts = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
        for d in draws:
            drw_no, date, n1, n2, n3, n4, n5, n6, bonus = d
            rank = check_winning_rank(nums, [n1, n2, n3, n4, n5, n6], bonus)
            if rank > 0:
                rank_counts[rank] += 1
                matches.append((drw_no, date, rank))
                
        # Show results modal popup
        content = BoxLayout(orientation='vertical', padding=10, spacing=10)
        content.add_widget(Label(text=f"입력 조합: {nums}\n(AC값: {calculate_ac(nums)} | 총합: {sum(nums)})", bold=True, halign='center'))
        
        scroll = ScrollView()
        scroll_layout = GridLayout(cols=1, spacing=5, size_hint_y=None)
        scroll_layout.bind(minimum_height=scroll_layout.setter('height'))
        
        if not matches:
            scroll_layout.add_widget(Label(text="역대 당첨 이력 중 5등 이상 당첨 이력이 없습니다.", color=(0.8, 0.4, 0.4, 1), size_hint_y=None, height=40))
        else:
            matches.sort(key=lambda x: (x[2], -x[0]))
            for drw_no, date, rank in matches[:30]:
                lbl = Label(text=f"#{drw_no}회차 ({date}): {rank}등 당첨!", size_hint_y=None, height=30, color=(1, 0.8, 0, 1) if rank==1 else (0.8, 0.8, 0.8, 1))
                scroll_layout.add_widget(lbl)
            if len(matches) > 30:
                scroll_layout.add_widget(Label(text=f"...외 {len(matches)-30}건의 당첨 기록이 더 있습니다.", size_hint_y=None, height=30, color=(0.5, 0.5, 0.5, 1)))
                
        scroll.add_widget(scroll_layout)
        content.add_widget(scroll)
        
        summary_txt = f"🏆 당첨 종합: 1등 {rank_counts[1]}회 | 2등 {rank_counts[2]}회 | 3등 {rank_counts[3]}회\n4등 {rank_counts[4]}회 | 5등 {rank_counts[5]}회"
        content.add_widget(Label(text=summary_txt, color=(0.3, 0.9, 0.3, 1), bold=True, size_hint_y=0.2))
        
        btn_close = StyledButton(text="닫기", size_hint_y=0.15)
        content.add_widget(btn_close)
        
        popup = Popup(title="과거 당첨 대조 결과", content=content, size_hint=(0.9, 0.85))
        btn_close.bind(on_press=popup.dismiss)
        popup.open()

    def show_error_popup(self, message):
        popup = Popup(title="입력 오류", content=Label(text=message, halign='center'), size_hint=(0.8, 0.3))
        popup.open()

    def on_enter(self, *args):
        self.list_layout.clear_widgets()
        draws = get_recent_draws(15)
        
        if not draws:
            self.list_layout.add_widget(Label(text="데이터베이스 기록이 없습니다.\n메인 화면에서 API DB 동기화를 수행하세요.", color=(0.8, 0.4, 0.4, 1), size_hint_y=None, height=60))
            return
            
        for d in draws:
            drw_no, date, n1, n2, n3, n4, n5, n6, bonus = d
            row = BoxLayout(orientation='vertical', size_hint_y=None, height=80, padding=[10, 5])
            
            title_lbl = Label(text=f"Draw #{drw_no} ({date})", size_hint_y=None, height=25, bold=True, color=(0.1, 0.8, 1, 1), halign='left')
            title_lbl.bind(size=title_lbl.setter('text_size'))
            row.add_widget(title_lbl)
            
            balls = BoxLayout(orientation='horizontal', spacing=8, size_hint_y=None, height=45)
            for n in [n1, n2, n3, n4, n5, n6]:
                b = LottoBall(number=n)
                b.size = (35, 35)
                b.font_size = '14sp'
                balls.add_widget(b)
                
            plus_lbl = Label(text="+", size_hint_x=None, width=15, bold=True, color=(0.6, 0.6, 0.6, 1))
            balls.add_widget(plus_lbl)
            
            b_bonus = LottoBall(number=bonus)
            b_bonus.size = (35, 35)
            b_bonus.font_size = '14sp'
            balls.add_widget(b_bonus)
            
            row.add_widget(balls)
            self.list_layout.add_widget(row)

    def go_back(self, instance):
        self.manager.current = 'home'

class SettingsScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            Color(0.05, 0.07, 0.12, 1)
            Rectangle(pos=(0, 0), size=(Window.width, Window.height))
            
        layout = BoxLayout(orientation='vertical')
        
        header = HeaderWidget(title_text="⚙️ 과학적 필터 튜닝")
        layout.add_widget(header)
        
        scroll = ScrollView()
        grid = GridLayout(cols=2, spacing=15, padding=20, size_hint_y=None)
        grid.bind(minimum_height=grid.setter('height'))
        
        grid.add_widget(Label(text="총합 범위 최소값:", color=(0.8, 0.8, 0.8, 1)))
        self.in_sum_min = TextInput(text="120", multiline=False, size_hint_y=None, height=35)
        grid.add_widget(self.in_sum_min)
        
        grid.add_widget(Label(text="총합 범위 최대값:", color=(0.8, 0.8, 0.8, 1)))
        self.in_sum_max = TextInput(text="160", multiline=False, size_hint_y=None, height=35)
        grid.add_widget(self.in_sum_max)
        
        grid.add_widget(Label(text="AC 복잡도 최소값:", color=(0.8, 0.8, 0.8, 1)))
        self.in_ac_min = TextInput(text="3", multiline=False, size_hint_y=None, height=35)
        grid.add_widget(self.in_ac_min)
        
        grid.add_widget(Label(text="AC 복잡도 최대값:", color=(0.8, 0.8, 0.8, 1)))
        self.in_ac_max = TextInput(text="5", multiline=False, size_hint_y=None, height=35)
        grid.add_widget(self.in_ac_max)
        
        grid.add_widget(Label(text="홀수 개수 최소값(2~4):", color=(0.8, 0.8, 0.8, 1)))
        self.in_odd_min = TextInput(text="2", multiline=False, size_hint_y=None, height=35)
        grid.add_widget(self.in_odd_min)
        
        grid.add_widget(Label(text="홀수 개수 최대값(2~4):", color=(0.8, 0.8, 0.8, 1)))
        self.in_odd_max = TextInput(text="4", multiline=False, size_hint_y=None, height=35)
        grid.add_widget(self.in_odd_max)
        
        scroll.add_widget(grid)
        layout.add_widget(scroll)
        
        btn_layout = BoxLayout(orientation='horizontal', size_hint_y=None, height=60, padding=10, spacing=10)
        btn_save = StyledButton(text="💾 필터 저장")
        btn_save.bind(on_press=self.save_settings)
        btn_back = StyledButton(text="◀ 취소")
        btn_back.bind(on_press=self.go_back)
        
        btn_layout.add_widget(btn_save)
        btn_layout.add_widget(btn_back)
        layout.add_widget(btn_layout)
        
        self.add_widget(layout)

    def save_settings(self, instance):
        app = App.get_running_app()
        try:
            app.config_data['sum_min'] = int(self.in_sum_min.text)
            app.config_data['sum_max'] = int(self.in_sum_max.text)
            app.config_data['ac_min'] = int(self.in_ac_min.text)
            app.config_data['ac_max'] = int(self.in_ac_max.text)
            app.config_data['odd_min'] = int(self.in_odd_min.text)
            app.config_data['odd_max'] = int(self.in_odd_max.text)
        except ValueError:
            pass
        self.go_back(None)

    def go_back(self, instance):
        self.manager.current = 'home'

class QRScanScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            Color(0.05, 0.07, 0.12, 1)
            Rectangle(pos=(0, 0), size=(Window.width, Window.height))
            
        layout = BoxLayout(orientation='vertical')
        
        header = HeaderWidget(title_text="📷 QR 당첨 결과 스캔")
        layout.add_widget(header)
        
        # QR Code manually inputting fallback
        input_layout = BoxLayout(orientation='vertical', size_hint_y=None, height=120, padding=[15, 10], spacing=8)
        input_layout.add_widget(Label(text="동행복권 QR 코드의 링크 주소를 직접 입력할 수 있습니다:", color=(0.8, 0.8, 0.8, 1), font_size='12sp', halign='left'))
        
        sub_input_layout = BoxLayout(orientation='horizontal', spacing=10)
        self.in_qr_url = TextInput(hint_text="http://m.dhlottery.co.kr/?v=...", multiline=False)
        btn_parse = StyledButton(text="확인", size_hint_x=0.25)
        btn_parse.bind(on_press=self.parse_pasted_url)
        sub_input_layout.add_widget(self.in_qr_url)
        sub_input_layout.add_widget(btn_parse)
        input_layout.add_widget(sub_input_layout)
        layout.add_widget(input_layout)
        
        # Scan action area
        scan_action_layout = BoxLayout(orientation='vertical', size_hint_y=None, height=100, padding=[20, 10], spacing=10)
        btn_scan = NeonButton(text="📷 카메라 QR 스캔 시작", font_size='18sp')
        btn_scan.bind(on_press=self.start_camera_scan)
        scan_action_layout.add_widget(btn_scan)
        layout.add_widget(scan_action_layout)
        
        # Results area
        self.qr_results_lbl = Label(text="QR 코드를 스캔하거나 링크를 입력해 주세요.", size_hint_y=None, height=30, bold=True, color=(0.6, 0.8, 1, 1))
        layout.add_widget(self.qr_results_lbl)
        
        self.results_scroll = ScrollView()
        self.results_layout = GridLayout(cols=1, spacing=10, size_hint_y=None, padding=[20, 10])
        self.results_layout.bind(minimum_height=self.results_layout.setter('height'))
        self.results_scroll.add_widget(self.results_layout)
        layout.add_widget(self.results_scroll)
        
        btn_back = StyledButton(text="◀ 메인 대시보드로 돌아가기", size_hint_y=None, height=50)
        btn_back.bind(on_press=self.go_back)
        layout.add_widget(btn_back)
        
        self.add_widget(layout)
        
        # Bind activity callback if on android
        if platform == 'android':
            try:
                from android import activity
                activity.bind(on_activity_result=self.on_android_activity_result)
            except Exception as e:
                print("Failed to bind android activity listener:", e)

    def parse_pasted_url(self, instance):
        url = self.in_qr_url.text.strip()
        if not url:
            return
        self.process_qr_data(url)

    def start_camera_scan(self, instance):
        if platform != 'android':
            self.qr_results_lbl.text = "카메라 스캔 기능은 안드로이드 기기에서 작동합니다."
            self.qr_results_lbl.color = (0.9, 0.3, 0.3, 1)
            # Pre-fill standard mock url for test on Windows
            self.in_qr_url.text = "http://m.dhlottery.co.kr/?v=0001q010203040506q070809101112"
            return
            
        try:
            from jnius import autoclass
            PythonActivity = autoclass('org.kivy.android.PythonActivity')
            activity = PythonActivity.mActivity
            Intent = autoclass('android.content.Intent')
            
            # Use ZXing SCAN action
            intent = Intent("com.google.zxing.client.android.SCAN")
            intent.putExtra("SCAN_MODE", "QR_CODE_MODE")
            activity.startActivityForResult(intent, 1001)
        except Exception as e:
            self.qr_results_lbl.text = "외부 바코드 스캐너가 없거나 카메라 권한이 없습니다."
            self.qr_results_lbl.color = (0.9, 0.3, 0.3, 1)
            print("Scan Intent trigger failed:", e)

    def on_android_activity_result(self, request_code, result_code, intent):
        if request_code == 1001:
            if result_code == -1: # RESULT_OK
                try:
                    scan_result = intent.getStringExtra("SCAN_RESULT")
                    if scan_result:
                        Clock.schedule_once(lambda dt: self.process_qr_data(scan_result), 0)
                except Exception as e:
                    print("Error retrieving scan result:", e)
            else:
                self.qr_results_lbl.text = "QR 스캔이 취소되었습니다."

    def process_qr_data(self, url):
        try:
            parsed = urllib.parse.urlparse(url)
            query = urllib.parse.parse_qs(parsed.query)
            v_val = query.get('v', [None])[0]
            if not v_val:
                self.qr_results_lbl.text = "올바르지 않은 QR 주소 포맷입니다."
                self.qr_results_lbl.color = (0.9, 0.3, 0.3, 1)
                return
                
            parts = v_val.split('q')
            drwNo = int(parts[0])
            games = []
            for part in parts[1:]:
                if len(part) == 12:
                    nums = [int(part[i:i+2]) for i in range(0, 12, 2)]
                    games.append(sorted(nums))
                    
            self.results_layout.clear_widgets()
            self.qr_results_lbl.text = f"회차 #{drwNo} 당첨 번호 대조 결과:"
            self.qr_results_lbl.color = (0.3, 0.9, 0.3, 1)
            
            # Lookup in database
            target_draw = get_draw_data(drwNo)
            if not target_draw:
                self.qr_results_lbl.text = f"회차 #{drwNo}의 당첨 정보가 DB에 없습니다. API 동기화를 먼저 해주세요."
                self.qr_results_lbl.color = (1, 0.7, 0.1, 1)
                
                for idx, game in enumerate(games):
                    row = BoxLayout(orientation='horizontal', size_hint_y=None, height=45, spacing=8)
                    for n in game:
                        b = LottoBall(number=n)
                        b.size = (30, 30)
                        b.font_size = '12sp'
                        row.add_widget(b)
                    row.add_widget(Label(text=f" 게임 {chr(65+idx)}: 대조대기"))
                    self.results_layout.add_widget(row)
            else:
                draw_nums = list(target_draw[:6])
                bonus = target_draw[6]
                
                # Show reference draw winning numbers
                ref_layout = BoxLayout(orientation='horizontal', size_hint_y=None, height=50, padding=[0, 5])
                ref_layout.add_widget(Label(text="[당첨번호]", color=(0.1, 0.8, 1, 1), bold=True))
                for n in draw_nums:
                    b = LottoBall(number=n)
                    b.size = (30, 30)
                    b.font_size = '12sp'
                    ref_layout.add_widget(b)
                ref_layout.add_widget(Label(text="+", size_hint_x=None, width=15))
                b_bonus = LottoBall(number=bonus)
                b_bonus.size = (30, 30)
                b_bonus.font_size = '12sp'
                ref_layout.add_widget(b_bonus)
                self.results_layout.add_widget(ref_layout)
                
                # Compare each game
                for idx, game in enumerate(games):
                    rank = check_winning_rank(game, draw_nums, bonus)
                    row = BoxLayout(orientation='horizontal', size_hint_y=None, height=45, spacing=8)
                    for n in game:
                        b = LottoBall(number=n)
                        b.size = (30, 30)
                        b.font_size = '12sp'
                        row.add_widget(b)
                        
                    rank_str = f"🏆 {rank}등 당첨!" if rank > 0 else "낙첨"
                    color = (1, 0.8, 0, 1) if rank > 0 else (0.5, 0.5, 0.5, 1)
                    res_lbl = Label(text=f"게임 {chr(65+idx)}: {rank_str}", color=color, bold=True)
                    row.add_widget(res_lbl)
                    self.results_layout.add_widget(row)
        except Exception as e:
            self.qr_results_lbl.text = "QR 파싱 중 오류가 발생했습니다."
            self.qr_results_lbl.color = (0.9, 0.3, 0.3, 1)
            print("QR parsing error:", e)

    def go_back(self, instance):
        self.manager.current = 'home'

class LottoApp(App):
    def build(self):
        self.title = "Lotto Antigravity"
        self.config_data = {
            'sum_min': 120,
            'sum_max': 160,
            'ac_min': 3,
            'ac_max': 5,
            'odd_min': 2,
            'odd_max': 4
        }
        init_db()
        
        # Insert initial test records so database is never empty
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("SELECT count(*) FROM lotto_history")
        if cursor.fetchone()[0] == 0:
            cursor.execute("INSERT OR REPLACE INTO lotto_history VALUES (1, '2026-08-01', 1, 2, 3, 4, 5, 6, 7)")
            cursor.execute("INSERT OR REPLACE INTO lotto_history VALUES (2, '2026-08-02', 10, 11, 12, 13, 14, 15, 16)")
            cursor.execute("INSERT OR REPLACE INTO lotto_history VALUES (3, '2026-08-03', 20, 21, 22, 23, 24, 25, 26)")
            conn.commit()
        conn.close()
        
        sm = ScreenManager()
        sm.add_widget(HomeScreen(name='home'))
        sm.add_widget(StatsScreen(name='stats'))
        sm.add_widget(SettingsScreen(name='settings'))
        sm.add_widget(QRScanScreen(name='qr'))
        return sm

if __name__ == '__main__':
    LottoApp().run()
