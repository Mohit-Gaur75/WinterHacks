# FrostWatch — Autonomous Cold-Wave & Frost Action Agent

Built for **Winter Hacks (Bharat Builds Tour — Event 03)** by WeMakeDevs & AWS Builder Center (Dec 17–20, 2026).

---

## The Problem
Every December–January across North India, sudden nighttime **radiation frost** (clear skies, calm wind, low dew point) destroys smallholder crops—especially potato, mustard, and peas—between **2:00 AM and 5:00 AM**. By the time frost forms, it is too late. Farmers need an **autonomous agent** that evaluates crop-specific frost risk by **5:00–8:00 PM** the evening before and dispatches clear, bilingual (English + Hindi) mitigation steps.

---

## Architecture (100% Free-Tier & AWS Open-Source Stack)

```mermaid
flowchart LR
    UI["React + Vite Dashboard (Amplify / Local)"] -->|"REST API"| APIGW["API Gateway + Lambda (api_handler.py)"]
    EB["EventBridge Hourly Schedule"] -->|"Autonomous Trigger"| MON["Lambda Monitor (monitor_handler.py)"]
    APIGW --> AGENT["AWS Strands Agent (frost_agent.py)"]
    MON --> AGENT
    AGENT -->|"Hourly Temp, Dew Point, Wind, Cloud"| METEO["Open-Meteo API (Free)"]
    AGENT -->|"Idempotency & Logs"| DDB["Amazon DynamoDB (Plots & Alerts)"]
    AGENT -->|"Bilingual Alert (EN/HI)"| SNS["Amazon SNS + ntfy.sh"]
```

### AWS Services & Open-Source Tools Used
* **AWS Strands Agents** (`strands-agents`): Autonomous `@tool`-based agent (`get_plot_weather_tool`, `assess_frost_window_tool`) with optional free local **Ollama** enrichment and deterministic fallback.
* **AWS SAM CLI** (`template.yaml`): Infrastructure-as-Code defining DynamoDB tables, SNS topic, API Gateway, Lambda functions, and EventBridge hourly schedule.
* **LocalStack** (`docker-compose.yml`): Local AWS emulation for DynamoDB, SNS, Lambda, API Gateway, and EventBridge at **$0 cost**.
* **Amazon DynamoDB**: `FrostWatchPlots` & `FrostWatchAlerts` with date-level idempotency (`has_alert_for_date`) to prevent duplicate alert spam.
* **Amazon SNS + ntfy.sh**: Free alert dispatch (no paid SMS or paid Bedrock calls).

---

## Quickstart (Local Zero-Cost Mode)

### 1. Backend Setup & Tests
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -v
```

### 2. Run Full Stack Locally
```powershell
# Terminal 1: Start local API (auto-seeds 1 Ludhiana potato plot in mock AWS mode)
.\.venv\Scripts\python.exe -m backend.local_server

# Terminal 2: Start React + Vite dashboard
cd frontend
npm install
npm run dev
```
Or run `.\scripts\start_local.ps1` to launch both together, then open `http://localhost:5173`.

### 3. Optional: Run with LocalStack (Docker)
```powershell
docker compose up -d
$env:LOCALSTACK_ENDPOINT = "http://localhost:4566"
.\.venv\Scripts\python.exe -m backend.local_server
```

---

## Demo Flow (< 3 Minutes)
1. Open `http://localhost:5173` and select a North India district preset (e.g., **Ludhiana, Punjab** or **Agra, UP**).
2. Click **Live Forecast** to inspect real-time Open-Meteo overnight temperature, dew point, wind, and frost risk score.
3. Click **Simulate Cold Wave** to inject a realistic 0.6°C radiation-frost night and watch the **AWS Strands Agent** evaluate the window, log to **DynamoDB**, and dispatch a bilingual **English + Hindi** mitigation alert via **SNS**.

---

## AI Coding Tools Disclosure
In accordance with the Winter Hacks rules, AI coding assistance (Antigravity / Gemini) was used to scaffold project files, write unit tests, and review code.
