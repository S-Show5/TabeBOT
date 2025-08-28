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
# ジャンル別強化キーワードとtype
# -----------------------------
GENRE_KEYWORDS = {
    "ラーメン": {"keyword": "ラーメン つけ麺 二郎系 家系 豚骨 醤油 塩 味噌", "type": "restaurant"},
    "居酒屋": {"keyword": "居酒屋 焼き鳥 刺身 飲み放題 宴会 大衆 酒場 個室", "type": "restaurant"},
    "フレンチ": {"keyword": "フレンチ ビストロ コース料理 ワイン 高級 記念日 デート", "type": "restaurant"},
    "イタリアン": {"keyword": "イタリアン パスタ ピザ ワイン トラットリア リストランテ", "type": "restaurant"},
    "寿司": {"keyword": "寿司 回転寿司 江戸前 握り 鮮魚 海鮮", "type": "restaurant"},
    "和食": {"keyword": "和食 定食 天ぷら しゃぶしゃぶ 懐石料理 そば うどん", "type": "restaurant"},
    "焼肉": {"keyword": "焼肉 ホルモン 食べ放題 韓国料理 カルビ ロース", "type": "restaurant"},
    "中華": {"keyword": "中華 ラーメン 餃子 点心 麻婆豆腐 酢豚 食べ放題 個室 ランチセット", "type": "restaurant"},
    "うどん・そば": {"keyword": "うどん そば 蕎麦 天ぷら 立ち食い 冷やし カレーうどん 和食", "type": "restaurant"},
    "カフェ": {"keyword": "カフェ 喫茶店 スイーツ ランチ ケーキ パン 女子会", "type": "cafe"},
    "バー": {"keyword": "バー カクテル ワイン ウイスキー バーテンダー 隠れ家 深夜", "type": "bar"},
    "立ち飲み": {"keyword": "立ち飲み 角打ち 気軽 せんべろ 安い", "type": "bar"},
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
        "ko": "선택한 조건에 맞는 가게를 찾을 수 없습니다. 대신 가까운 가게를 소개합니다.",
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
        "ko": "가게 정보가 없습니다. 다른 조건을 시도해 보세요。",
        "zh-CN": "未找到商店。请尝试不同的条件。"
    },
    "rating_sort_message": {
        "ja": "現在地から評価の高い順番に表示します。",
        "en": "Showing restaurants sorted by rating from your current location.",
        "ko": "현재 위치에서 평점이 높은 순서로 음식점을 표시합니다.",
        "zh-CN": "按您当前位置的评分排序显示餐厅。"
    },
    "google_api_error": {
        "ja": "検索に失敗しました。しばらくしてからもう一度お試しください。",
        "en": "Search failed. Please try again later.",
        "ko": "검색에 실패했습니다. 잠시 후 다시 시도해 주세요.",
        "zh-CN": "搜索失败。请稍后再试。"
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
    items.append(QuickReplyButton(action=MessageAction(label=MESSAGES["reset"][lang], text="リセット")))
    return QuickReply(items=items)

def situation_quickreply(lang="ja"):
    items = []
    for key, trans in SITUATION_TRANSLATIONS.items():
        label = trans.get(lang, key)
        items.append(QuickReplyButton(action=MessageAction(label=label[:20], text=f"シチュエーション:{key}")))
    items.append(QuickReplyButton(action=MessageAction(label=MESSAGES["reset"][lang], text="リセット")))
    return QuickReply(items=items)

def location_quickreply(lang="ja"):
    return QuickReply(items=[
        QuickReplyButton(action=LocationAction(label=MESSAGES["send_location_btn"][lang][:20])),
        QuickReplyButton(action=MessageAction(label=MESSAGES["reset"][lang], text="リセット"))
    ])

def ask_location_message(lang="ja"):
    text = MESSAGES["send_location"][lang]
    return TextSendMessage(
        text=text,
        quick_reply=location_quickreply(lang)
    )

# -----------------------------
# Google Places 検索
# -----------------------------
def search_places(lat, lng, genre, situation, lang="ja", radius=2000, sort_by_rating=True):
    # シチュエーションとジャンルを組み合わせてキーワードを作成
    genre_data = GENRE_KEYWORDS.get(genre, {"keyword": genre, "type": ""})
    keyword = f"{genre_data['keyword']} {SITUATION_TRANSLATIONS.get(situation, {}).get(lang, situation)}"

    url = "https://maps.googleapis.com/maps/api/place/nearbysearch/json"
    params = {
        "location": f"{lat},{lng}",
        "radius": radius,
        "keyword": keyword,
        "language": lang,
        "key": GOOGLE_API_KEY
    }
    
    # typeパラメータを追加
    if genre_data["type"]:
        params["type"] = genre_data["type"]

    try:
        res = requests.get(url, params=params)
        res.raise_for_status()  # ステータスコードが200番台以外の場合に例外を発生させる
        data = res.json()
        results = data.get("results", [])
    except requests.exceptions.RequestException as e:
        print(f"Google Places API Error: {e}")
        return None  # エラー発生時はNoneを返す
    
    if sort_by_rating:
        results.sort(key=lambda r: r.get("rating", 0), reverse=True)
    else:
        results.sort(key=lambda r: math.sqrt((lat - r["geometry"]["location"]["lat"])**2 +
                                             (lng - r["geometry"]["location"]["lng"])**2))
    return results[:10]

# -----------------------------
# メッセージ作成
# -----------------------------
def create_messages(results, lat, lng, lang="ja", fallback=False, sort_by_rating=True):
    msgs = []

    if sort_by_rating and not fallback:
        msgs.append(TextSendMessage(text=MESSAGES["rating_sort_message"][lang]))
    
    if fallback:
        msgs.append(TextSendMessage(text=MESSAGES["fallback"][lang]))
    
    if results:
        for r in results[:4]:
            name = r["name"]
            addr = r.get("vicinity", "住所情報なし")
            rating = r.get("rating", "N/A")
            
            price_level_map = {1: "💲", 2: "💲💲", 3: "💲💲💲", 4: "💲💲💲💲"}
            price = price_level_map.get(r.get("price_level"), "N/A")

            distance_m = math.sqrt(
                (lat - r["geometry"]["location"]["lat"])**2 +
                (lng - r["geometry"]["location"]["lng"])**2
            ) * 111000
            walk_min = int(distance_m / 80)
            
            map_url = f"https://www.google.com/maps/dir/?api=1&origin={lat},{lng}&destination={r['geometry']['location']['lat']},{r['geometry']['location']['lng']}&travelmode=walking"
            
            msgs.append(TextSendMessage(
                text=f"🏠 {name}\n📍 {addr}\n💰 {price}\n⭐ {rating}\n🚶 {walk_min}分\n➡ {map_url}"
            ))
    else:
        msgs.append(TextSendMessage(text=MESSAGES["not_found"][lang]))
    
    last_msg = msgs[-1]
    
    if sort_by_rating:
        items = [
            QuickReplyButton(action=MessageAction(label=MESSAGES["nearby"][lang], text="近い順")),
            QuickReplyButton(action=MessageAction(label=MESSAGES["reset"][lang], text="リセット"))
        ]
    else:
        items = [
            QuickReplyButton(action=MessageAction(label=MESSAGES["rating"][lang], text="評価順")),
            QuickReplyButton(action=MessageAction(label=MESSAGES["reset"][lang], text="リセット"))
        ]
    
    last_msg.quick_reply = QuickReply(items=items)
    return msgs

# -----------------------------
# メッセージハンドラ
# -----------------------------
@handler.add(MessageEvent, message=TextMessage)
def handle_message(event):
    user_id = event.source.user_id
    text = event.message.text.strip()
    
    # リセット処理はそのまま一番上
    if text in ["リセット", "reset"]:
        user_state.pop(user_id, None)
        line_bot_api.reply_message(
            event.reply_token,
            TextSendMessage(text=MESSAGES["lang_prompt"]["ja"],
                            quick_reply=language_quickreply())
        )
        return

    lang = user_state.get(user_id, {}).get("lang", "ja")

    # ジャンル処理を最初に配置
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

    # 言語処理を次に配置
    if text.startswith("言語:"):
        lang = text.split(":")[1]
        user_state.setdefault(user_id, {})["lang"] = lang
        line_bot_api.reply_message(
            event.reply_token,
            ask_location_message(lang)
        )
        return

    # 評価順・シチュエーション処理を次に配置
    if text == "評価順" or text.startswith("シチュエーション:"):
        if text.startswith("シチュエーション:"):
            situation = text.split(":")[1]
            user_state.setdefault(user_id, {})["situation"] = situation
        
        if "lat" in user_state.get(user_id, {}) and "lng" in user_state.get(user_id, {}):
            lat = user_state[user_id]["lat"]
            lng = user_state[user_id]["lng"]
            genre = user_state[user_id].get("genre", "レストラン")
            situation = user_state[user_id].get("situation", "ワイワイ")
            
            results = search_places(lat, lng, genre, situation, lang=lang, sort_by_rating=True)
            
            if results is None:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text=MESSAGES["google_api_error"][lang]))
                return

            fallback = False
            if not results:
                fallback = True
                results = search_places(lat, lng, genre, situation, lang=lang, radius=5000, sort_by_rating=True)
                if results is None:
                    line_bot_api.reply_message(event.reply_token, TextSendMessage(text=MESSAGES["google_api_error"][lang]))
                    return

            msgs = create_messages(results, lat, lng, lang=lang, fallback=fallback, sort_by_rating=True)
            line_bot_api.reply_message(event.reply_token, msgs)
        else:
            line_bot_api.reply_message(event.reply_token, ask_location_message(lang))
        return

    # 近い順処理を次に配置
    if text == "近い順":
        if "lat" in user_state.get(user_id, {}) and "lng" in user_state.get(user_id, {}):
            lat = user_state[user_id]["lat"]
            lng = user_state[user_id]["lng"]
            genre = user_state[user_id].get("genre", "レストラン")
            situation = user_state[user_id].get("situation", "ワイワイ")
            
            results = search_places(lat, lng, genre, situation, lang=lang, sort_by_rating=False)

            if results is None:
                line_bot_api.reply_message(event.reply_token, TextSendMessage(text=MESSAGES["google_api_error"][lang]))
                return
            
            msgs = create_messages(results, lat, lng, lang=lang, sort_by_rating=False)
            line_bot_api.reply_message(event.reply_token, msgs)
        else:
            line_bot_api.reply_message(event.reply_token, ask_location_message(lang))
        return
    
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