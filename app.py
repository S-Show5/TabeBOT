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

# Firebaseの初期化と接続
import firebase_admin
from firebase_admin import credentials, firestore

try:
    cred = credentials.Certificate("serviceAccountKey.json")
    firebase_admin.initialize_app(cred)
    db = firestore.client()
except FileNotFoundError:
    print("serviceAccountKey.json not found. Make sure it's in the same directory.")
    exit()

def get_user_state(user_id):
    doc_ref = db.collection('user_states').document(user_id)
    doc = doc_ref.get()
    if doc.exists:
        return doc.to_dict()
    return {}

def set_user_state(user_id, state):
    doc_ref = db.collection('user_states').document(user_id)
    doc_ref.set(state)

load_dotenv()
app = Flask(__name__)
line_bot_api = LineBotApi(os.getenv("LINE_CHANNEL_ACCESS_TOKEN"))
handler = WebhookHandler(os.getenv("LINE_CHANNEL_SECRET"))
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

GENRE_KEYWORDS = {
    "ラーメン": {"keyword": "ラーメン"},
    "居酒屋": {"keyword": "居酒屋"},
    "フレンチ": {"keyword": "フレンチ"},
    "イタリアン": {"keyword": "イタリアン"},
    "寿司": {"keyword": "寿司"},
    "和食": {"keyword": "和食"},
    "焼肉": {"keyword": "焼肉"},
    "中華": {"keyword": "中華"},
    "うどん・そば": {"keyword": "うどん・そば"},
    "カフェ": {"keyword": "カフェ"},
    "バー": {"keyword": "バー"},
    "立ち飲み": {"keyword": "立ち飲み"},
}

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

MESSAGES = {
    "lang_prompt": {
        "ja": "近くの飲食店を探します\n言語を選択してください 🌐\n最初に戻る場合はリセット/resetと入力してください\n\n[For foreigners] Looking for nearby restaurants. Please select your language 🌐",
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
    "reset": {
        "ja": "最初に戻る",
        "en": "Start Over",
        "ko": "처음으로",
        "zh-CN": "返回开始"
    },
    "nearby": {
        "ja": "近い順",
        "en": "Sort by distance",
        "ko": "거리순",
        "zh-CN": "按距离排序"
    },
    "rating": {
        "ja": "評価順",
        "en": "Sort by rating",
        "ko": "평점순",
        "zh-CN": "按评分排序"
    },
    "not_found": {
        "ja": "お店情報がありません。別の条件を試してください。",
        "en": "No stores found. Please try different criteria.",
        "ko": "가게 정보가 없습니다。다른 조건을 시도해 보세요。",
        "zh-CN": "未找到商店。请尝试不同的条件。"
    },
    "rating_sort_message": {
        "ja": "現在地から評価の高い順番に表示します。",
        "en": "Showing restaurants sorted by rating from your current location.",
        "ko": "현재 위치에서 평점이 높은 순서로 음식점을 표시합니다。",
        "zh-CN": "按您当前位置的评分排序显示餐厅。"
    },
    "google_api_error": {
        "ja": "検索に失敗しました。しばらくしてからもう一度お試しください。",
        "en": "Search failed. Please try again later.",
        "ko": "검색에 실패했습니다。잠시 후 다시 시도해 주세요。",
        "zh-CN": "搜索失败。请稍后再试。"
    },
    "address_note": {
        "ja": "\n※場所の名前や住所は、現地の言語で表示されます。",
        "en": "\n*Note: Place names and addresses are displayed in their local language.",
        "ko": "\n※장소 이름이나 주소는 현지 언어로 표시됩니다.",
        "zh-CN": "\n※地名和地址以当地语言显示。"
    },
}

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
    items.append(QuickReplyButton(action=MessageAction(label=MESSAGES["reset"][lang], text="reset_all")))
    return QuickReply(items=items)

def location_quickreply(lang="ja"):
    return QuickReply(items=[
        QuickReplyButton(action=LocationAction(label=MESSAGES["send_location_btn"][lang][:20])),
        QuickReplyButton(action=MessageAction(label=MESSAGES["reset"][lang], text="reset_all"))
    ])

def ask_location_message(lang="ja"):
    text = MESSAGES["send_location"][lang]
    return TextSendMessage(
        text=text,
        quick_reply=location_quickreply(lang)
    )

def search_places(lat, lng, genre, lang="ja", radius=2000):
    genre_data = GENRE_KEYWORDS.get(genre, {"keyword": genre})
    
    keyword = genre_data['keyword']

    url = "https://maps.googleapis.com/maps/api/place/nearbysearch/json"
    params = {
        "location": f"{lat},{lng}",
        "radius": radius,
        "keyword": keyword,
        "language": lang,
        "key": GOOGLE_API_KEY
    }
    
    try:
        res = requests.get(url, params=params)
        res.raise_for_status()
        data = res.json()
        results = data.get("results", [])
    except requests.exceptions.RequestException as e:
        print(f"Google Places API Error: {e}")
        return None
    
    # 検索結果を評価の高い順に並び替える
    results.sort(key=lambda r: r.get("rating", 0), reverse=True)
    
    return results[:10]

def create_messages(results, lat, lng, lang="ja", sort_by_rating=True):
    if not results:
        return [TextSendMessage(text=MESSAGES["not_found"][lang])]

    messages = []
    
    if sort_by_rating:
        messages.append(TextSendMessage(text=MESSAGES["rating_sort_message"][lang]))
    else:
        messages.append(TextSendMessage(text=MESSAGES["nearby"][lang]))
    
    def calculate_distance(lat1, lon1, lat2, lon2):
        R = 6371
        d_lat = math.radians(lat2 - lat1)
        d_lon = math.radians(lon2 - lon1)
        a = (math.sin(d_lat / 2) * math.sin(d_lat / 2) +
             math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) *
             math.sin(d_lon / 2) * math.sin(d_lon / 2))
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        distance = R * c
        return distance

    if not sort_by_rating:
        results.sort(key=lambda p: calculate_distance(lat, lng, p["geometry"]["location"]["lat"], p["geometry"]["location"]["lng"]))
        
    for place in results:
        name = place.get("name", "N/A")
        address = place.get("vicinity", "N/A")
        rating = place.get("rating", "N/A")
        user_ratings_total = place.get("user_ratings_total", "N/A")
        place_id = place.get("place_id")
        
        try:
            place_lat = place["geometry"]["location"]["lat"]
            place_lng = place["geometry"]["location"]["lng"]
            distance_km = calculate_distance(lat, lng, place_lat, place_lng)
            distance_str = f"{distance_km:.2f} km"
        except (KeyError, TypeError):
            distance_str = "N/A"

        price_level = place.get("price_level")
        price_str = "N/A"
        if price_level is not None:
            price_str = "💲" * price_level

        maps_url = f"https://www.google.com/maps/place/?q=place_id:{place_id}"

        place_details = (
            f"🏠 {name}\n"
            f"📍 {address}\n"
            f"💰 {price_str}\n"
            f"⭐ {rating} ({user_ratings_total})\n"
            f"🚶 {distance_str}\n"
            f"➡ {maps_url}"
        )
        messages.append(TextSendMessage(text=place_details))

    sort_options_quickreply = QuickReply(items=[
        QuickReplyButton(action=MessageAction(label=MESSAGES["rating"][lang], text="sort_by_rating")),
        QuickReplyButton(action=MessageAction(label=MESSAGES["nearby"][lang], text="sort_by_distance")),
        QuickReplyButton(action=MessageAction(label=MESSAGES["reset"][lang], text="reset_all"))
    ])
    
    last_message_text = MESSAGES["address_note"][lang]
    last_message = TextSendMessage(text=last_message_text, quick_reply=sort_options_quickreply)
    messages.append(last_message)
    
    return messages

