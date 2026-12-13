import os
import requests
import cloudinary
import cloudinary.uploader
import cloudinary.api
from flask import Flask, jsonify
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

BOT_TOKEN = os.environ.get("BOT_TOKEN")
ALLOWED_USER_ID = os.environ.get("ALLOWED_USER_ID")

cloudinary.config(
    cloud_name=os.environ.get("CLOUD_NAME"),
    api_key=os.environ.get("API_KEY"),
    api_secret=os.environ.get("API_SECRET"),
    secure=True
)

CATEGORIES = ["photo", "video", "app", "other"]

def send_tg_msg(chat_id, text):
    requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        json={"chat_id": chat_id, "text": text}
    )

def detect_category(filename, msg):
    name = filename.lower()
    if "photo" in msg or name.endswith((".jpg", ".jpeg", ".png", ".gif", ".webp")):
        return "photo"
    if "video" in msg or name.endswith((".mp4", ".mov", ".mkv", ".avi", ".webm")):
        return "video"
    if name.endswith((".apk", ".exe", ".ipa", ".dmg", ".zip", ".rar")):
        return "app"
    return "other"

def fetch_category_items(cat):
    items = []
    # Cloudinary မှာ ဓာတ်ပုံ/ဗီဒီယိုက 'image'/'video' ဖြစ်ပြီး apk/zip/other က 'raw' ဖြစ်တတ်လို့ resource_type ၃ မျိုးလုံး စစ်မည်
    for res_type in ["image", "video", "raw"]:
        try:
            res = cloudinary.api.resources(
                type="upload",
                resource_type=res_type,
                prefix=f"my_web_hub/{cat}/",
                max_results=100
            )
            for r in res.get("resources", []):
                public_id = r.get("public_id", "")
                clean_name = public_id.split("/")[-1]
                fmt = r.get("format")
                display_name = f"{clean_name}.{fmt}" if fmt and not clean_name.endswith(f".{fmt}") else clean_name
                items.append({
                    "id": public_id,
                    "url": r.get("secure_url"),
                    "name": display_name,
                    "size": r.get("bytes", 0),
                    "category": cat,
                    "created_at": r.get("created_at", "")
                })
        except Exception:
            pass
    return items

@app.route("/files", methods=["GET"])
def get_files():
    all_items = []
    for cat in CATEGORIES:
        all_items.extend(fetch_category_items(cat))
    # အသစ်တင်ထားတဲ့ ဖိုင်တွေကို အပေါ်ဆုံးမှာ ပြရန် Sort လုပ်ခြင်း
    all_items.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return jsonify(all_items)

@app.route("/webhook", methods=["POST"])
def telegram_webhook():
    from flask import request
    update = request.json
    if not update or "message" not in update:
        return "ok"

    msg = update["message"]
    chat_id = msg["chat"]["id"]
    user_id = str(msg["from"]["id"])

    if ALLOWED_USER_ID and user_id != ALLOWED_USER_ID:
        send_tg_msg(chat_id, "⛔ ခွင့်ပြုချက်မရှိပါ။")
        return "ok"

    file_id = None
    file_name = "unknown_file"
    file_size = 0

    if "photo" in msg:
        photo = msg["photo"][-1]
        file_id = photo["file_id"]
        file_size = photo.get("file_size", 0)
        file_name = f"photo_{photo['file_unique_id']}.jpg"
    elif "video" in msg:
        vid = msg["video"]
        file_id = vid["file_id"]
        file_size = vid.get("file_size", 0)
        file_name = vid.get("file_name", f"video_{vid['file_unique_id']}.mp4")
    elif "document" in msg:
        doc = msg["document"]
        file_id = doc["file_id"]
        file_size = doc.get("file_size", 0)
        file_name = doc.get("file_name", f"file_{doc['file_unique_id']}")
    else:
        send_tg_msg(chat_id, "📎 ဓာတ်ပုံ၊ ဗီဒီယို (သို့) ဖိုင်တစ်ခုခု ပို့ပေးပါ။")
        return "ok"

    send_tg_msg(chat_id, f"⏳ '{file_name}' ကို Cloud ပေါ်တင်နေပါသည်...")

    try:
        res = requests.get(f"https://api.telegram.org/bot{BOT_TOKEN}/getFile?file_id={file_id}").json()
        if not res.get("ok"):
            send_tg_msg(chat_id, "❌ ဖိုင်ကြီးလွန်းပါသည် (Bot API သည် 20MB အောက်သာ လက်ခံပါသည်)။")
            return "ok"

        tg_file_url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{res['result']['file_path']}"
        category = detect_category(file_name, msg)
        base_name = os.path.splitext(file_name)[0]

        upload_res = cloudinary.uploader.upload(
            tg_file_url,
            resource_type="auto",
            folder=f"my_web_hub/{category}",
            public_id=base_name,
            use_filename=True,
            unique_filename=True
        )

        send_tg_msg(
            chat_id,
            f"✅ Cloud ပေါ်ရောက်ပါပြီ!\n📂 Tab: {category.upper()}\n🔗 {upload_res['secure_url']}"
        )
    except Exception as e:
        send_tg_msg(chat_id, f"❌ Error: {str(e)}")

    return "ok"

@app.route("/", methods=["GET"])
def home():
    return "Telegram -> Cloudinary Hub Backend Running"

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
