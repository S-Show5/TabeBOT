import os
import requests
from flask import Flask, request, abort
from dotenv import load_dotenv
from linebot import LineBotApi, WebhookHandler
from linebot.models import (
    MessageEvent, TextMessage, LocationMessage, TextSendMessage,
    QuickReply, QuickReplyButton, MessageAction
)
from linebot.exceptions import InvalidSignatureError

load_dotenv()

app = Flask(__name__)

LINE_CHANNEL_SECRET = os.getenv("LINE_CHANNEL_SECRET")
LINE_CHANNEL_ACCESS_TOKEN = os.getenv("LINE_CHANNEL_ACCESS_TOKEN")
GOOGLE_PLACES_API_KEY = os.getenv("GOOGLE_PLACES_API_KEY")

line_bot_api = LineBotApi(LINE_CHANNEL_ACCESS_TOKEN)
handler = WebhookHandler(LINE_CHANNEL_SECRET)

# -----------------------------
# ステップ管理
# -----------------------------
STEP_LANG = "lang"
STEP_LOCATION = "location"
STEP_GENRE = "genre"
STEP_SITUATION = "situation"
STEP_RESULT = "result"

user_states = {}

GENRES = ["居酒屋", "和食", "寿司", "ラーメン", "イタリアン", "フレンチ", "焼肉", "カフェ", "ファミレス", "バー", "中華", "韓国料理", "インド料理"]
SITUATIONS = ["デート", "少人数", "ワイワイ", "落ち着いた雰囲気"]

# Google Places用のキーワードマッピング
PLACE_KEYWORDS = {
    "居酒屋": "izakaya",
    "和食": "washoku",
    "寿司": "sushi",
    "ラーメン": "ramen",
    "イタリアン": "italian restaurant",
    "フレンチ": "french restaurant",
    "焼肉": "yakiniku",
    "カフェ": "cafe",
    "ファミレス": "family restaurant",
    "バー": "bar",
    "中華": "chinese restaurant",
    "韓国料理": "korean restaurant",
    "インド料理": "indian restaurant"
}

def build_quickreply(options):
    return QuickReply(items=[QuickReplyButton(action=MessageAction(label=o, text=o)) for o in options])

def init_user_state(user_id):
    user_states[user_id] = {
        "step": STEP_LANG,
        "lang": None,
        "location": None,
        "genre": None,
        "situation": None
    }

@app.route("/callback", methods=["POST"])
def callback():
    signature = request.headers.get("X-Line-Signature", "")
    body = request.get_data(as_text=True)
    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        abort(400)
    return "OK"

@handler.add(MessageEvent)
def handle_message(event):
    user_id = event.source.user_id
    if user_id not in user_states:
        init_user_state(user_id)

    state = user_states[user_id]

    # 位置情報メッセージ
    if isinstance(event.message, LocationMessage):
        state["location"] = {"lat": event.message.latitude, "lng": event.message.longitude}
        state["step"] = STEP_GENRE
        line_bot_api.reply_message(event.reply_token,
            TextSendMessage(text="ジャンルを選択してください 🍜🍣🍖",
                            quick_reply=build_quickreply(GENRES)))
        return

    # テキストメッセージ
    text = event.message.text.strip()

    if state["step"] == STEP_LANG:
        state["lang"] = "ja" if text.lower() in ["ja", "日本語"] else "en"
        state["step"] = STEP_LOCATION
        line_bot_api.reply_message(event.reply_token, TextSendMessage(text="まず位置情報を送ってください 📍"))
        return

    elif state["step"] == STEP_LOCATION:
        line_bot_api.reply_message(event.reply_token, TextSendMessage(text="位置情報を送ってください 📍"))
        return

    elif state["step"] == STEP_GENRE:
        if text in GENRES:
            state["genre"] = text
            state["step"] = STEP_SITUATION
            # シチュエーションは飾りなので次のステップは直接結果表示に進める
            display_restaurants(event, state)
        else:
            line_bot_api.reply_message(event.reply_token,
                TextSendMessage(text="ジャンルを選んでください 🍜🍣🍖",
                                quick_reply=build_quickreply(GENRES)))
        return

def display_restaurants(event, state, sort_by="rating"):
    user_lat = state["location"]["lat"]
    user_lng = state["location"]["lng"]
    genre = state["genre"]
    keyword = PLACE_KEYWORDS.get(genre, genre)

    url = "https://maps.googleapis.com/maps/api/place/nearbysearch/json"
    params = {
        "key": GOOGLE_PLACES_API_KEY,
        "location": f"{user_lat},{user_lng}",
        "radius": 2000,
        "type": "restaurant",
        "keyword": keyword,
        "language": state["lang"]
    }
    res = requests.get(url, params=params).json()
    places = res.get("results", [])

    if sort_by == "rating":
        places.sort(key=lambda x: x.get("rating", 0), reverse=True)
        header = "現在地から評価の高い順に表示します。"
    else:
        places.sort(key=lambda x: (x["geometry"]["location"]["lat"]-user_lat)**2 + (x["geometry"]["location"]["lng"]-user_lng)**2)
        header = "現在地から近い順に表示します。"

    messages = [TextSendMessage(text=header)]
    for r in places[:10]:
        name = r.get("name")
        lat = r["geometry"]["location"]["lat"]
        lng = r["geometry"]["location"]["lng"]
        rating = r.get("rating", "N/A")
        url = f"https://www.google.com/maps/dir/?api=1&origin={user_lat},{user_lng}&destination={lat},{lng}&travelmode=walking"
        msg = f"🏠 {name}\n📍 緯度: {lat}, 経度: {lng}\n⭐ {rating}\n➡ {url}"
        messages.append(TextSendMessage(text=msg))

    quick = QuickReply(items=[
        QuickReplyButton(action=MessageAction(label="近い順", text="近い順")),
        QuickReplyButton(action=MessageAction(label="評価順", text="評価順")),
        QuickReplyButton(action=MessageAction(label="最初に戻る", text="最初に戻る"))
    ])
    messages.append(TextSendMessage(text="並び替えを選んでください", quick_reply=quick))
    line_bot_api.reply_message(event.reply_token, messages)

if __name__ == "__main__":
    app.run(debug=True)
