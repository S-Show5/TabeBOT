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

cred = credentials.Certificate("serviceAccountKey.json")
firebase_admin.initialize_app(cred)
db = firestore.client()

# 状態管理をFirestoreに置き換えるための関数
def get_user_state(user_id):
    doc_ref = db.collection('user_states').document(user_id)
    doc = doc_ref.get()
    if doc.exists:
        return doc.to_dict()
    return {}

def set_user_state(user_id, state):
    doc_ref = db.collection('user_states').document(user_id)
    doc_ref.set(state)

# 環境変数ロード
load_dotenv()
app = Flask(__name__)
line_bot_api = LineBotApi(os.getenv("LINE_CHANNEL_ACCESS_TOKEN"))
handler = WebhookHandler(os.getenv("LINE_CHANNEL_SECRET"))
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

# ジャンル別強化キーワードとtype
GENRE_KEYWORDS = {
    "ラーメン": {"keyword": "ラーメン restaurant", "type": "restaurant"},
    "居酒屋": {"keyword": "居酒屋 restaurant", "type": "restaurant"},
    "フレンチ": {"keyword": "フレンチ restaurant", "type": "restaurant"},
    "イタリアン": {"keyword": "イタリアン restaurant", "type": "restaurant"},
    "寿司": {"keyword": "寿司 restaurant", "type": "restaurant"},
    "和食": {"keyword": "和食 restaurant", "type": "restaurant"},
    "焼肉": {"keyword": "焼肉 restaurant", "type": "restaurant"},
    "中華": {"keyword": "中華 restaurant", "type": "restaurant"},
    "うどん・そば": {"keyword": "うどん・そば restaurant", "type": "restaurant"},
    "カフェ": {"keyword": "カフェ cafe", "type": "cafe"},
    "バー": {"keyword": "バー bar", "type": "bar"},
    "立ち飲み": {"keyword": "立ち飲み bar", "type": "bar"},
}

# ジャンル翻訳（ボタンラベル用）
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

# シチュエーション翻訳
SITUATION_TRANSLATIONS = {
    "ワイワイ": {"en": "Lively", "zh-CN": "热闹", "ko": "활기찬"},
    "デート": {"en": "Date", "zh-CN": "约会", "ko": "데이트"},
    "少人数": {"en": "Small group", "zh-CN": "少人数", "ko": "소수"},
    "落ち着いた雰囲気": {"en": "Calm atmosphere", "zh-CN": "安静氛围", "ko": "차분한 분위기"},
    "お一人様": {"en": "Solo", "zh-CN": "一个人", "ko": "혼자"}
}

# 多言語メッセージ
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
    "situation_prompt": {
        "ja": "シチュエーションを選んでください 🎉",
        "en": "Please select a situation 🎉",
        "ko": "상황을 선택하세요 🎉",
        "zh-CN": "请选择场景 🎉"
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
        "ja": "選択した条件のお店は見つかりませんでした。代わりに近くのお店を紹介します。",
        "en": "No stores matched your criteria. Here are nearby options instead.",
        "ko": "선택한 조건에 맞는 가게를 찾을 수 없습니다。 대신에 근처의 가게를 소개합니다.",
        "zh-CN": "未找到符合条件的商店。为您推荐附近的商店。"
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
    "no_exact_match": {
        "ja": "選択された条件ではお店が見つかりませんでした。代わりに、近くのお店を検索しました。",
        "en": "No stores were found for your specific query. We've searched for nearby places instead.",
        "ko": "선택한 조건에 맞는 가게를 찾을 수 없습니다。 대신에 근처의 가게를 검색했습니다。",
        "zh-CN": "未找到符合您特定条件的商店。我们已为您搜索附近的商店。"
    }
}

# Quick Reply 定義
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

def situation_quickreply(lang="ja"):
    items = []
    for key, trans in SITUATION_TRANSLATIONS.items():
        label = trans.get(lang, key)
        items.append(QuickReplyButton(action=MessageAction(label=label[:20], text=f"シチュエーション:{key}")))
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

# Google Places 検索
def search_places(lat, lng, genre, lang="ja", radius=2000, sort_by_rating=True):
    genre_data = GENRE_KEYWORDS.get(genre, {"keyword": genre, "type": ""})
    
    keyword = genre_data['keyword']

    url = "https://maps.googleapis.com/maps/api/place/nearbysearch/json"
    params = {
        "location": f"{lat},{lng}",
        "radius": radius,
        "keyword": keyword,
        "language": lang,
        "key": GOOGLE_API_KEY
    }
    
    if genre_data["type"]:
        params["type"] = genre_data["type"]

    try:
        res = requests.get(url, params=params)
        res.raise_for_status()
        data = res.json()
        results = data.get("results", [])
    except requests.exceptions.RequestException as e:
        print(f"Google Places API Error: {e}")
        return None
    
    if sort_by_rating:
        results.sort(key=lambda r: r.get("rating", 0), reverse=True)
    else:
        results.sort(key=lambda r: math.sqrt((lat - r["geometry"]["location"]["lat"])**2 +
                                             (lng - r["geometry"]["location"]["lng"])**2))
    return results[:10]

