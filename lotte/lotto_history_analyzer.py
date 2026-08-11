import csv
import os
import urllib.parse

CSV_FILE = "lotto_history_sample.csv"

def calculate_ac(numbers):
    if len(numbers) != 6:
        return 0
    diffs = set()
    for i in range(len(numbers)):
        for j in range(i + 1, len(numbers)):
            diffs.add(abs(numbers[i] - numbers[j]))
    return len(diffs) - 5

def check_filters(numbers):
    # Calculate sum
    total_sum = sum(numbers)
    sum_ok = 120 <= total_sum <= 160
    
    # Calculate AC value
    ac = calculate_ac(numbers)
    ac_ok = 3 <= ac <= 5
    
    # Calculate odd/even ratio
    odds = sum(1 for n in numbers if n % 2 != 0)
    evens = 6 - odds
    odd_even_ok = odds in [2, 3, 4]
    
    return {
        "numbers": numbers,
        "sum": total_sum,
        "sum_ok": sum_ok,
        "ac": ac,
        "ac_ok": ac_ok,
        "odd_ratio": f"{odds}:{evens}",
        "odd_even_ok": odd_even_ok,
        "all_pass": sum_ok and ac_ok and odd_even_ok
    }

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

def load_history():
    history = []
    if not os.path.exists(CSV_FILE):
        print(f"Error: {CSV_FILE} file not found!")
        return history
        
    with open(CSV_FILE, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            history.append({
                "drwNo": int(row["drwNo"]),
                "drwNoDate": row["drwNoDate"],
                "nums": [int(row["num1"]), int(row["num2"]), int(row["num3"]), int(row["num4"]), int(row["num5"]), int(row["num6"])],
                "bonus": int(row["bonus"])
            })
    return history

def analyze_combination(user_nums, history):
    # Check filters
    diag = check_filters(user_nums)
    
    print("\n--- 📊 통계적 밸런스 진단 결과 ---")
    print(f"선택된 번호: {user_nums}")
    print(f"1. 번호 총합: {diag['sum']} [{'통과 (PASS)' if diag['sum_ok'] else '탈락 (FAIL)'}] (기준: 120 ~ 160)")
    print(f"2. AC 값 (복잡도): {diag['ac']} [{'통과 (PASS)' if diag['ac_ok'] else '탈락 (FAIL)'}] (기준: 3 ~ 5)")
    print(f"3. 홀짝 비율: {diag['odd_ratio']} [{'통과 (PASS)' if diag['odd_even_ok'] else '탈락 (FAIL)'}] (기준: 2:4, 3:3, 4:2)")
    
    if diag['all_pass']:
        print("💡 결과: 이 조합은 통계적으로 완벽한 과학적 밸런스를 갖춘 조합입니다!")
    else:
        print("⚠️ 결과: 일부 밸런스 필터를 통과하지 못했습니다. 조합 조율을 권장합니다.")
        
    print("\n--- 🔍 역대 당첨 데이터베이스 대조 ---")
    matches_found = []
    rank_counts = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    
    for draw in history:
        rank = check_winning_rank(user_nums, draw["nums"], draw["bonus"])
        if rank > 0:
            rank_counts[rank] += 1
            matches_found.append({
                "drwNo": draw["drwNo"],
                "drwNoDate": draw["drwNoDate"],
                "rank": rank,
                "matching_count": 6 if rank == 1 else (5 if rank in [2, 3] else (4 if rank == 4 else 3))
            })
            
    if not matches_found:
        print("역대 당첨 이력 중 5등(3개 일치) 이상 당첨된 회차가 없습니다.")
    else:
        # Sort by rank ascending, then draw no descending
        matches_found.sort(key=lambda x: (x["rank"], -x["drwNo"]))
        print(f"총 {len(matches_found)}개의 회차에서 당첨 이력이 발견되었습니다:")
        for m in matches_found[:15]:  # Show top 15 matches
            rank_name = f"{m['rank']}등"
            print(f" - 회차 #{m['drwNo']} ({m['drwNoDate']}): {rank_name} 당첨! (일치 개수: {m['matching_count']}개)")
        if len(matches_found) > 15:
            print(f" ...외 {len(matches_found) - 15}건의 당첨 기록이 더 존재합니다.")
            
    print("\n--- 🏆 당첨 결과 종합 리포트 ---")
    for r in range(1, 6):
        print(f" - {r}등 당첨 횟수: {rank_counts[r]}회")

def parse_qr_url(url):
    try:
        parsed = urllib.parse.urlparse(url)
        query = urllib.parse.parse_qs(parsed.query)
        v_val = query.get('v', [None])[0]
        if not v_val:
            return None
        
        parts = v_val.split('q')
        drwNo = int(parts[0])
        games = []
        for part in parts[1:]:
            if len(part) == 12:
                nums = [int(part[i:i+2]) for i in range(0, 12, 2)]
                games.append(sorted(nums))
        return {
            "drwNo": drwNo,
            "games": games
        }
    except Exception as e:
        print("QR URL 파싱 중 오류 발생:", e)
        return None

def run_menu():
    import random
    history = load_history()
    if not history:
        print("주의: 로딩된 당첨 데이터가 없어 대조 작업이 불가능합니다.")
        
    while True:
        print("\n==========================================")
        print("🛸 Lotto Antigravity History Analyzer (CLI)")
        print("==========================================")
        print("1. 🎯 균형 잡힌 번호 자동 생성 및 역대 이력 대조")
        print("2. ✍️ 번호 수동 입력 및 필터 진단/역대 당첨 이력 추적")
        print("3. 🔗 QR 코드 URL 파싱 및 당첨 결과 조회")
        print("4. ❌ 종료")
        print("==========================================")
        choice = input("원하는 메뉴 번호를 입력하세요: ").strip()
        
        if choice == "1":
            print("\n통계적 밸런스 필터를 충족하는 조합을 생성 중입니다...")
            attempts = 0
            while True:
                attempts += 1
                cand = sorted(random.sample(range(1, 46), 6))
                diag = check_filters(cand)
                if diag["all_pass"]:
                    print(f"생성 완료! (시도 횟수: {attempts}회)")
                    analyze_combination(cand, history)
                    break
                if attempts > 10000:
                    print("필터를 충족하는 조합을 찾는 데 실패했습니다. 범위를 완화해 주세요.")
                    break
                    
        elif choice == "2":
            user_input = input("\n공백(띄어쓰기)으로 구분된 6개 로또 번호를 입력하세요 (예: 1 2 3 4 5 6): ").strip()
            try:
                nums = [int(x) for x in user_input.split()]
                if len(nums) != 6:
                    print("오류: 반드시 6개의 숫자를 입력해야 합니다.")
                    continue
                if any(x < 1 or x > 45 for x in nums):
                    print("오류: 번호는 1부터 45 사이의 숫자여야 합니다.")
                    continue
                if len(set(nums)) != 6:
                    print("오류: 중복된 번호가 포함되어 있습니다.")
                    continue
                analyze_combination(sorted(nums), history)
            except ValueError:
                print("오류: 올바른 형식의 숫자를 입력해 주세요.")
                
        elif choice == "3":
            url_input = input("\n동행복권 QR 코드 URL을 입력하세요 (예: http://m.dhlottery.co.kr/?v=0001q010203040506): ").strip()
            qr_data = parse_qr_url(url_input)
            if not qr_data:
                print("오류: 올바르지 않은 동행복권 QR 포맷이거나 파싱할 수 없습니다.")
                continue
                
            drwNo = qr_data["drwNo"]
            print(f"\n--- 🏷️ QR 코드 분석 완료 (회차: #{drwNo}) ---")
            
            # Find the draw in database
            target_draw = None
            for draw in history:
                if draw["drwNo"] == drwNo:
                    target_draw = draw
                    break
                    
            if not target_draw:
                print(f"⚠️ 경고: 데이터베이스에 #{drwNo} 회차 당첨 정보가 없습니다.")
                print("QR로 파싱된 번호 목록:")
                for idx, game in enumerate(qr_data["games"]):
                    print(f" 게임 {chr(65+idx)}: {game}")
            else:
                print(f"회차 #{drwNo} 당첨 번호: {target_draw['nums']} + 보너스: {target_draw['bonus']}")
                print("\n[게임별 당첨 결과]")
                for idx, game in enumerate(qr_data["games"]):
                    rank = check_winning_rank(game, target_draw["nums"], target_draw["bonus"])
                    rank_str = f"🏆 {rank}등 당첨!" if rank > 0 else "낙첨"
                    match_count = 6 if rank == 1 else (5 if rank in [2, 3] else (4 if rank == 4 else (3 if rank == 5 else 0)))
                    match_detail = f"({match_count}개 일치"
                    if rank == 2:
                        match_detail += " + 보너스 일치"
                    match_detail += ")" if match_count > 0 else ""
                    print(f" 게임 {chr(65+idx)} {game} -> {rank_str} {match_detail}")
                    
        elif choice == "4":
            print("\n프로그램을 종료합니다. 감사합니다!")
            break
        else:
            print("\n오류: 잘못된 입력입니다. 1~4 사이의 번호를 입력해 주세요.")

if __name__ == "__main__":
    run_menu()
