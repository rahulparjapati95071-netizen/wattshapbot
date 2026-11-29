# CBSE Class 10 AI Study Coach — 24/7 Telegram & WhatsApp Bot

Always-live cloud bot for **[CBSE Class 10 AI Study Coach](https://cbse-ai-study-coach-cbqj.vercel.app/)**, powered by `https://cbse-ai-study-coach-4g8s.onrender.com/api`.

## Recommended: Free Telegram Bot (Zero SIM / Personal Number Required)

### 1. Create Your Free Bot in 1 Minute (`@BotFather`)
1. Open Telegram and search **`@BotFather`**.
2. Send `/newbot`, choose a display name (e.g. `CBSE Class 10 AI Study Coach`) and username ending in `bot` (e.g. `cbse_class10_coach_bot`).
3. Copy the **`TELEGRAM_BOT_TOKEN`** `@BotFather` gives you.

### Instant Local Run (No Public Server Needed)
Add `TELEGRAM_BOT_TOKEN=...` to `.env` (already gitignored) and run:
```bash
python telegram_bot.py
```
This configures all slash commands + bot description automatically and starts local polling so you can test `t.me/cbse_class10_coach_bot` immediately.

### 2. Deploy 24/7 on Render (Free)
1. Open [Render Dashboard](https://dashboard.render.com) -> **New +** -> **Blueprint** (or **Web Service**) -> connect `rahulparjapati95071-netizen/wattshapbot`.
2. Add Environment Variables on Render:
   * `TELEGRAM_BOT_TOKEN` = *(token from @BotFather)*
   * `TELEGRAM_WEBHOOK_SECRET` = *(optional random secret word)*
   * `GEMINI_API_KEY` = *(optional, enables direct notebook/homework photo solving in chat)*
3. Render automatically provides `RENDER_EXTERNAL_URL`, so on startup the app registers `https://<your-render-url>/telegram/webhook` and all `/start`, `/pyq`, `/quiz`, `/notes`, `/plan`, `/app`, `/id` slash commands automatically.
4. *(Tip)* Ping `https://<your-render-url>/health` every 10–14 min via UptimeRobot (free) to keep Render awake 24/7.

### 3. Enable 6:00 AM & 6:00 PM IST Daily PYQ Broadcasts
1. Message `/id` to your new Telegram bot to get your Chat ID (or create a public Telegram Channel like `@cbse_class10_pyq`, add your bot as Admin, and use `@cbse_class10_pyq` so **all students** receive daily PYQs!).
2. In GitHub Repo **Settings -> Secrets and variables -> Actions**, add:
   * `TELEGRAM_BOT_TOKEN`
   * `TELEGRAM_CHAT_ID`

## Features Available in Chat
* Send any **Class 10 NCERT doubt** directly (Maths, Science, SST, English, Hindi, IT)
* `/start` or `/menu` — Interactive button menu + Feb 16, 2027 Board Exam countdown
* `/pyq` or `/pyq Trigonometry` — Repeated CBSE Board PYQ + solution + marking tip
* `/quiz` or `/quiz Electricity` — Section-A MCQ practice question
* `/notes Quadratic Equations` — 10-min high-yield revision notes & flashcards
* `/plan` — Today's revision target & countdown
* `/app` — Direct links to AI Tutor, Notes Studio, Visual Studio, Board Tests & Revision Planner
* **Send a Photo** — Homework/notebook question inspection
