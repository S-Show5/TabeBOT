import os
import math
import requests
from flask import Flask, request, abort
from dotenv import load_dotenv
from linebot import LineBotApi, WebhookHandler
from linebot.models import (
    MessageEvent, TextMessage, TextSendMessage,
    QuickReply, QuickReplyButton, LocationMessage,
    MessageAction, LocationAction
)
from linebot.exceptions import InvalidSignatureError

# -----------------------------
# 環境変数ロード
# -----------------------------
load_dotenv()
app = Flask(__name__)
line_bot_api = LineBotApi(os.getenv("LINE_CHANNEL_ACCESS_TOKEN"))
handler = WebhookHandler(os.getenv("LINE_CHANNEL_SECRET"))
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

# -----------------------------
# 状態保持（簡易）
# -----------------------------
user_state = {}

# -----------------------------
# ジャンル別強化キーワード
# -----------------------------
GENRE_KEYWORDS = {
    "ラーメン": "ラーメン つけ麺 二郎系 家系 豚骨 醤油 塩 味噌",
    "居酒屋": "居酒屋 焼き鳥 刺身 飲み放題 宴会 大衆 酒場 個室",
    "フレンチ": "フレンチ ビストロ コース料理 ワイン 高級 記念日 デート",
    "イタリアン": "イタリアン パスタ ピザ ワイン トラットリア リストランテ",
    "寿司": "寿司 回転寿司 江戸前 握り 鮮魚 海鮮",
    "和食": "和食 定食 天ぷら しゃぶしゃぶ 懐石料理 そば うどん",
    "焼肉": "焼肉 ホルモン 食べ放題 韓国料理 カルビ ロース",
    "中華": "中華 ラーメン 餃子 点心 麻婆豆腐 酢豚 食べ放題 個室 ランチセット",
    "うどん・そば": "うどん そば 蕎麦 天ぷら 立ち食い 冷やし カレーうどん 和食",
    "カフェ": "カフェ 喫茶店 スイーツ ランチ ケーキ パン 女子会",
    "バー": "バー カクテル ワイン ウイスキー バーテンダー 隠れ家 深夜",
    "立ち飲み": "立ち飲み 角打ち 気軽 せんべろ 安い",
}

# -----------------------------
# ジャンル翻訳（ボタンラベル用）
# -----------------------------
GENRE_TRANSLATIONS = {
    "ラーメン": {"en": "Ramen", "zh-CN": "拉面", "ko": "라멘"},
    "居酒屋": {"en": "Izakaya", "zh-CN": "居酒屋", "ko": "이자카야"},
    "フレンチ": {"en": "French", "zh-CN": "法餐", "ko": "프렌치"},
    "イタリアン": {"en": "Italian", "zh-CN": "意大利菜", "ko": "이탈리안"},
    "寿司": {"en": "Sushi", "zh-CN": "寿司", "ko": "스시"},
    "和食": {"en": "Japanese", "zh-CN": "日本料理", "ko": "일식"},
    "焼肉": {"en": "Yakiniku", "zh-CN": "烤肉", "ko": "야키니쿠"},
    "中華": {"en": "Chinese", "zh-CN": "中餐", "ko": "중식"},
    "うどん・そば": {"en": "Udon & Soba", "zh-CN": "乌冬&荞麦面", "ko": "우동&소바"},
    "カフェ": {"en": "Cafe", "zh-CN": "咖啡馆", "ko": "카페"},
    "バー": {"en": "Bar", "zh-CN": "酒吧", "ko": "바"},
    "立ち飲み": {"en": "Standing Bar", "zh-CN": "站立酒吧", "ko": "서서 마시는 술집"},
}

# -----------------------------
# シチュエーション翻訳
# -----------------------------
SITUATION_TRANSLATIONS = {
    "ワイワイ": {"en": "Lively", "zh-CN": "热闹", "ko": "활기찬"},
    "デート": {"en": "Date", "zh-CN": "约会", "ko": "데이트"},
    "少人数": {"en": "Small group", "zh-CN": "少人数", "ko": "소수"},
    "落ち着いた雰囲気": {"en": "Calm atmosphere", "zh-CN": "安静氛围", "ko": "차분한 분위기"},
    "お一人様": {"en": "Solo", "zh-CN": "一个人", "ko": "혼자"}
}

