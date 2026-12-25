# Califnco AI-Powered Automated Social Media Marketing System

Zero-cost (₹0) daily AI marketing automation pipeline built with **self-hosted n8n**, **WAHA (WhatsApp HTTP API)**, **Groq Llama-3.3-70B / Gemini 2.5 Flash**, **Hugging Face FLUX.1-schnell / Pollinations.ai**, **Cloudinary CDN**, **Google Sheets**, and **Meta Graph API v21.0**.

## Architecture Overview

```text
+-------------------------------------------------------------------------+
|                    LOCAL DOCKER COMPOSE STACK (₹0 Cost)                 |
|                                                                         |
|  [n8n Container (:5678)]  <-- Docker Bridge Net -->  [WAHA (:3000)]     |
+-------------------------------------------------------------------------+
            |
            v
1. Schedule Trigger (Daily 10:00 AM IST)
            |
            v
2. Google Sheets: Read 1st row where status == 'PENDING'
            |
            v
3. AI Copywriter: Groq Llama-3.3-70B (Primary) ---> Gemini 2.5 Flash (Fallback)
            |  -> Generates JSON: { image_prompt, caption, hashtags }
            v
4. AI Image Gen: HF FLUX.1-schnell (Primary) -----> Pollinations.ai (Fallback)
            |
            v
5. Cloudinary Upload + URL Transform (/f_jpg,q_90,w_1080,h_1080,c_fill/)
            |
            +------------------------------------+
            |                                    |
            v (Mandatory Instagram Flow)         v (Bonus: Fault-Isolated)
6a. POST /{IG_USER_ID}/media              6b. POST http://waha:3000/api/default/status/image
7.  Wait 15 seconds (Meta Ingestion)          (continueRegularOutput on failure)
8.  POST /{IG_USER_ID}/media_publish             |
            |                                    |
            +-----------------+------------------+
                              |
                              v
9. Merge Results -> Update Google Sheet row (status='POSTED', ig_post_id, wa_status_sent, posted_at)
```

## Project Structure

- `docker-compose.yml` — Runs `n8n` (`:5678`) and `waha` (`:3000`) in `Asia/Kolkata` timezone on a shared Docker bridge network (`califnco-net`).
- `.env.example` — Template for all free-tier API keys and Meta/Cloudinary/WAHA credentials.
- `automation/n8n-workflow.json` — Complete, import-ready n8n workflow with primary + fallback branches and fault-isolated WhatsApp Status bonus.
- `data/Califnco_Daily_Posting_Queue.csv` — 20-product water purifier queue matching the 11-column Google Sheets state machine schema.
- `scripts/validate_project.py` — Static + optional `--check-apis` diagnostic tool.
- `tests/test_workflow_and_logic.py` — Automated unit tests executing the actual n8n Code node JavaScript against mock API responses.
- `Califnco_Complete_Beginners_Guide_and_Interview_Prep.pdf` — Complete from-scratch beginner walkthrough, design decisions, troubleshooting playbook, and interview preparation guide.

## Quick Start

1. **Copy environment template:**
   ```powershell
   Copy-Item .env.example .env
   ```
   Fill in your free-tier keys in `.env` (Groq, Gemini, Hugging Face, Cloudinary, Meta Graph API).
2. **Import product queue to Google Sheets:**
   Create a Google Sheet named `Califnco_Daily_Posting_Queue` and import `data/Califnco_Daily_Posting_Queue.csv`.
3. **Start Docker stack:**
   ```powershell
   docker compose up -d
   ```
4. **Import workflow into n8n:**
   Open `http://localhost:5678`, import `automation/n8n-workflow.json`, connect your Google Sheets OAuth2 credential, paste your Google Sheet ID into both Google Sheets nodes, and **Activate** the workflow.
5. **Pair Secondary WhatsApp Number (Bonus):**
   Open `http://localhost:3000/dashboard`, start the `default` session, and scan the QR code using a **secondary** WhatsApp number (`Linked Devices`).
6. **Verify locally:**
   ```powershell
   python -m unittest discover -s tests -v
   python scripts/validate_project.py --check-apis
   ```

## Free-Tier Fallbacks & Rationale

| Role | Primary | Free-Tier Fallback | Reason |
| :--- | :--- | :--- | :--- |
| Workflow Engine | Self-hosted n8n (Docker) | Make.com (1,000 ops/mo) | Unlimited local executions & native Schedule history |
| LLM Captioning | Groq (`llama-3.3-70b-versatile`) | Gemini 2.5 Flash | Sub-second JSON mode; seamless switch on 429 rate limits |
| Image Generation | Hugging Face (`FLUX.1-schnell`) | Pollinations.ai (`1024x1024`) | Automatic error-branch fallback if HF cold-starts/queues |
| Public CDN | Cloudinary Unsigned Upload | ImgBB Free API | Cloudinary URL transforms enforce Meta-safe `1080x1080` JPEG |