@handler.add(MessageEvent, message=TextMessage)
def handle_message(event):
    user_id = event.source.user_id
    text = event.message.text.strip()
    
    user_state = get_user_state(user_id)
    lang = user_state.get("lang", "ja")

    if text in ["リセット", "reset", "reset_all"]:
        db.collection('user_states').document(user_id).delete()
        line_bot_api.reply_message(
            event.reply_token,
            TextSendMessage(text=MESSAGES["lang_prompt"]["ja"],
                            quick_reply=language_quickreply())
        )
        return
    
    if text.startswith("言語:"):
        lang = text.split(":")[1]
        user_state["lang"] = lang
        set_user_state(user_id, user_state)
        line_bot_api.reply_message(
            event.reply_token,
            ask_location_message(lang)
        )
        return

    if text.startswith("ジャンル:"):
        genre = text.split(":")[1]
        user_state = get_user_state(user_id)
        
        lat = user_state.get("lat")
        lng = user_state.get("lng")
        
        if not lat or not lng:
            line_bot_api.reply_message(
                event.reply_token,
                ask_location_message(lang)
            )
            return
            
        user_state["genre"] = genre
        set_user_state(user_id, user_state)
        
        results = search_places(lat, lng, genre, lang=lang)
        
        if results is None:
            line_bot_api.reply_message(event.reply_token, TextSendMessage(text=MESSAGES["google_api_error"][lang]))
            return
        
        user_state["results_cache"] = results
        set_user_state(user_id, user_state)

        msgs = create_messages(results, lat, lng, lang=lang, sort_by_rating=True)
        line_bot_api.reply_message(event.reply_token, msgs)
        return

    if text in ["sort_by_rating", "sort_by_distance"]:
        user_state = get_user_state(user_id)
        lang = user_state.get("lang", "ja")
        lat = user_state.get("lat")
        lng = user_state.get("lng")
        cached_results = user_state.get("results_cache")
        
        if not lat or not lng or not cached_results:
            line_bot_api.reply_message(
                event.reply_token,
                ask_location_message(lang)
            )
            return

        sort_by_rating = (text == "sort_by_rating")
        
        msgs = create_messages(list(cached_results), lat, lng, lang=lang, sort_by_rating=sort_by_rating)
        line_bot_api.reply_message(event.reply_token, msgs)
        return
    
    line_bot_api.reply_message(
        event.reply_token,
        TextSendMessage(text=MESSAGES["lang_prompt"][lang], quick_reply=language_quickreply())
    )

@handler.add(MessageEvent, message=LocationMessage)
def handle_location(event):
    user_id = event.source.user_id
    user_state = get_user_state(user_id)
    
    lat, lng = event.message.latitude, event.message.longitude
    
    user_state["lat"] = lat
    user_state["lng"] = lng
    user_state.pop("genre", None)
    
    set_user_state(user_id, user_state)
    
    lang = user_state.get("lang", "ja")
    
    line_bot_api.reply_message(
        event.reply_token,
        TextSendMessage(
            text=MESSAGES["genre_prompt"][lang],
            quick_reply=genre_quickreply(lang)
        )
    )

@app.route("/callback", methods=["POST"])
def callback():
    signature = request.headers.get("X-Line-Signature")
    body = request.get_data(as_text=True)
    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        abort(400)
    return "OK"

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)