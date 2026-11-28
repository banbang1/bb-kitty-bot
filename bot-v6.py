import json
import random
import re
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
import uuid

# ==========================================
# Bot Configuration
# ==========================================
BOT_TOKEN = "9088373674:AAFjWcMBm2J0hYReAm4Rebv9fWeG1cymVl0"
API_URL = f"https://api.telegram.org/bot{BOT_TOKEN}/"
DB_NAME = "zhost_bot.db"

# Global State
user_cards = {}
user_states = {}


# ==========================================
# Database Helpers
# ==========================================
def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(
        """CREATE TABLE IF NOT EXISTS users
           (user_id INTEGER PRIMARY KEY, phone TEXT, token TEXT)"""
    )
    conn.commit()
    conn.close()


def get_user(user_id):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT phone, token FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    conn.close()
    return row


def save_user(user_id, phone, token):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute(
        "INSERT OR REPLACE INTO users (user_id, phone, token) VALUES (?, ?, ?)",
        (user_id, phone, token),
    )
    conn.commit()
    conn.close()


def logout_user(user_id):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("DELETE FROM users WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()


# ==========================================
# Telegram API Helpers
# ==========================================
def make_request(method, data=None):
    url = API_URL + method
    try:
        if data:
            data = urllib.parse.urlencode(data).encode("utf-8")
        req = urllib.request.Request(url, data=data)
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except Exception as e:
        print(f"TG Error: {e}")
        return None


def send_message(chat_id, text, reply_markup=None):
    data = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if reply_markup:
        data["reply_markup"] = json.dumps(reply_markup)
    return make_request("sendMessage", data)


def edit_message(chat_id, message_id, text, reply_markup=None):
    data = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": "HTML",
    }
    if reply_markup:
        data["reply_markup"] = json.dumps(reply_markup)
    try:
        return make_request("editMessageText", data)
    except Exception:
        return None


def delete_message(chat_id, message_id):
    make_request("deleteMessage", {"chat_id": chat_id, "message_id": message_id})


def answer_callback(callback_id, text=None):
    data = {"callback_query_id": callback_id}
    if text:
        data["text"] = text
    make_request("answerCallbackQuery", data)


def update_card(chat_id, text, reply_markup=None, message_id=None):
    if message_id is None:
        message_id = user_cards.get(chat_id)

    if message_id:
        result = edit_message(chat_id, message_id, text, reply_markup)
        if result and result.get("ok"):
            user_cards[chat_id] = message_id
            return message_id

    result = send_message(chat_id, text, reply_markup)
    if result and result.get("ok"):
        new_id = result["result"]["message_id"]
        user_cards[chat_id] = new_id
        return new_id
    return None


