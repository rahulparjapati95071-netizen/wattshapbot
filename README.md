# WhatsApp Morning Stock Market Bot

Cloud-hosted daily **6:00 AM IST** stock market briefing sent to WhatsApp using **GitHub Actions** and **CallMeBot** (no local PC required).

## One-Time Cloud Setup

1. **Activate CallMeBot on WhatsApp:**
   - Save `+34 644 91 96 80` to your phone contacts.
   - Send `I allow callmebot to send me messages` on WhatsApp.
   - Copy the `APIKEY` returned by CallMeBot.

2. **Push this repository to GitHub:**
   ```powershell
   cd C:\Users\it\whatsapp-stock-bot
   git push -u origin main
   ```

3. **Add GitHub Repository Secrets:**
   Open your GitHub repository -> **Settings** -> **Secrets and variables** -> **Actions** -> **New repository secret**:
   - `WHATSAPP_PHONE` = `919507114920`
   - `CALLMEBOT_API_KEY` = `<your CallMeBot API key>`

4. **Test in the Cloud:**
   Go to the **Actions** tab -> **Morning Stock Market WhatsApp Briefing** -> **Run workflow**.
   Afterwards, it will automatically run every morning at **6:00 AM IST** (`00:30 UTC`).
