# FrostWatch — Autonomous Cold-Wave & Frost Action Agent

> **Hackathon:** Winter Hacks (Bharat Builds Tour — Event 03) | WeMakeDevs × AWS Builder Center  
> **Timeline:** Dec 17 (8:00 AM IST) – Dec 20 (Midnight IST), 2026  
> **Theme:** Winter & the festive season (*"Make winter easier for someone"*)

---

## 1. Problem & Target User ("One Person, One Moment")
* **Who it's for:** Smallholder farmers in North India growing frost-sensitive winter crops (potato, mustard, peas, wheat seedlings).
* **The Moment:** 5:00 PM–8:00 PM the evening *before* a radiation frost night (typically 2:00–5:00 AM). Once frost hits at 4:00 AM, it is too late—mitigation (light irrigation, mulching, smoke/covers) must happen the evening before.
* **Why existing weather apps fail:** Farmers get generic city-level temperature numbers, not crop-specific frost risk (which depends on dew point, wind speed, and cloud cover) or actionable evening instructions in their language.

---

## 2. System Architecture (AWS Cloud + Open Source)`

```text
[React / Next.js UI on AWS Amplify]
        │
        ▼ (REST via API Gateway)
[Lambda: API Handler] ◄───► [DynamoDB: FrostWatchPlots & FrostWatchAlerts]
                                    ▲
[EventBridge Scheduler (Hourly)] ───┼──► [Lambda: Monitor + AWS Strands Agent]
                                               │
                     ┌─────────────────────────┼─────────────────────────┐
                     ▼                         ▼                         ▼
             [Open-Meteo API]         [Frost Risk Engine]         [Amazon SNS]
           (Temp, Dew Point, Wind)   (Radiation/Advection)    (SMS / Email / Alert)
                                                                         │
                                                                         ▼ (Optional)
                                                             [Amazon Polly -> S3 MP3]
```

### AWS Open-Source & 100% Free Tools Used (Zero Paid Services)
> Note: Winter Hacks explicitly scores **local/open-source AWS builds** equally with cloud deployments (*"We judge what you built, not what you spent"*). To guarantee **$0 cost**:

