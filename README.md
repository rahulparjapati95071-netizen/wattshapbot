# CBSE Class 10 AI Study Coach — 24/7 WhatsApp Bot

Always-live WhatsApp Cloud API bridge for **[CBSE Class 10 AI Study Coach](https://cbse-ai-study-coach-cbqj.vercel.app/)**, connected to `https://cbse-ai-study-coach-4g8s.onrender.com/api`.

## Features on WhatsApp (24/7 Cloud)

* **Ask Any NCERT Doubt:** Send any Class 10 Math, Science, SST, English, Hindi, or IT question directly on WhatsApp and get formatted step-by-step board solutions.
* **Commands:**
  * `menu` / `hi` — Interactive command list + CBSE 2027 Board Exam countdown
  * `pyq` / `pyq <topic>` — Repeated CBSE Board PYQ + solution + marking tip
  * `quiz` / `quiz <topic>` — Section-A MCQ practice question
  * `notes <chapter>` — 10-min high-yield revision notes & flashcards
  * `plan` — Daily study target & countdown
  * `app` — Direct links to AI Tutor, Notes Studio, Visual Studio, Board Tests & Revision Planner
* **Homework Photo Inspection:** Send a notebook/question photo on WhatsApp (uses `GEMINI_API_KEY` when configured, or links directly to `/notes-studio` Homework Scanner).
* **Scheduled 6:00 AM & 6:00 PM IST Daily PYQ Booster:** GitHub Actions workflow `.github/workflows/daily_study_coach.yml` sends daily repeated PYQs & countdowns without your PC being on.

## 24/7 Cloud Deployment Steps

### 1. Deploy Webhook Server on Render (Always Live)
1. Push this repository to GitHub (`origin main`).
2. Open [Render Dashboard](https://dashboard.render.com) -> **New +** -> **Blueprint** (or **Web Service**) and connect `rahulparjapati95071-netizen/wattshapbot`.
3. Render reads `render.yaml` automatically (`uvicorn app:app --host 0.0.0.0 --port $PORT`).
4. Add Environment Variables in Render:
   * `WHATSAPP_VERIFY_TOKEN` = any secret word you choose (e.g. `cbse_coach_2027`)
   * `WHATSAPP_ACCESS_TOKEN` = from Meta Developer App -> WhatsApp -> API Setup
   * `WHATSAPP_PHONE_NUMBER_ID` = from Meta Developer App -> WhatsApp -> API Setup
   * `WHATSAPP_APP_SECRET` = *(optional, recommended)* Meta App Settings -> Basic -> App Secret
   * `GEMINI_API_KEY` = *(optional)* for WhatsApp homework photo solving

### 2. Connect Meta WhatsApp Cloud API Webhook
1. Open [Meta for Developers](https://developers.facebook.com/) -> Create App -> **Business** -> Add **WhatsApp**.
2. Go to **WhatsApp -> Configuration -> Webhook -> Edit**:
   * **Callback URL:** `https://<your-render-service>.onrender.com/webhook`
   * **Verify token:** same value as `WHATSAPP_VERIFY_TOKEN`
3. Click **Verify and save**, then click **Manage** and subscribe to **`messages`**.
4. *(Tip)* Set a free UptimeRobot ping every 10–14 minutes on `https://<your-render-service>.onrender.com/health` so Render free tier stays warm 24/7.

### 3. Enable 6:00 AM & 6:00 PM IST Daily PYQ Push (Optional)
In GitHub Repo **Settings -> Secrets and variables -> Actions**, add:
* `WHATSAPP_ACCESS_TOKEN`
* `WHATSAPP_PHONE_NUMBER_ID`
* `DEFAULT_RECIPIENT_PHONE` (`919507114920`)
* `WHATSAPP_TEMPLATE_NAME` *(optional approved Meta template for outside-24h delivery)*
* `WHATSAPP_TEMPLATE_LANG` (`en`)
