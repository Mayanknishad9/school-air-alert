# School Air Alert

**Know tomorrow's air before the bell rings.**

Every evening at 6 PM, School Air Alert forecasts PM2.5 in Delhi during school hours the
next day (7 AM to 2 PM). It tells principals, in Hindi or English, whether assembly, PE
and break can stay outdoors.

**[Open the live site](https://main.d3a50vkyiccbtm.amplifyapp.com)** · **[See a past-day example](https://main.d3a50vkyiccbtm.amplifyapp.com/?demo=1)**

Built for the **Air track** of WeMakeDevs × AWS *Environmental Hacks*, part of the Bharat
Builds Tour 2026.

<table>
  <tr>
    <td width="33%"><img src="docs/phone-severe-day.png" alt="Forecast for a Very Poor day: assembly, PE and break all moved indoors"></td>
    <td width="33%"><img src="docs/phone-hindi.png" alt="The same forecast in Hindi"></td>
    <td><img src="docs/desktop.png" alt="The website on a laptop"></td>
  </tr>
  <tr>
    <td align="center">A Very Poor day</td>
    <td align="center">हिंदी</td>
    <td align="center">Laptop</td>
  </tr>
</table>

---

## The problem

Schools usually decide on outdoor activity on the morning itself, or by looking out of the
window. AQI apps show the air right now, or a global model forecast that misses Delhi's
worst days. By the time the air is visibly bad, children are already at assembly.

## What it does

- **Forecasts the one window that matters.** The average PM2.5 during school hours
  tomorrow, for 6 areas of Delhi, issued at 6 PM the day before.
- **Turns the number into a decision.** Tomorrow's school day is shown as a timetable:
  assembly, PE, break and home time, each marked *outdoors*, *outdoors but shorter* or
  *indoors*, following India's National Air Quality Index (NAQI) bands.
- **Sends it to the people who decide.** Principals sign up for their area and get one
  short email every evening, with the reason when there is one (for example, crop fires
  in Punjab plus north-west winds).
- **Works in Hindi and English,** on a phone.

## Results

The model was tested with blocked cross-validation by month. Each month was forecast by a
model that never saw that month or the 7 days either side of it. The data covers 2,325
station-days (one monitor on one day, weekends included) across 6 Delhi monitors, from
Feb 2025 to Oct 2026. It is not a walk-forward test: the model for a month is also trained on
later months. All numbers come from `model/cv_predictions.csv`.

| Forecast for tomorrow's school hours | Average error (µg/m³) | Right NAQI category | Bad days warned about (> 120) | Warnings that were right |
|---|---|---|---|---|
| **School Air Alert** | **19.3** | **59%** | **74%** | **80%** |
| Assuming tomorrow = today | 24.8 | 52% | 70% | 70% |
| CAMS global model | 49.3 | 28% | 22% | 26% |

**In the stubble-burning and winter season (Oct–Jan),** there were 267 station-days with
Very Poor or Severe air. School Air Alert warned about **236 of them (88%)** the evening
before, and 86% of its warnings were right. The CAMS global model warned about **79 (30%)**,
and 90% of its warnings were right: it rarely warns, but is seldom wrong when it does.

![Bad station-days warned about the evening before: School Air Alert 236 of 267, assuming tomorrow = today 222, CAMS 79](docs/results-bad-days.png)

![Forecast vs measured PM2.5 at Anand Vihar, Oct–Dec 2025: School Air Alert tracks the measured line; CAMS stays far below](docs/results-forecast-vs-measured.png)

**Example.** For 13 Nov 2025, the cross-validation model (trained without November 2025)
forecast *Very Poor* air at Alipur, Anand Vihar and R K Puram (224, 227 and 213 µg/m³). The
monitors measured *Severe*: 319, 353 and 342. It said to move indoors, but underestimated how
bad the day was.

**Limitations**
- When testing on past days, the "tomorrow's weather" inputs were the weather that actually
  happened, but the live system only has a forecast. Re-testing with realistic forecast
  errors added moved the average error from 19.3 to 19.8 (a one-off test; its script is not in
  this repository). The results above are therefore likely a little optimistic.
- CAMS values in training and testing come from Open-Meteo's archive, not from saved day-ahead
  forecasts.
- There is only one stubble-burning season in the data. Satellite fire counts did not
  measurably improve accuracy, so they are used to explain *why* a day will be bad, not as
  a claimed accuracy gain.
- Three areas use the nearest working monitor, and the site names that monitor (for
  example "North Delhi (Alipur monitor)").
- Some DPCC monitors reach OpenAQ more than a day late. When an area's monitor is more than
  6 hours behind, the forecast switches to the nearest real-time monitor that tracks it
  well (correlation of at least 0.6 over the last 30 days), calibrated to the main
  monitor's level, and the site says which monitor was used. If no nearby monitor tracks
  it that well, the area shows "No current forecast" rather than a guess
  (`scripts/find_backups.py`).
- No forecast is issued if a monitor has no usable reading in the last 6 hours, or if weather
  or CAMS inputs are missing. The website stops showing a forecast at 2 PM on its school day.
  If fire data is missing, the forecast is issued with a note saying so. No email is sent for
  an area without a forecast, so no email does not mean the air is fine.

## How it works

```mermaid
flowchart LR
    EB["EventBridge Scheduler<br/>6 PM IST daily"] --> L1["Lambda<br/>forecast_job"]
    OAQ["OpenAQ<br/>CPCB/DPCC PM2.5"] --> L1
    OM["Open-Meteo<br/>weather + CAMS forecast"] --> L1
    FIRMS["NASA FIRMS<br/>crop fires, Punjab + Haryana"] --> L1
    L1 -->|latest forecast| S3[(S3)]
    L1 -->|one alert per area| SNS["SNS<br/>filter policy per area"]
    SNS --> P["Principal's email"]
    SITE["Website<br/>Amplify Hosting"] --> API["API Gateway<br/>HTTP API"]
    API --> L2["Lambda<br/>api"]
    L2 --> S3
    L2 -->|subscribe| SNS
```

- **Model:** LightGBM, trained on log PM2.5. The inputs are PM2.5 so far today, last 6 hours,
  yesterday and the last 7 days; tomorrow's school-hours wind, boundary-layer height,
  humidity, temperature and rain; tonight's boundary layer and wind; fire counts and
  north-west wind; the CAMS forecast; and the season.
- **Serving:** the 600 trees are exported to JSON and run by a small plain-Python
  predictor (`backend/predictor.py`). It matches LightGBM to 12 decimal places, so the
  Lambda needs no ML libraries.
- **One feature pipeline:** training and the live Lambda call the same code
  (`backend/features.py`). The inputs differ in one way: training used measured weather and
  full-day fire counts, while the live job has the weather forecast and fires seen by 6 PM.
- **AWS:** Lambda, EventBridge Scheduler, S3, SNS, API Gateway and Amplify Hosting. The
  backend is defined in `template.yaml` and deployed with the **AWS SAM CLI**, an AWS
  open-source tool.

## Repository

| Path | What it is |
|---|---|
| `scripts/fetch_data.py` | Downloads about 2 years of PM2.5, weather, CAMS and fire data |
| `backend/features.py` | Feature engineering, shared by training and Lambda |
| `model/build_dataset.py` | Builds one row per station per day |
| `model/train.py` | Trains the model, runs cross-validation, writes `model/metrics.json` |
| `backend/predictor.py` | Runs the model in plain Python |
| `backend/forecast_job.py` | The daily 6 PM Lambda |
| `backend/api.py` | Website API: `/forecast`, `/stations`, `/subscribe` |
| `template.yaml` | Backend AWS infrastructure (SAM) |
| `frontend/index.html` | The website: one file, no build step |
| `scripts/publish_site.sh` | Publishes the website on AWS Amplify Hosting |

## Run it yourself

You need both free API keys. `train.py` overwrites `backend/model.json` and the files in
`model/`.

```bash
pip install requests pandas lightgbm scikit-learn
export OPENAQ_API_KEY=...   # free at explore.openaq.org
export FIRMS_MAP_KEY=...    # free at firms.modaps.eosdis.nasa.gov/api/map_key
python scripts/fetch_data.py               # data
python model/build_dataset.py              # features
python model/train.py                      # train + evaluate
python backend/forecast_job.py --dry-run   # tonight's real forecast, printed (sends nothing)
python -m unittest discover tests          # stale and missing data checks
```

### Deploy

```bash
sam build
sam deploy --stack-name school-air-alert --region ap-south-1 --resolve-s3 \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides OpenAqApiKey=... FirmsMapKey=...
bash scripts/publish_site.sh
```

## Data sources

- **PM2.5:** CPCB and DPCC monitors, via [OpenAQ](https://openaq.org).
- **Weather and CAMS forecast:** [Open-Meteo](https://open-meteo.com).
- **Crop fires:** [NASA FIRMS](https://firms.modaps.eosdis.nasa.gov) (VIIRS).
- **Categories:** India's National Air Quality Index PM2.5 bands.

## License

MIT. See [LICENSE](LICENSE).
