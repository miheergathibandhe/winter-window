# Winter Window

A 12-hour winter fog and PM2.5 commute planner for Indian cities. It combines Open-Meteo model forecasts with optional nearest-station OpenAQ calibration, compares time-shifted inter-city routes, and ranks commute windows. `infra/template.yaml` defines an AWS SAM deployment using API Gateway, Lambda, DynamoDB, EventBridge, and SNS.

> **Forecast notice:** Modeled hourly forecast guidance (optionally anchored to nearest OpenAQ ground station) — not a real-time road sensor reading or health/safety guarantee.

> **Deployment status:** The local API uses an in-memory cache and simulated alerts. AWS resources have not been deployed or verified from this workspace; the AWS architecture below is the deployment target, not a claim that those services are currently live.

---

## Architecture

- **Frontend:** React + Vite, configured for AWS Amplify in `amplify.yml` (interactive dual-curve SVG telemetry chart, corridor mode, India board, alert panel)
- **API & Compute:** The SAM template defines **Amazon API Gateway (HTTP API v2)** → **AWS Lambda (Python 3.12)** (`backend/src/handler.py`, zero third-party pip dependencies)
- **Data Fusion & Calibration:**
  - Parallel Open-Meteo Weather (`visibility` m→km, `wind_speed_10m`, `relative_humidity_2m`) + Air Quality (`pm2_5` ~45 km global CAMS model)
  - Optional **OpenAQ v3** nearest Indian ground station PM2.5 calibration (`OPENAQ_API_KEY`) with `0.72^h` exponential decay back to the forecast curve
- **Cache & Board:** **Amazon DynamoDB** when deployed (`pk`, `ttl` auto-expiry, city caches + `board#india` 12-city snapshot with drift deltas); local runs use in-memory cache
- **Scheduled Refresh & Alerts:** **Amazon EventBridge** (30-min schedule) + **Amazon SNS** when deployed (`POST /alerts/subscribe`, `POST /alerts/test`, and severe-window EventBridge notifications); local runs simulate alerts
- **Observability:** **Amazon CloudWatch** structured JSON telemetry logs (`mode`, `cacheHit`, `calibrationStatus`, `upstreamLatencyMs`, `totalLatencyMs`, `excludedHours`, `verdictCode`)

## Forecast Reliability

Open-Meteo provides modeled forecasts; its global CAMS PM2.5 grid is roughly 45 km, so it cannot establish street-level conditions. OpenAQ calibration is optional, depends on a nearby station and a configured API key, and does not turn the forecast into a real-time sensor reading. The commute scores are project heuristics and have not been validated through a historical forecast-versus-observation backtest. Treat results as planning guidance, not a safety guarantee.

---

## Run Locally (No AWS Account Needed)

### 1. Run backend unit tests
```powershell
python -m unittest discover -s backend/tests -v
```

### 2. Start the local Lambda API wrapper (`http://127.0.0.1:8000`)
```powershell
# Optional: set $env:OPENAQ_API_KEY="your-free-openaq-key" for live station calibration
python backend/local_server.py
```

### 3. Start the React + Vite frontend (`http://localhost:5173`)
```powershell
cd frontend
npm install
npm run dev
```

## Validate and Build with AWS SAM Locally

Winter Hacks requires AWS use, but the [official brief](https://www.wemakedevs.org/aws/winter) accepts AWS open-source tools as well as cloud services. It lists SAM CLI as a local option that does not need an AWS account. This project uses SAM CLI to validate its infrastructure template and build the Lambda package; the demo must show SAM use and the working project. A cloud deployment is optional for this route.

From the project root, validate the template and package the Lambda source:

```powershell
sam validate --template-file infra\template.yaml --region ap-south-1
sam build --template-file infra\template.yaml
```

The build output goes to `.aws-sam\build` and is ignored by Git. These commands do not deploy resources or require AWS credentials. The Lambda target remains Python 3.12; this project currently has no third-party Python dependencies. If you choose cloud deployment instead, eligible new AWS accounts may have up to $200 in credits; check current AWS terms and costs before deploying.

---

## Deploy to AWS

### Option A: AWS Console + Amplify (zero CLI required)
1. **DynamoDB:** Create table `winter-window-cache` with partition key `pk` (String), On-demand billing, and **TTL** enabled on `ttl`.
2. **Amazon SNS:** Create a Standard SNS topic `winter-window-alerts` and copy its ARN.
3. **Lambda:** Zip the contents of `backend/src/` (`handler.py`, `scoring.py`, `open_meteo.py`, `openaq.py`, `cache.py`, `alerts.py` at zip root), create a **Python 3.12** Lambda (`Handler: handler.lambda_handler`, timeout `20s`), set env vars `DYNAMODB_TABLE`, `CACHE_TTL_SECONDS=1800`, `SNS_TOPIC_ARN`, and optional `OPENAQ_API_KEY`, and grant DynamoDB `GetItem`/`PutItem` + SNS `Publish`/`Subscribe` on its IAM role.
4. **API Gateway (HTTP API):** Attach `GET /health`, `GET /cities`, `GET /forecast`, `GET /board`, `POST /alerts/subscribe`, `POST /alerts/test`, and enable CORS (`*`, `GET, POST, OPTIONS`).
5. **EventBridge:** Schedule `rate(30 minutes)` targeting Lambda with constant JSON `{"source": "aws.events", "action": "prewarm", "publishAlert": true}`.
6. **Amplify:** Connect GitHub (`amplify.yml` auto-detected) and set `VITE_API_BASE_URL` to your API Gateway Invoke URL.

### Option B: One-command AWS SAM deploy
```powershell
sam build -t infra/template.yaml
sam deploy --guided
```

`samconfig.toml` may contain deployment parameters such as the OpenAQ API key; it is ignored by Git. Never commit AWS credentials or API keys.

---

## AI Tool Disclosure (WeMakeDevs Winter Hacks)

Built during **Winter Hacks (Dec 17–20, 2026)** with assistance from an AI coding assistant for scaffolding, OpenAQ/Open-Meteo integration structure, React telemetry components, unit tests, and AWS SAM configuration. Architecture decisions and scoring thresholds are owned by the team. No live AWS deployment has been verified from this workspace.
