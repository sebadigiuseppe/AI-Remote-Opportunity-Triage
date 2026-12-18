# 🎯 AI Remote Opportunity Triage (Streamlit + Gemini API)

An interactive, open-source **Bring-Your-Own-Key (BYOK)** web application built in Python & Streamlit that aggregates live remote job feeds and scores each listing against a candidate's profile, hard constraints, and resume strategy using Google's Gemini API.

🔗 **Live Web App:** [Launch on Streamlit Cloud](https://TU_APP_STREAMLIT.streamlit.app)  
👤 **Author:** Sebastian Di Giuseppe, PMP® · [GitHub](https://github.com/TU_USUARIO_GITHUB)

---

## Why I Built This
Job seekers—especially senior Delivery, Operations, and Technical Customer Success professionals—lose hours every day sifting through fragmented job boards only to discover hidden disqualifiers buried in job descriptions (strict US-only residency, third-language requirements, or role mismatches).

Instead of treating job hunting as manual busywork, I applied **Delivery & Operations systems thinking** to build a self-service triage tool that anyone can run in their browser or locally.

---

## Key Features
* **Self-Service Web UI (BYOK Privacy):** Visitors enter their own free Gemini API Key, target keywords, exclusion terms, and career constraints directly in the browser. Keys remain strictly in temporary `st.session_state` memory and are never persisted or shared.
* **Multi-Source Aggregation (Zero CORS Issues):** Runs server-side in Python to pull real-time openings across **Remotive API**, **Himalayas API**, **Jobicy API**, **We Work Remotely RSS**, and **RemoteJobs.lat RSS** (plus optional **Indeed** scraping via `python-jobspy` when run locally).
* **Zero-Token Pre-Filtering & Deduplication:** Filters out obvious location/role mismatches in Python before calling the LLM to maximize free-tier API quotas.
* **Fault-Tolerant LLM Routing:** Enforces a strict **30-second HTTP timeout** (`HttpOptions(timeout=30_000)`) and automatically falls back across three Gemini models (`gemini-3.5-flash-lite` → `gemini-3.8-flash` → `gemini-4-hydrogen`) during temporary demand spikes.
* **Actionable Output & Export:** Ranks matches from 1–10 with fit explanations, key talking points, and a one-click **HTML Briefing download** (`oportunidades_hoy.html`).

---

## Architecture

```mermaid
flowchart LR
    A[Remotive · Himalayas · Jobicy APIs] --> D[Python Pre-Filter & Deduplication]
    B[We Work Remotely · RemoteJobs.lat RSS] --> D
    C[Indeed via JobSpy · Local Optional] --> D
    D -->|Filtered Batches of 3| E{Gemini Fallback Chain · 30s Timeout}
    E -->|1st| F[gemini-3.5-flash-lite]
    E -->|2nd| G[gemini-3.8-flash]
    E -->|3rd| H[gemini-4-hydrogen]
    F & G & H -->|Structured JSON| I[Ranked Streamlit Cards + HTML Export]
```

---

## Run It Online (No Installation)
1. Open the live app: **[https://TU_APP_STREAMLIT.streamlit.app](https://TU_APP_STREAMLIT.streamlit.app)**
2. Get a free Google AI Studio API Key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey) (no credit card required).
3. Paste your key in the left sidebar, edit your profile/rules, and click **Search & Evaluate Opportunities**.

---

## Run It Locally (Includes Optional Indeed Scraping)
```bash
git clone https://github.com/TU_USUARIO_GITHUB/ai-job-triage-app.git
cd ai-job-triage-app
pip install -r requirements.txt

# Optional: enable Indeed scraping locally
pip install python-jobspy

streamlit run app.py
```

---

## Tech Stack
* **Frontend & Hosting:** Streamlit · Streamlit Community Cloud
* **AI Engine:** Google Gen AI SDK (`google-genai`) · Gemini Flash / Hydrogen models
* **Data Ingestion:** `requests`, `feedparser`, `python-jobspy` (optional local)