# -----------------------------
# 多言語メッセージ
# -----------------------------
MESSAGES = {
    "lang_prompt": {
        "ja": "近くの飲食店を探します\n言語を選択してください 🌐\n最初に戻る場合はリセット/resetと入力してください",
        "en": "Looking for nearby restaurants\nPlease select your language 🌐\nTo reset, type リセット/reset",
        "ko": "근처 음식점을 찾습니다\n언어를 선택하세요 🌐\n리셋하려면 リセット/reset 입력",
        "zh-CN": "查找附近餐厅\n请选择语言 🌐\n要重置，请输入 リセット/reset"
    },
    "genre_prompt": {
        "ja": "ジャンルを選択してください 🍜🍣🍖",
        "en": "Please select a genre 🍜🍣🍖",
        "ko": "장르를 선택하세요 🍜🍣🍖",
        "zh-CN": "请选择类别 🍜🍣🍖"
    },
    "situation_prompt": {
        "ja": "シチュエーションを選んでください 🎉",
        "en": "Please select a situation 🎉",
        "ko": "상황을 선택하세요 🎉",
        "zh-CN": "请选择场景 🎉"
    },
    "budget_prompt": {
        "ja": "予算を選んでください 💰",
        "en": "Please select your budget 💰 (Yen)",
        "ko": "예산을 선택하세요 💰 (Yen)",
        "zh-CN": "请选择预算 💰 (Yen)"
    },
    "send_location": {
        "ja": "まず位置情報を送ってください 📍",
        "en": "Please send your location first 📍",
        "ko": "먼저 위치 정보를 보내주세요 📍",
        "zh-CN": "请先发送您的位置 📍"
    },
    "send_location_btn": {
        "ja": "位置情報を送る 📍",
        "en": "Send location 📍",
        "ko": "위치 보내기 📍",
        "zh-CN": "发送位置 📍"
    },
    "fallback": {
        "ja": "選択した条件のお店は見つかりませんでした。変わりに近くのお店を紹介します。",
        "en": "No stores matched your criteria. Here are nearby options instead.",
        "ko": "선택한 조건에 맞는 가게를 찾을 수 없습니다. 대신 가까운 가게를 소개합니다.",
        "zh-CN": "未找到符合条件的商店。为您推荐附近的商店。"
    },
    "reset": {
        "ja": "リセット",
        "en": "Reset",
        "ko": "처음으로",
        "zh-CN": "返回开始"
    },
    "nearby": {
        "ja": "現在地から近い店を探す",
        "en": "Find nearby stores",
        "ko": "현재 위치 근처 가게 찾기",
        "zh-CN": "查找附近的商店"
    }
}

# -----------------------------
# Quick Reply 定義
# -----------------------------
def language_quickreply():
    return QuickReply(items=[
        QuickReplyButton(action=MessageAction(label="日本語", text="言語:ja")),
        QuickReplyButton(action=MessageAction(label="English", text="言語:en")),
        QuickReplyButton(action=MessageAction(label="한국어", text="言語:ko")),
        QuickReplyButton(action=MessageAction(label="中文", text="言語:zh-CN"))
    ])

def genre_quickreply(lang="ja"):
    order = ["ラーメン", "居酒屋", "フレンチ", "イタリアン", "寿司", "和食", "焼肉",
             "中華", "うどん・そば", "カフェ", "バー", "立ち飲み"]
    items = []
    for g in order:
        if g in GENRE_KEYWORDS:
            label = GENRE_TRANSLATIONS.get(g, {}).get(lang, g)
            items.append(
                QuickReplyButton(action=MessageAction(label=label[:20], text=f"ジャンル:{g}"))
            )
    return QuickReply(items=items)