# 検索結果のメッセージを作成
def create_messages(results, lat, lng, lang="ja", fallback=False, sort_by_rating=True):
    if not results:
        return [TextSendMessage(text=MESSAGES["not_found"][lang])]

    messages = []
    if fallback:
        messages.append(TextSendMessage(text=MESSAGES["no_exact_match"][lang]))
        
    if sort_by_rating:
        messages.append(TextSendMessage(text=MESSAGES["rating_sort_message"][lang]))
    else:
        messages.append(TextSendMessage(text=MESSAGES["nearby"][lang]))

    for place in results:
        name = place.get("name", "N/A")
        address = place.get("vicinity", "N/A")
        rating = place.get("rating", "N/A")
        user_ratings_total = place.get("user_ratings_total", "N/A")
        place_id = place.get("place_id")
        
        try:
            place_lat = place["geometry"]["location"]["lat"]
            place_lng = place["geometry"]["location"]["lng"]
            distance_km = math.sqrt((lat - place_lat)**2 + (lng - place_lng)**2) * 111.32
            distance_str = f"{distance_km:.2f} km"
        except (KeyError, TypeError):
            distance_str = "N/A"

        price_level = place.get("price_level")
        price_str = "N/A"
        if price_level == 0: price_str = "Free"
        if price_level == 1: price_str = "💲"
        if price_level == 2: price_str = "💲💲"
        if price_level == 3: price_str = "💲💲💲"
        if price_level == 4: price_str = "💲💲💲💲"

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


# メッセージハンドラ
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
        user_state["genre"] = genre
        set_user_state(user_id, user_state)
        
        # 次にシチュエーション選択を促す
        line_bot_api.reply_message(
            event.reply_token,
            TextSendMessage(
                text=MESSAGES["situation_prompt"][lang],
                quick_reply=situation_quickreply(lang)
            )
        )
        return
    
    if text.startswith("シチュエーション:"):
        # シチュエーション選択を無視し、ジャンルで検索を実行
        user_state = get_user_state(user_id)
        lang = user_state.get("lang", "ja")
        lat = user_state.get("lat")
        lng = user_state.get("lng")
        genre = user_state.get("genre")
        
        if not lat or not lng or not genre:
            line_bot_api.reply_message(
                event.reply_token,
                TextSendMessage(
                    text=MESSAGES["send_location"][lang],
                    quick_reply=location_quickreply(lang)
                )
            )
            return

        results = search_places(lat, lng, genre, lang=lang, sort_by_rating=True)
        
        if results is None:
            line_bot_api.reply_message(event.reply_token, TextSendMessage(text=MESSAGES["google_api_error"][lang]))
            return

        fallback = False
        if not results:
            fallback = True
            results = search_places(lat, lng, genre, lang=lang, radius=5000, sort_by_rating=True)
            if results is None:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text=MESSAGES["google_api_error"][lang]))
                return

        msgs = create_messages(results, lat, lng, lang=lang, fallback=fallback, sort_by_rating=True)
        line_bot_api.reply_message(event.reply_token, msgs)
        return

    if text in ["sort_by_rating", MESSAGES["rating"].get(lang)] or \
       text in ["sort_by_distance", MESSAGES["nearby"].get(lang)]:
        
        user_state = get_user_state(user_id)
        lang = user_state.get("lang", "ja")
        lat = user_state.get("lat")
        lng = user_state.get("lng")
        genre = user_state.get("genre")
        
        if not lat or not lng or not genre:
            line_bot_api.reply_message(
                event.reply_token,
                TextSendMessage(
                    text=MESSAGES["send_location"][lang],
                    quick_reply=location_quickreply(lang)
                )
            )
            return

        sort_by_rating = (text in ["sort_by_rating", MESSAGES["rating"].get(lang)])
        
        results = search_places(lat, lng, genre, lang=lang, sort_by_rating=sort_by_rating)
        
        if results is None:
            line_bot_api.reply_message(event.reply_token, TextSendMessage(text=MESSAGES["google_api_error"][lang]))
            return

        fallback = False
        if not results:
            fallback = True
            results = search_places(lat, lng, genre, lang=lang, radius=5000, sort_by_rating=sort_by_rating)
            if results is None:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text=MESSAGES["google_api_error"][lang]))
                return

        msgs = create_messages(results, lat, lng, lang=lang, fallback=fallback, sort_by_rating=sort_by_rating)
        line_bot_api.reply_message(event.reply_token, msgs)
        return
    
    line_bot_api.reply_message(
        event.reply_token,
        TextSendMessage(text=MESSAGES["lang_prompt"][lang], quick_reply=language_quickreply())
    )

# 位置情報ハンドラ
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

# Flask エンドポイント
@app.route("/callback", methods=["POST"])
def callback():
    signature = request.headers.get("X-Line-Signature")
    body = request.get_data(as_text=True)
    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        abort(400)
    return "OK"

# Flask 実行
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)