1. **AWS SAM CLI** (`template.yaml`) — Infrastructure-as-Code, runnable locally via `sam local` or deployable to AWS Always Free Tier.
2. **LocalStack** (listed in Winter Hacks' official Open Source toolbox) — Runs **Lambda, API Gateway, DynamoDB, EventBridge, and SNS** locally in Docker with **$0 AWS billing**.
3. **AWS Strands Agents** (AWS open-source agent framework) — Powered by a **free LLM** (local **Ollama** like `llama3.2`/`qwen2.5`, or free-tier **Google Gemini / Groq API**) instead of paid Amazon Bedrock.
4. **Open-Meteo Weather API** — 100% free, no API key required.
5. **Free Alert Delivery** — **LocalStack SNS** + free **Email (SMTP)** or **ntfy.sh / Telegram Bot** (avoiding paid Amazon SNS SMS).
6. **React + Vite Frontend** — Runs locally or deploys free on GitHub Pages / Vercel / AWS Free Tier Amplify.

*(If you also want it live on AWS Free Tier without spending anything: Lambda [1M req/mo free], DynamoDB [25 GB Always Free], EventBridge, and SNS Email [1,000/mo free] all stay within Always Free limits—just avoid SMS, Bedrock, and NAT Gateways.)*

---

## 3. Data Model (DynamoDB)

### Table 1: `FrostWatchPlots`
* **Partition Key:** `plotId` (string, UUID)
* **Attributes:** `farmerName`, `cropType` (`potato` | `mustard` | `peas` | `wheat`), `growthStage`, `lat`, `lon`, `locationName`, `contactEmailOrPhone`, `language` (`en` | `hi`), `createdAt`

### Table 2: `FrostWatchAlerts`
* **Partition Key:** `plotId` (string)
* **Sort Key:** `alertTimestamp` (ISO-8601 string)
* **Attributes:** `dateKey` (`YYYY-MM-DD`), `riskScore` (0–100), `severity` (`LOW` | `MODERATE` | `CRITICAL`), `minTempC`, `dewPointC`, `windKmh`, `actionEn`, `actionHi`, `simulated` (boolean), `deliveryStatus`

---

## 4. MVP Scope (4-Day Discipline)
> *"One feature that runs beats five that almost do."*

### Must-Have (Core Working Loop)
1. **Register a Plot:** User enters location (or picks a preset North India district), crop type, and contact.
2. **Live Frost Risk Calculation:** Fetches real hourly forecast from Open-Meteo and computes radiation frost risk.
3. **Autonomous Strands Agent Decision:** Agent inspects forecast + crop sensitivity + alert history, decides severity, and generates tailored mitigation steps.
4. **Alert Delivery + Log:** Dispatches via Amazon SNS and records in DynamoDB (preventing duplicate alerts for the same night).
5. **"Simulate Cold Wave" Button:** Injects a realistic freezing night (`minTemp: 1.2°C, dewPoint: 0.5°C, wind: 2 km/h, clear sky`) so judges can watch the entire pipeline trigger live in seconds.

### Skip for MVP (Avoid Scope Creep)
* Custom ML model training (deterministic meteorological frost index + Strands Agent reasoning is fast, accurate, and explainable).
* Complex multi-role auth / billing / admin panels.

---

## 5. Recommended Repository Structure
```text
frostwatch/
├── template.yaml                 # AWS SAM template (Lambda, API GW, DynamoDB, SNS, EventBridge)
├── backend/
│   ├── requirements.txt          # strands-agents, boto3, requests
│   ├── api_handler.py            # /plots, /alerts, /simulate endpoints
│   ├── monitor_handler.py        # EventBridge-triggered autonomous check
│   ├── frost_agent.py            # Strands Agent + meteorological tools
│   └── frost_math.py             # Dew point & radiation frost risk scoring
├── frontend/                     # React + Vite (deployed on AWS Amplify)
│   ├── src/
│   │   ├── App.tsx
│   │   ├── components/
│   │   │   ├── PlotForm.tsx
│   │   │   ├── RiskTimeline.tsx
│   │   │   └── AlertFeed.tsx
│   └── package.json
└── README.md                     # Architecture diagram, setup steps, AI tools used
```

---

## 6. 4-Day Execution Schedule (Dec 17 – Dec 20)
* **Day 1 (Thu, Dec 17):** `git init` fresh repo, set up AWS SAM `template.yaml`, deploy DynamoDB + SNS + basic `/plots` Lambda, verify Open-Meteo API integration.
* **Day 2 (Fri, Dec 18):** Build `frost_math.py` + `frost_agent.py` (Strands Agents), wire EventBridge Scheduler → Monitor Lambda → DynamoDB → SNS. Test end-to-end alert firing.
* **Day 3 (Sat, Dec 19):** Build React/Vite dashboard, deploy to AWS Amplify, implement the **"Simulate Cold Wave"** demo flow, polish UI clarity.
* **Day 4 (Sun, Dec 20):** Feature freeze by 12:00 PM IST. Record & edit **< 3 min YouTube demo video**, write `README.md` + submission writeup (including AI tools disclosure), verify YouTube link in incognito, submit before midnight IST.

---

## 7. 3-Minute Demo Video Script
* **0:00 – 0:30 | The Winter Problem:** Explain how sudden 3 AM radiation frost destroys North Indian smallholder crops and why evening action (5–8 PM) is critical.
* **0:30 – 1:45 | Live Working Demo:** Show registering a potato plot in Punjab → live Open-Meteo forecast → click **"Simulate Cold Wave"** → show the Strands Agent reasoning, SNS alert arriving, and Hindi/English mitigation card appearing in the Alert Feed.
* **1:45 – 2:35 | Where AWS Fits:** Walk through `template.yaml` and the architecture (EventBridge → Lambda + Strands Agents → DynamoDB idempotency → SNS → Amplify).
* **2:35 – 2:55 | Impact & Wrap-up:** Highlight zero-hardware cost, Free Tier efficiency, and how it scales across districts.