def situation_quickreply(lang="ja"):
    items = []
    for key, trans in SITUATION_TRANSLATIONS.items():
        label = trans.get(lang, key)
        items.append(QuickReplyButton(action=MessageAction(label=label[:20], text=f"シチュエーション:{key}")))
    return QuickReply(items=items)

def budget_quickreply():
    return QuickReply(items=[
        QuickReplyButton(action=MessageAction(label="~1000 Yen", text="予算:~1000")),
        QuickReplyButton(action=MessageAction(label="1000~2000 Yen", text="予算:1000-2000")),
        QuickReplyButton(action=MessageAction(label="2000~4000 Yen", text="予算:2000-4000")),
        QuickReplyButton(action=MessageAction(label="4000~7000 Yen", text="予算:4000-7000")),
        QuickReplyButton(action=MessageAction(label="7000+ Yen", text="予算:7000+"))
    ])

def location_quickreply(lang="ja"):
    return QuickReply(items=[
        QuickReplyButton(action=LocationAction(label=MESSAGES["send_location_btn"][lang][:20]))
    ])

def ask_location_message(lang="ja"):
    # 日本語選択時に英文翻訳追加
    if lang == "ja":
        text = f"{MESSAGES['send_location'][lang]}\n\n[For foreigners] {MESSAGES['send_location']['en']}"
    else:
        text = MESSAGES["send_location"][lang]

    return TextSendMessage(
        text=text,
        quick_reply=location_quickreply(lang)
    )

# -----------------------------
# Google Places 検索
# -----------------------------
def search_places(lat, lng, genre, lang="ja", radius=2000, sort_by_rating=True):
    keyword = GENRE_KEYWORDS.get(genre, genre)
    url = "https://maps.googleapis.com/maps/api/place/nearbysearch/json"
    params = {
        "location": f"{lat},{lng}",
        "radius": radius,
        "keyword": keyword,
        "language": lang,
        "key": GOOGLE_API_KEY
    }
    res = requests.get(url, params=params).json()
    results = res.get("results", [])

    if sort_by_rating:
        results.sort(key=lambda r: r.get("rating", 0), reverse=True)
    else:
        results.sort(key=lambda r: math.sqrt((lat - r["geometry"]["location"]["lat"])**2 +
                                             (lng - r["geometry"]["location"]["lng"])**2))
    return results[:10]

# -----------------------------
# メッセージ作成
# -----------------------------
def create_messages(results, lat, lng, lang="ja", fallback=False):
    msgs = []
    if fallback:
        msgs.append(TextSendMessage(text=MESSAGES["fallback"][lang]))
    if results:
        for r in results[:5]:
            name = r["name"]
            addr = r.get("vicinity", "住所情報なし")
            rating = r.get("rating", "N/A")
            distance_m = math.sqrt(
                (lat - r["geometry"]["location"]["lat"])**2 +
                (lng - r["geometry"]["location"]["lng"])**2
            ) * 111000
            walk_min = int(distance_m / 80)
            url = f"https://www.google.com/maps/place/?q=place_id:{r['place_id']}"
            msgs.append(TextSendMessage(
                text=f"🏠 {name}\n📍 {addr}\n⭐ {rating}\n🚶 {walk_min}分\n➡ {url}"
            ))
    if not msgs:
        msgs.append(TextSendMessage(text="お店情報がありません。"))
    # 最後のメッセージにリセット・近くの店ボタン追加
    last_msg = msgs[-1]
    last_msg.quick_reply = QuickReply(items=[
        QuickReplyButton(action=MessageAction(label=MESSAGES["reset"][lang], text="リセット")),
        QuickReplyButton(action=MessageAction(label=MESSAGES["nearby"][lang], text="近い店"))
    ])
    return msgs