# ==========================================
# MyTel APIs
# ==========================================
def get_otp(phone):
    url = f"https://apis.mytel.com.mm/myid/authen/v1.0/login/method/otp/get-otp?phoneNumber={phone}"
    req = urllib.request.Request(
        url, headers={"accept-language": "my", "user-agent": "okhttp/4.12.0"}
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            return json.loads(res.read().decode("utf-8"))
    except Exception:
        return {"errorCode": 500, "message": "Network Error"}


def validate_otp(phone, otp):
    url = "https://apis.mytel.com.mm/myid/authen/v1.0/login/method/otp/validate-otp"
    body = json.dumps(
        {
            "appVersion": "1.0.0",
            "buildVersionApp": "300",
            "deviceId": "48fb6af05fad838",
            "imei": "48fb6af05fad838",
            "os": "ANDROID Redmi Redmi K30 5G",
            "osApp": "ANDROID",
            "password": otp,
            "phoneNumber": phone,
            "version": "12",
        }
    ).encode("utf-8")

    headers = {
        "content-type": "application/json; charset=UTF-8",
        "accept-language": "en",
        "user-agent": "okhttp/4.12.0",
    }
    req = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            return json.loads(res.read().decode("utf-8"))
    except Exception as e:
        return {"errorCode": 500, "message": str(e)}


def get_customer_name(token):
    url = "https://apis.mytel.com.mm/cpm/v1.0/api/customer"
    headers = {"Authorization": f"Bearer {token}", "user-agent": "okhttp/4.12.0"}
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            data = json.loads(res.read().decode("utf-8"))
            name = None
            if isinstance(data, dict):
                if data.get("result"):
                    name = data["result"].get("fullName") or data["result"].get("name")
                if not name and data.get("data"):
                    name = data["data"].get("fullName") or data["data"].get("name")
                if not name:
                    name = data.get("fullName") or data.get("name")
            return name if name else "MyTel User"
    except Exception:
        return "MyTel User"


def get_balance(phone, token):
    msisdn = "+95" + phone[1:]
    isdn = "%2B95" + phone[1:]
    balance_data = {
        "main": "0",
        "data": "0",
        "voice": "0",
        "points": "0",
        "rank": "Member",
    }

    url = f"https://apis.mytel.com.mm/account-detail/api/v1.2/individual/account-main?isdn={isdn}&language=en"
    headers = {
        "Authorization": f"Bearer {token}",
        "device_id": "48fb6af05fad838",
        "client_type": "1",
        "local_code": "95",
        "msisdn": msisdn,
        "version": "2.0.16",
        "revision": "300",
        "language_code": "en",
        "country_code": "MM",
        "user-agent": "okhttp/4.12.0",
    }
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            data = json.loads(res.read().decode("utf-8"))
            if data.get("errorCode") == 0:
                for acc in data.get("result", []):
                    if acc.get("msisdn") == phone:
                        bal = acc["mainBalance"]
                        balance_data["main"] = bal["main"]["amount"]
                        balance_data["data"] = bal["data"]["amount"]
                        balance_data["voice"] = bal["voice"]["amount"]
                        break
    except Exception:
        pass

    url = "https://apis.mytel.com.mm/csm/v1.0/api/loyalty"
    headers = {
        "device_id": "48fb6af05fad838",
        "country_code": "VN",
        "language_code": "en",
        "client_type": "1",
        "version": "1.0.96",
        "revision": "227",
        "msisdn": msisdn,
        "user_id": "0",
        "Authorization": f"Bearer {token}",
        "local_code": "95",
        "User-Agent": "Dalvik/2.1.0 (Linux; U; Android 7.1.2; Pixel 4 Build/RQ3A.211001.001)",
    }
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            data = json.loads(res.read().decode("utf-8"))
            if data.get("errorCode") == 0:
                result = data.get("result", {})
                balance_data["rank"] = result.get("name", "Member")
                for item in result.get("balances", []):
                    if item.get("loyaltyBalanceCode") == "TELCO_EXCHANGEABLE_POINTS":
                        balance_data["points"] = item.get("balance", 0)
                        break
    except Exception:
        pass

    return balance_data


# ==========================================
# Kitty Fall APIs
# ==========================================
def get_kittyfall_web_session(phone, token):
    url = "https://kittyfall.com.mm/?mcuid=android-app&mcapp=myid"
    headers = {
        "accept": "text/html,application/xhtml+xml",
        "phone-number": phone,
        "access-token": token,
        "user-agent": "ZenoMyID-KittyFall/1.0",
    }
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            html = res.read().decode("utf-8")
            cookie = res.headers.get("Set-Cookie", "")
            return {"html": html, "cookie": cookie}
    except Exception as e:
        print(f"Web Session Error: {e}")
        return None


def get_kittyfall_turns(phone, token):
    session = get_kittyfall_web_session(phone, token)
    if not session:
        return "0"
    turns_match = re.search(r"data-play-total-turn[^>]*>\s*([^<]+)<", session["html"])
    return turns_match.group(1).strip() if turns_match else "0"


def parse_buy_turn_packages(html):
    pattern = re.compile(
        r"<button\b(?=[^>]*\bdata-select-buy-turn-package\b)([^>]*)>([\s\S]*?)</button>",
        re.IGNORECASE,
    )
    matches = pattern.findall(html)
    packages = []
    for attrs, content in matches:
        product_name_match = re.search(
            r'data-product-name=["\']([^"\']+)["\']', attrs
        )
        turn_count_match = re.search(r'data-turn-count=["\'](\d+)["\']', attrs)
        turn_fee_match = re.search(r'data-turn-fee=["\']([\d.,]+)["\']', attrs)
        title_match = re.search(r"<strong[^>]*>([\s\S]*?)</strong>", content)
        price_match = re.search(r"<b[^>]*>([\s\S]*?)</b>", content)

        if product_name_match and turn_count_match and turn_fee_match:
            packages.append(
                {
                    "product_name": product_name_match.group(1),
                    "turns": turn_count_match.group(1),
                    "fee": turn_fee_match.group(1),
                    "title": title_match.group(1)
                    if title_match
                    else f"{turn_count_match.group(1)} Turns",
                    "price_label": price_match.group(1)
                    if price_match
                    else f"{turn_fee_match.group(1)} Ks",
                }
            )
    return packages


def do_buy_turn(phone, token, cookie, product_name):
    url = "https://kittyfall.com.mm/Home/BuyTurnQAction"
    body = urllib.parse.urlencode({"productName": product_name}).encode("utf-8")
    headers = {
        "accept": "*/*",
        "origin": "https://kittyfall.com.mm",
        "referer": "https://kittyfall.com.mm/?mcuid=android-app&mcapp=myid",
        "x-requested-with": "XMLHttpRequest",
        "user-agent": "ZenoMyID-KittyFall/1.0",
        "content-type": "application/x-www-form-urlencoded; charset=UTF-8",
    }
    if cookie:
        headers["cookie"] = cookie
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            return json.loads(res.read().decode("utf-8"))
    except Exception as e:
        return {"errorCode": -1, "message": str(e)}


def get_leaderboard(phone, token, cookie):
    url = "https://kittyfall.com.mm/Leaderboard?pageNumber=1"
    headers = {
        "accept": "text/html,application/xhtml+xml",
        "lang": "mu",
        "phone-number": phone,
        "access-token": token,
        "referer": "https://kittyfall.com.mm/?mcuid=android-app&mcapp=myid",
        "user-agent": "ZenoMyID-KittyFall/1.0",
    }
    if cookie:
        headers["cookie"] = cookie
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            html = res.read().decode("utf-8")
            row_pattern = re.compile(
                r'data-rank-row=["\'](\d+)["\'][\s\S]*?class=["\']leaderboard-phone["\']>\s*([^<]+?)\s*</span>[\s\S]*?<b>\s*([^<]+?)\s*</b>',
                re.IGNORECASE,
            )
            rows = row_pattern.findall(html)
            my_rank_pattern = re.compile(
                r"leaderboard-my-badge[\s\S]*?<b>\s*([^<]+?)\s*</b>\s*</div>\s*<span>\s*([^<]+?)\s*</span>\s*<strong>[\s\S]*?<b>\s*([^<]+?)\s*</b>",
                re.IGNORECASE,
            )
            my_rank = my_rank_pattern.search(html)
            return {"rows": rows, "my_rank": my_rank.groups() if my_rank else None}
    except Exception:
        return None


# ==========================================
# Game Play Logic
# ==========================================
def play_kittyfall_game(chat_id, phone, token, mode, games_count):
    card_id = user_cards.get(chat_id)
    if not card_id:
        return

    msisdn = "95" + phone[1:]
    total_score_all = 0
    total_point_all = 0

    for game_no in range(1, games_count + 1):
        trans_id = uuid.uuid4().hex

        url = "https://kittyfall.com.mm/Game/StartSession"
        body = json.dumps(
            {
                "msisdn": msisdn,
                "token": token,
                "transId": trans_id,
                "gameType": mode,
                "level": 1,
                "score": 0,
                "gameOver": 0,
            }
        ).encode("utf-8")
        headers = {
            "user-agent": "ZenoMyID-KittyFall/1.0",
            "accept": "*/*",
            "content-type": "application/json",
            "origin": "https://kittyfall.com.mm",
            "referer": "https://kittyfall.com.mm/Play",
            "phone-number": phone,
            "access-token": token,
        }

        try:
            req = urllib.request.Request(url, data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=15) as res:
                start_data = json.loads(res.read().decode("utf-8"))
                if not start_data.get("success"):
                    err_msg = start_data.get("message", "Unknown Error")
                    edit_message(
                        chat_id,
                        card_id,
                        f"❌ ဂိမ်းစတင်၍ မရပါ။ (ပွဲ {game_no}/{games_count})\n\n<b>အကြောင်းရင်း:</b> {err_msg}",
                        {
                            "inline_keyboard": [
                                [{"text": "🔙 Back", "callback_data": "back_to_main"}]
                            ]
                        },
                    )
                    break
        except Exception as e:
            edit_message(
                chat_id,
                card_id,
                f"❌ ချိတ်ဆက်မှု မအောင်မြင်ပါ: {str(e)}",
                {
                    "inline_keyboard": [
                        [{"text": "🔙 Back", "callback_data": "back_to_main"}]
                    ]
                },
            )
            break

        max_level = start_data.get("max_level", 50)
        game_score = 0
        game_point = 0
        # Slower pacing: 1.5s per level (~75s per 50-level game)
        delay_per_level = 1.5

        for level in range(1, max_level + 1):
            if level % 10 == 0 or level == max_level:
                edit_message(
                    chat_id,
                    card_id,
                    f"🐱 <b>ပွဲ {game_no}/{games_count} ကစားနေသည်</b>\n"
                    f"Mode: {mode.capitalize()}\n\n"
                    f"⏳ Level {level}/{max_level}...\n"
                    f"🏆 ဒီပွဲ Score: {game_score} | ⭐ Points: {game_point}",
                )

            time.sleep(delay_per_level)

            save_url = "https://kittyfall.com.mm/Game/SaveLevelResult"
            save_body = json.dumps(
                {
                    "token": token,
                    "msisdn": msisdn,
                    "transId": trans_id,
                    "level": level,
                    "score": 0,
                    "gameType": mode,
                    "gameOver": 0,
                }
            ).encode("utf-8")
            save_headers = headers.copy()
            save_headers["referer"] = "https://kittyfall.com.mm/catpuzzle/index.html"

            try:
                save_req = urllib.request.Request(
                    save_url, data=save_body, headers=save_headers, method="POST"
                )
                with urllib.request.urlopen(save_req, timeout=15) as res:
                    res_data = json.loads(res.read().decode("utf-8"))
                    if not res_data.get("success"):
                        edit_message(
                            chat_id,
                            card_id,
                            f"⚠️ ပွဲ {game_no} ရဲ့ Level {level} မှာ ရပ်သွားပါပြီ။",
                            {
                                "inline_keyboard": [
                                    [
                                        {
                                            "text": "🔙 Back",
                                            "callback_data": "back_to_main",
                                        }
                                    ]
                                ]
                            },
                        )
                        return

                    game_score += int(res_data.get("score", 0))
                    game_point += float(res_data.get("point", 0))
            except Exception as e:
                print(f"SaveLevelResult Error (Game {game_no}, Level {level}): {e}")
                saved_ok = False
                for attempt in range(1, 4):
                    time.sleep(2.0 * attempt)
                    try:
                        retry_req = urllib.request.Request(
                            save_url, data=save_body, headers=save_headers, method="POST"
                        )
                        with urllib.request.urlopen(retry_req, timeout=25) as res:
                            res_data = json.loads(res.read().decode("utf-8"))
                            if not res_data.get("success"):
                                edit_message(
                                    chat_id,
                                    card_id,
                                    f"⚠️ ပွဲ {game_no} ရဲ့ Level {level} မှာ ရပ်သွားပါပြီ။",
                                    {
                                        "inline_keyboard": [
                                            [
                                                {
                                                    "text": "🔙 Back",
                                                    "callback_data": "back_to_main",
                                                }
                                            ]
                                        ]
                                    },
                                )
                                return

                            game_score += int(res_data.get("score", 0))
                            game_point += float(res_data.get("point", 0))
                            saved_ok = True
                            break
                    except Exception as retry_err:
                        print(f"Retry {attempt} failed (Game {game_no}, Level {level}): {retry_err}")

                if not saved_ok:
                    edit_message(
                        chat_id,
                        card_id,
                        f"❌ ဆက်သွယ်မှု ပြတ်တောက်သွားပါပြီ။ (ပွဲ {game_no} / Level {level})",
                        {
                            "inline_keyboard": [
                                [{"text": "🔙 Back", "callback_data": "back_to_main"}]
                            ]
                        },
                    )
                    return

        total_score_all += game_score
        total_point_all += game_point

    finish_text = (
        f"🎉 <b>Kitty Fall အကုန်ပြီးဆုံးပါပြီ</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"🎮 ကစားခဲ့သည့်ပွဲ: {games_count} ပွဲ\n"
        f"🏆 Total Score: {total_score_all}\n"
        f"⭐ Total Points: {total_point_all}\n"
        f"━━━━━━━━━━━━━━━━━━"
    )
    edit_message(
        chat_id,
        card_id,
        finish_text,
        {
            "inline_keyboard": [
                [{"text": "🔙 Back to Main", "callback_data": "back_to_main"}]
            ]
        },
    )


# ==========================================
# Dashboard & Menu Handlers
# ==========================================
def build_dashboard(chat_id, message_id):
    user = get_user(chat_id)
    if not user or not user[1]:
        keyboard = [[{"text": "🔑 Login with MyTel", "callback_data": "login_start"}]]
        text = "👋 Welcome to BB MyID Bot!\nPlease login to continue."
        update_card(chat_id, text, {"inline_keyboard": keyboard}, message_id=message_id)
        return

    phone, token = user
    name = get_customer_name(token)
    turns = get_kittyfall_turns(phone, token)
    bal_info = get_balance(phone, token)

    text = (
        f"🏠 <b>BB MyID Dashboard</b>\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>Name:</b> {name}\n"
        f"📱 <b>Phone:</b> {phone}\n"
        f"🎟️ <b>Kitty Turns:</b> {turns}\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"💵 <b>Main Balance:</b> {bal_info.get('main', '0')} Ks\n"
        f"🌐 <b>Data:</b> {bal_info.get('data', '0')} MB\n"
        f"📞 <b>Voice:</b> {bal_info.get('voice', '0')} Min\n"
        f"⭐ <b>Points:</b> {bal_info.get('points', '0')} ({bal_info.get('rank', 'Member')})\n"
        f"━━━━━━━━━━━━━━━━━━"
    )

    keyboard = [
        [{"text": "🐱 Play Kitty Fall", "callback_data": "play_kitty_menu"}],
        [
            {"text": "🎟️ Buy Turns", "callback_data": "menu_buy_turn"},
            {"text": "🏆 Leaderboard", "callback_data": "menu_leaderboard"},
        ],
        [{"text": "🔄 Refresh Dashboard", "callback_data": "back_to_main"}],
        [{"text": "🚪 Logout", "callback_data": "menu_logout"}],
    ]

    update_card(chat_id, text, {"inline_keyboard": keyboard}, message_id=message_id)


def show_main_menu(chat_id, message_id=None):
    if message_id is None:
        message_id = user_cards.get(chat_id)
    threading.Thread(target=build_dashboard, args=(chat_id, message_id)).start()


def handle_message(chat_id, text):
    state = user_states.get(chat_id, {})

    if state.get("step") == "PHONE":
        if len(text) == 11 and text.startswith("09"):
            user_states[chat_id]["phone"] = text

            def fetch_otp():
                res = get_otp(text)
                if res.get("errorCode") == 200:
                    user_states[chat_id]["step"] = "OTP"
                    update_card(chat_id, "✅ OTP ပို့ပြီးပါပြီ။ 6 လုံး ထည့်ပါ။")
                else:
                    update_card(
                        chat_id,
                        f"❌ Error: {res.get('message')}\n\nထပ်ကြိုးစားရန် ဖုန်းနံပါတ် ပြန်ပို့ပါ။",
                    )

            threading.Thread(target=fetch_otp).start()
        else:
            update_card(
                chat_id, "❌ ဖုန်းနံပါတ် မှားနေပါသည်။ 09xxxxxxxxx ပုံစံ ပြန်ပို့ပါ။"
            )
        return

    if state.get("step") == "OTP":
        if len(text) == 6:
            phone = state.get("phone")

            def verify():
                res = validate_otp(phone, text)
                if res.get("errorCode") == 200:
                    access_token = res["result"]["access_token"]
                    save_user(chat_id, phone, access_token)
                    user_states.pop(chat_id, None)
                    show_main_menu(chat_id)
                else:
                    update_card(
                        chat_id, f"❌ OTP မှားနေပါသည်: {res.get('message')}\n\nပြန်ထည့်ပါ။"
                    )

            threading.Thread(target=verify).start()
        else:
            update_card(chat_id, "❌ OTP ဂဏန်း 6 လုံး ထည့်ပါ။")


def handle_callback(chat_id, message_id, callback_id, data_str):
    answer_callback(callback_id)

    if data_str == "back_to_main":
        user_states.pop(chat_id, None)
        show_main_menu(chat_id, message_id)

    elif data_str == "login_start":
        user_states[chat_id] = {"step": "PHONE"}
        update_card(
            chat_id,
            "📱 <b>MyTel Login</b>\n\nကျေးဇူးပြု၍ MyTel ဖုန်းနံပါတ် (09xxxxxxxxx) ထည့်ပါ။",
            {"inline_keyboard": [[{"text": "❌ Cancel", "callback_data": "back_to_main"}]]},
            message_id=message_id,
        )

    elif data_str == "menu_logout":
        logout_user(chat_id)
        user_states.pop(chat_id, None)
        show_main_menu(chat_id, message_id)

    elif data_str == "play_kitty_menu":
        keyboard = [
            [{"text": "🎮 Normal Mode (1 Game)", "callback_data": "play_normal_1"}],
            [{"text": "🔥 Normal Mode (5 Games)", "callback_data": "play_normal_5"}],
            [{"text": "🍃 Easy Mode (1 Game)", "callback_data": "play_easy_1"}],
            [{"text": "⚡ Easy Mode (5 Games)", "callback_data": "play_easy_5"}],
            [{"text": "💀 Hard Mode (1 Game)", "callback_data": "play_hard_1"}],
            [{"text": "☠️ Hard Mode (5 Games)", "callback_data": "play_hard_5"}],
            [{"text": "🔙 Back", "callback_data": "back_to_main"}],
        ]
        update_card(
            chat_id,
            "🐱 <b>Kitty Fall Mode ရွေးချယ်ပါ</b>",
            {"inline_keyboard": keyboard},
            message_id=message_id,
        )

    elif data_str.startswith("play_"):
        user = get_user(chat_id)
        if not user:
            show_main_menu(chat_id, message_id)
            return
        parts = data_str.split("_")
        mode = parts[1] if len(parts) > 1 else "normal"
        games_count = int(parts[2]) if len(parts) > 2 else 1
        phone, token = user
        threading.Thread(
            target=play_kittyfall_game, args=(chat_id, phone, token, mode, games_count)
        ).start()

    elif data_str == "menu_buy_turn":
        user = get_user(chat_id)
        if not user:
            show_main_menu(chat_id, message_id)
            return
        phone, token = user

        def load_packages():
            session = get_kittyfall_web_session(phone, token)
            if not session:
                update_card(
                    chat_id,
                    "❌ Package များ ရယူ၍ မရပါ။",
                    {
                        "inline_keyboard": [
                            [{"text": "🔙 Back", "callback_data": "back_to_main"}]
                        ]
                    },
                    message_id=message_id,
                )
                return

            packages = parse_buy_turn_packages(session["html"])
            if not packages:
                update_card(
                    chat_id,
                    "⚠️ ဝယ်ယူနိုင်သော Package မတွေ့ပါ။",
                    {
                        "inline_keyboard": [
                            [{"text": "🔙 Back", "callback_data": "back_to_main"}]
                        ]
                    },
                    message_id=message_id,
                )
                return

            keyboard = []
            for pkg in packages:
                keyboard.append(
                    [
                        {
                            "text": f"🎟️ {pkg['title']} - {pkg['price_label']}",
                            "callback_data": f"buy_pkg_{pkg['product_name']}",
                        }
                    ]
                )
            keyboard.append([{"text": "🔙 Back", "callback_data": "back_to_main"}])
            update_card(
                chat_id,
                "🎟️ <b>Buy Kitty Fall Turns</b>\nဝယ်ယူလိုသော Package ကို ရွေးပါ။",
                {"inline_keyboard": keyboard},
                message_id=message_id,
            )

        threading.Thread(target=load_packages).start()

    elif data_str.startswith("buy_pkg_"):
        user = get_user(chat_id)
        if not user:
            show_main_menu(chat_id, message_id)
            return
        phone, token = user
        product_name = data_str.replace("buy_pkg_", "", 1)

        def purchase():
            session = get_kittyfall_web_session(phone, token)
            cookie = session["cookie"] if session else ""
            res = do_buy_turn(phone, token, cookie, product_name)
            msg = res.get("message", "လုပ်ဆောင်မှု ပြီးဆုံးပါပြီ။")
            update_card(
                chat_id,
                f"🎟️ <b>Buy Turn Result</b>\n\n{msg}",
                {
                    "inline_keyboard": [
                        [{"text": "🔙 Back", "callback_data": "back_to_main"}]
                    ]
                },
                message_id=message_id,
            )

        threading.Thread(target=purchase).start()

    elif data_str == "menu_leaderboard":
        user = get_user(chat_id)
        if not user:
            show_main_menu(chat_id, message_id)
            return
        phone, token = user

        def load_lb():
            session = get_kittyfall_web_session(phone, token)
            cookie = session["cookie"] if session else ""
            lb = get_leaderboard(phone, token, cookie)
            if not lb:
                update_card(
                    chat_id,
                    "❌ Leaderboard ရယူ၍ မရပါ။",
                    {
                        "inline_keyboard": [
                            [{"text": "🔙 Back", "callback_data": "back_to_main"}]
                        ]
                    },
                    message_id=message_id,
                )
                return

            lines = ["🏆 <b>Kitty Fall Leaderboard</b>", "━━━━━━━━━━━━━━━━━━"]
            for rank, phone_masked, score in lb.get("rows", [])[:10]:
                lines.append(f"#{rank} | {phone_masked} — <b>{score}</b>")

            if lb.get("my_rank"):
                my_r, my_p, my_s = lb["my_rank"]
                lines.append("━━━━━━━━━━━━━━━━━━")
                lines.append(f"👤 <b>My Rank:</b> #{my_r} ({my_p}) — <b>{my_s}</b>")

            update_card(
                chat_id,
                "\n".join(lines),
                {
                    "inline_keyboard": [
                        [{"text": "🔙 Back", "callback_data": "back_to_main"}]
                    ]
                },
                message_id=message_id,
            )

        threading.Thread(target=load_lb).start()


# ==========================================
# Main Polling Loop
# ==========================================
def main():
    init_db()
    print("Bot starting...")
    last_update_id = 0

    while True:
        try:
            url = API_URL + f"getUpdates?timeout=30&offset={last_update_id + 1}"
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=35) as res:
                data = json.loads(res.read().decode("utf-8"))

                if data.get("ok"):
                    for update in data["result"]:
                        last_update_id = update["update_id"]

                        if "message" in update:
                            chat_id = update["message"]["chat"]["id"]
                            user_msg_id = update["message"]["message_id"]
                            text = update["message"].get("text", "")

                            if text == "/start":
                                show_main_menu(chat_id)
                            else:
                                delete_message(chat_id, user_msg_id)
                                handle_message(chat_id, text)

                        elif "callback_query" in update:
                            callback_id = update["callback_query"]["id"]
                            chat_id = update["callback_query"]["message"]["chat"]["id"]
                            message_id = update["callback_query"]["message"][
                                "message_id"
                            ]
                            data_str = update["callback_query"]["data"]
                            handle_callback(chat_id, message_id, callback_id, data_str)

        except Exception as e:
            print(f"Error: {e}")
            time.sleep(2)


if __name__ == "__main__":
    main()
