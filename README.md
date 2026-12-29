# VBZZ PAY — Fullstack (Website + API + Telegram Bot `@VBZzPaybot`)

## 1. ការកំណត់ `.env` និង `@BotFather`
1. ចម្លង `.env.example` ទៅ `.env` ហើយបំពេញ:
   - `BOT_TOKEN` — Token ពី `@BotFather` សម្រាប់ `@VBZzPaybot`
   - `ADMIN_ID` — Telegram ID របស់ Admin (លេខប៉ុណ្ណោះ)
   - `PUBLIC_BASE_URL` — Domain របស់វេបសាយ (ឧទាហរណ៍ `https://vbzz-pay.render.com`)
2. នៅក្នុង `@BotFather` សូមដំណើរការ `/setdomain` -> ជ្រើស `@VBZzPaybot` -> បញ្ចូល Domain វេបសាយរបស់អ្នក (`vbzz-pay.render.com`) ដើម្បីអោយ **Telegram Login Widget** ពិតប្រាកដដំណើរការ។

## 2. ការដំណើរការក្នុង Local / VPS
```bash
pip install -r requirements.txt
# Run Website + API
uvicorn server:app --host 0.0.0.0 --port 8000
# Run Telegram Bot (@VBZzPaybot)
python bot.py
```

## 3. មុខងារសំខាន់ៗដែលបានបន្ថែម
- **Telegram Bot (`@VBZzPaybot`)**: `/start`, `/setgroup` (ផ្ញើវិក្កយប័ត្រចូល Group ID ស្វ័យប្រវត្តិពេលគេបង់ប្រាក់), Inline Keyboard (`Account`, `🔑 API Key`, `មើល API ABA`, `មើល API Bakong`, `ឯកសារ API`, `ប្រវត្តិការថ្មីៗ`), និង `⚙️ ADMIN` (ស្ថិតិ, អ្នកប្រើទាំងអស់, Broadcast គ្រប់ប្រភេទ Text/Photo/Video/Voice/File/GIF/Sticker, Ban/Unban)។
- **Website Admin Panel**: បង្ហាញតែចំពោះ `ADMIN_ID` ប៉ុណ្ណោះ — ប្ដូរឈ្មោះ, ប្ដូររូបប្រូហ្វាល់, ផ្ញើសារ Broadcast, កំណត់ Upstream ABA/Bakong API Keys & Webhook Secret។
- **Strict Real QR & Exact Design**: គូរ KHQR ដូចរូបគំរូ `7847.jpg` (គ្មានឈ្មោះ `khqrpay.site` នៅលើ QR ទេ)។ ប្រសិនបើមិនទាន់បានកំណត់ API Key ប្រព័ន្ធនឹង **មិនបង្កើត QR ក្លែងក្លាយ** ឡើយ។
- **Real Telegram Login Only**: បិទមិនអោយចូលប្រើប្រាស់មុនពេល Login ជាមួយ Telegram ពិតប្រាកដ (ផ្ទៀងផ្ទាត់ HMAC-SHA256 ជាមួយ `BOT_TOKEN`)។