# -----------------------------
# メッセージハンドラ
# -----------------------------
@handler.add(MessageEvent, message=TextMessage)
def handle_message(event):
    user_id = event.source.user_id
    text = event.message.text.strip()

    # 言語選択
    if text.startswith("言語:"):
        lang = text.split(":")[1]
        if user_id not in user_state:
            user_state[user_id] = {}
        user_state[user_id]["lang"] = lang
        line_bot_api.reply_message(
            event.reply_token,
            ask_location_message(lang)
        )
        return

    lang = user_state.get(user_id, {}).get("lang", "ja")

    # リセット
    if text in ["リセット", "reset"]:
        user_state.pop(user_id, None)
        line_bot_api.reply_message(
            event.reply_token,
            TextSendMessage(text=MESSAGES["lang_prompt"][lang],
                            quick_reply=language_quickreply())
        )
        return

    # 近い店（距離順）
    if text == "近い店":
        if user_id in user_state and "lat" in user_state[user_id] and "lng" in user_state[user_id]:
            lat = user_state[user_id]["lat"]
            lng = user_state[user_id]["lng"]
            genre = user_state[user_id].get("genre", "ラーメン")
            results = search_places(lat, lng, genre, lang=lang, sort_by_rating=False)
            msgs = create_messages(results, lat, lng, lang=lang)
            line_bot_api.reply_message(event.reply_token, msgs)
        else:
            line_bot_api.reply_message(event.reply_token, ask_location_message(lang))
        return

    # ジャンル選択
    if text.startswith("ジャンル:"):
        genre = text.split(":")[1]
        user_state.setdefault(user_id, {})["genre"] = genre
        line_bot_api.reply_message(
            event.reply_token,
            TextSendMessage(
                text=MESSAGES['situation_prompt'][lang],
                quick_reply=situation_quickreply(lang)
            )
        )
        return

    # シチュエーション選択
    if text.startswith("シチュエーション:"):
        situation = text.split(":")[1]
        user_state.setdefault(user_id, {})["situation"] = situation
        line_bot_api.reply_message(
            event.reply_token,
            TextSendMessage(
                text=MESSAGES['budget_prompt'][lang],
                quick_reply=budget_quickreply()
            )
        )
        return

    # 予算選択
    if text.startswith("予算:"):
        budget = text.split(":")[1]
        user_state.setdefault(user_id, {})["budget"] = budget
        if "lat" in user_state[user_id] and "lng" in user_state[user_id]:
            lat = user_state[user_id]["lat"]
            lng = user_state[user_id]["lng"]
            genre = user_state[user_id].get("genre", "ラーメン")
            results = search_places(lat, lng, genre, lang=lang, sort_by_rating=True)
            fallback = False
            if not results:
                fallback = True
                results = search_places(lat, lng, genre, lang=lang, radius=5000, sort_by_rating=True)
            msgs = create_messages(results, lat, lng, lang=lang, fallback=fallback)
            line_bot_api.reply_message(event.reply_token, msgs)
        else:
            line_bot_api.reply_message(event.reply_token, ask_location_message(lang))
        return

    # 初期メッセージ
    line_bot_api.reply_message(
        event.reply_token,
        TextSendMessage(text=MESSAGES["lang_prompt"][lang], quick_reply=language_quickreply())
    )

# -----------------------------
# 位置情報ハンドラ
# -----------------------------
@handler.add(MessageEvent, message=LocationMessage)
def handle_location(event):
    user_id = event.source.user_id
    lang = user_state.get(user_id, {}).get("lang", "ja")

    lat, lng = event.message.latitude, event.message.longitude
    user_state.setdefault(user_id, {})["lat"] = lat
    user_state[user_id]["lng"] = lng

    line_bot_api.reply_message(
        event.reply_token,
        TextSendMessage(
            text=MESSAGES["genre_prompt"][lang],
            quick_reply=genre_quickreply(lang)
        )
    )

# -----------------------------
# Flask エンドポイント
# -----------------------------
@app.route("/callback", methods=["POST"])
def callback():
    signature = request.headers.get("X-Line-Signature")
    body = request.get_data(as_text=True)
    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        abort(400)
    return "OK"

# -----------------------------
# Flask 実行
# -----------------------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
