import json
import os
import urllib.request
from datetime import datetime

with open("config.json", "r", encoding="utf-8") as f:
    config = json.load(f)

api_key = os.environ["GEMINI_API_KEY"]
today = datetime.now().strftime("%Y-%m-%d")

prompt = f"""
برای کسب‌وکار زیر محتوای فارسی اینستاگرام تولید کن.

نام کسب‌وکار: {config['business_name']}
نوع کسب‌وکار: {config['business_type']}
آیدی اینستاگرام: {config['instagram_username']}

برای امروز {today} این موارد را آماده کن:
1. یک پست کامل شامل متن، تیتر و دعوت به اقدام
2. سه استوری متوالی با متن پیشنهادی هرکدام
3. یک سناریوی ریلز شامل ایده تصویری، متن گوینده،
   نوشته‌های روی تصویر و کپشن

محتوا باید جذاب، طبیعی، مناسب فروش و غیرتکراری باشد.
ادعاهای ساختگی درباره محصول یا خدمات مطرح نکن.
خروجی را به زبان فارسی و با قالب‌بندی خوانا بنویس.
"""

url = (
    "https://generativelanguage.googleapis.com/v1beta/"
    "models/gemini-3.8-flash:generateContent"
    f"?key={api_key}"
)

payload = {
    "contents": [{"parts": [{"text": prompt}]}]
}

request = urllib.request.Request(
    url,
    data=json.dumps(payload).encode("utf-8"),
    headers={"Content-Type": "application/json"},
    method="POST"
)

with urllib.request.urlopen(request, timeout=300) as response:
    result = json.loads(response.read().decode("utf-8"))

text = result["candidates"][0]["content"]["parts"][0]["text"]

os.makedirs("output", exist_ok=True)

with open(f"output/content-{today}.md", "w", encoding="utf-8") as f:
    f.write(text)

print("Content generated successfully.")
