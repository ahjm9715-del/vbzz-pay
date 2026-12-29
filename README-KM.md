# VBZZ PAY — Render backend starter

## What this package does now
- Serves the supplied VBZZ PAY HTML from an Express service.
- Adds Telegram Login Widget verification on the server (HMAC + 5-minute freshness check).
- Uses PostgreSQL for users, API-key hashes, settings and payment records.
- Adds Telegram `/start` and `/setgroup` commands and an admin-only starter menu.
- Provides authenticated API routes and admin-only statistics/user/ban/broadcast routes.
- Disables the original browser-generated fake API keys, fake QR codes and manual “Simulate Paid” action.

## ABA payment integration via KHQR PAY
This build now connects the signed-in website test flow to the KHQR PAY ABA endpoint. It creates real ABA KHQR payments through `POST https://khqrpay.site/api/v1/aba/create`, stores the provider payment ID in PostgreSQL, checks status through the provider API, and accepts signed `payment.update` webhooks. The browser never receives the KHQR PAY API key. Bakong is not enabled in this build.

Before accepting live payments:
1. Sign in to the KHQR PAY dashboard and create an API key of type **ABA**.
2. Add your ABA PayWay payment link to that ABA key in the KHQR PAY dashboard.
3. In Render → your service → Environment, set `KHQRPAY_API_KEY` to the secret key and `KHQRPAY_WEBHOOK_SECRET` to a long random secret. Do not put either value in HTML or send it in chat.
4. Set `PUBLIC_BASE_URL` to the exact public HTTPS Render URL.
5. Deploy, then test with a small amount and confirm the webhook updates the payment to Paid. The QR expires after 10 minutes.
6. Keep the receipt group configured with `/setgroup`; successful webhook confirmations are sent there.
7. Set the Telegram bot domain in BotFather and create a Render PostgreSQL database with `DATABASE_URL`.

Important: KHQR PAY API keys are merchant-level. All payments created with the configured key are routed to the ABA PayWay link attached to that key. This starter uses one server-side ABA merchant key, not separate merchant accounts for each website user. Confirm your account and the service terms before going live.

## Deploy to Render
1. Push this folder to a private Git repository.
2. Create a **Web Service** from that repository.
3. Build command: `npm install`
4. Start command: `npm start`
5. Add all variables from `.env.example` in Render Environment. Use the same bot token for `TELEGRAM_BOT_TOKEN` and `TELEGRAM_LOGIN_BOT_TOKEN`.
6. Create a Render PostgreSQL database and copy its internal connection string into `DATABASE_URL`.
7. Set `TELEGRAM_WEBHOOK_SECRET` to a long random value.
8. After deployment, register the bot webhook:
   `https://api.telegram.org/bot<BOT_TOKEN>/setWebhook?url=https://YOUR-SERVICE.onrender.com/telegram/webhook&secret_token=<WEBHOOK_SECRET>`

## Telegram setup
- In BotFather, set the domain for Telegram Login Widget to your Render hostname.
- Add `VBZzPaybot` as a bot to the receipt group and grant permission to send messages.
- Run `/setgroup` in the group as the configured admin account. This starter stores that group ID.
- `ADMIN_TELEGRAM_ID` must be the numeric Telegram user ID, not the username.

## API routes currently available
- `POST /api/auth/telegram`
- `GET /api/me`
- `POST /api/keys`, `GET /api/keys`, `DELETE /api/keys/:id`
- `GET /api/payments`
- `POST /api/v1/aba/create` (creates ABA KHQR through KHQR PAY; Telegram login required)
- `POST /api/v1/bakong/create` (not enabled)
- `GET /api/v1/payment/:id` (checks KHQR PAY status)
- `POST /khqr/webhook` (validates signed KHQR PAY callbacks)
- Admin: `GET /api/admin/stats`, `GET /api/admin/users`, `POST /api/admin/ban`, `POST /api/admin/broadcast`

## Security notes
- Do not put bank secrets, Telegram bot tokens, or signing secrets in the HTML or Git repository.
- Keep the repository private.
- Set a strong random `JWT_SECRET`.
- This is a backend starter, not a completed payment gateway. Do not accept customer money until the provider integration and webhook verification have been tested with the banks.
