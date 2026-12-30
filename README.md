# SOIL WHISPERER

> **Listen to Your Soil. Grow a Better Future.**

**Soil Whisperer** is a full-stack Smart Agriculture and AI-powered Farming Assistance Platform built with Flask, SQLAlchemy, Scikit-learn, Bootstrap 5, and Chart.js. It combines reference evapotranspiration modeling (**Blaney-Criddle ETo**), **Random Forest** crop and irrigation prediction, live weather integration, soil health diagnostics, fertilizer guidance, crop rotation planning, FAO growth-stage harvest estimation, farming history analytics, and downloadable CSV/PDF reports.

---

## Live Preview

- **Deployed URL**: https://soil-whisperer-hjin55ulna-el.a.run.app *(Google Cloud Run Starter Tier, `asia-south1`)*
- **Demo Account**: `demo@soilwhisperer.com` / `DemoFarm123!` *(clearly labeled `demo_sample` data; you can also register your own account — note that preview SQLite storage at `/tmp/soil_whisperer.db` resets on container restarts)*

---

## Problem Statement

Many small and medium-scale farmers rely on guesswork, fixed watering schedules, or isolated visual observations. This leads to over- or under-irrigation, unnecessary electricity and water usage, nutrient imbalance, preventable crop stress, and inconsistent harvest planning.

## Objectives

1. Provide a unified, accessible web dashboard helping farmers make data-informed irrigation, crop, and nutrient decisions.
2. Pair **Blaney-Criddle evapotranspiration (ETo)** physics with **Random Forest** machine learning for dynamic irrigation scheduling.
3. Offer honest, transparent model evaluations, probability-based recommendations, and clear labeling of measurement sources (`Manual Lab Test`, `IoT Sensor Reading`, `Demonstration Sample`).
4. Keep every farmer's data securely isolated using hashed passwords, CSRF protection, and SQLAlchemy ORM.

---

## Key Features

- **Authentication & User Management**: Registration (with duplicate-email prevention and strong-password validation), PBKDF2-SHA256 password hashing, login with Remember Me, secure logout, profile & farm location editing, password updates, and notification preferences.
- **Farmer Dashboard**: Personalized welcome banner, live weather summary, 6 linked overview KPI cards, quick actions, 6 Chart.js analytics charts powered by real stored DB records, and rule-based in-app alerts.
- **ML Crop Recommendation**: Random Forest classifier across 22 crops using N, P, K, pH, temperature, humidity, rainfall, and soil type; returns authentic `predict_proba()` rankings with feature-level explanations and one-click *Add to My Crops*.
- **Soil Health Analysis**: ICAR/FAO threshold-based nutrient scoring, pH interpretation, deficiency detection, improvement guidance, matching crops, Chart.js nutrient bar chart, and explicit source attribution.
- **Smart Irrigation Prediction**: Blaney-Criddle ETo calculation + Random Forest classifier (`watering_required`) + regressor (`recommended_water_mm`), optional live weather auto-fill, unknown-crop warning handling, suggested watering window, and farmer irrigation action logging (`IrrigationHistory`).
- **Weather Integration**: Server-side integration for **OpenWeatherMap**, **WeatherAPI.com**, and **Open-Meteo** (no key required) with TTL caching, timestamp/source attribution, graceful offline handling, and snapshot history.
- **Fertilizer Recommendation Guide**: Growth-stage-aware nutrient status bars and fertilizer *category* guidance with safety precautions. Intentionally withholds exact synthetic dosages when a verified soil lab test is not confirmed.
- **Crop Rotation Planner**: Botanical family rotation, legume nitrogen restoration, root-depth diversity, visual 3-cycle timeline, and saved rotation history.
- **Harvest Time Prediction**: FAO Table 3/4 crop growth stage durations (from the *Soil Whisperer IEEE Paper*) with cool/warm/water-stress notes, visual 4-stage timeline bar, and field harvest readiness checklist.
- **Farming History & Reports**: Weekly/monthly summary statistics, tabbed CRUD history views, UTF-8 CSV exports (6 categories), and styled ReportLab PDF farming reports.
- **In-App Notifications**: Rule-based alerts for rainfall, extreme heat, strong winds, soil nutrient warnings, irrigation reminders, and upcoming harvests. *(Does not claim SMS/email delivery without a configured external messaging gateway.)*

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | HTML5, CSS3, Bootstrap 5.3, JavaScript, Chart.js 4.4, Font Awesome 6.5 |
| **Backend** | Python 3.10+, Flask 3, Flask-SQLAlchemy, Flask-Login, Flask-WTF, Flask-Migrate |
| **Machine Learning** | Pandas, NumPy, Scikit-learn (Random Forest Classifier & Regressor), Joblib |
| **Database** | SQLite (default local dev) — SQLAlchemy ORM ready for PostgreSQL / MySQL |
| **Weather APIs** | Open-Meteo (default, no key required), OpenWeatherMap, WeatherAPI.com |
| **Reports & Testing** | ReportLab (PDF), CSV stdlib, Pytest |

---

## System Architecture

```mermaid
flowchart LR
    Farmer["Farmer Browser\n(Bootstrap 5 + Chart.js)"] --> Flask["Flask App Factory\n(Auth / Dashboard / Agriculture Blueprints)"]
    Flask --> DB["SQLAlchemy ORM\n(SQLite / PostgreSQL / MySQL)"]
    Flask --> ML["Saved Joblib ML Pipelines\n(Crop RF + Irrigation RF + Blaney-Criddle ETo)"]
    Flask --> WX["Weather Service\n(TTL Cache + Open-Meteo / OWM / WeatherAPI)"]
    Flask --> RPT["Report Service\n(CSV & ReportLab PDF)"]
    Scripts["Offline Scripts\n(generate_datasets.py / train_models.py)"] --> Datasets["datasets/\n(crops.csv, ml11.csv, crop_catalog.json)"]
    Datasets --> ML
```

---

## Project Structure

```text
Soil-Whisperer/
├── app/
│   ├── __init__.py              # Flask app factory, security headers, error handlers
│   ├── extensions.py            # SQLAlchemy, LoginManager, CSRFProtect, Migrate
│   ├── models.py                # 12 relational SQLAlchemy models
│   ├── auth/                    # Registration, login, logout, profile, settings
│   ├── dashboard/               # Landing page, dashboard, Chart.js API, notifications
│   ├── agriculture/             # Crop ML, soil, irrigation, fertilizer, rotation, harvest, weather, reports
│   ├── services/                # Weather, soil, recommendation, notification, report services
│   ├── ml/                      # Offline training, CropRecommender, IrrigationPredictor
│   ├── templates/               # Responsive Jinja2 templates
│   └── static/                  # CSS design system, JS helpers, Chart.js, SVG logo
├── datasets/                    # crop_catalog.json, crops.csv, ml11.csv, README.md
├── scripts/                     # generate_datasets.py, train_models.py, seed_demo_data.py
├── tests/                       # Pytest test suite (auth, security, ML, modules, weather, reports)
├── instance/                    # Local SQLite database (gitignored)
├── migrations/                  # Alembic migrations directory
├── config.py                    # Development / Testing / Production configs
├── run.py                       # Application entry point
├── requirements.txt
├── pytest.ini
├── .env.example
├── .gitignore
├── CONTRIBUTING.md
├── LICENSE
└── README.md
```

---

## Installation & Setup

### Windows (VS Code / PowerShell)

```powershell
git clone <your-repo-url>
cd Soil-Whisperer
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

### Linux / macOS

```bash
git clone <your-repo-url>
cd Soil-Whisperer
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

---

## Environment Configuration (`.env`)

Copy `.env.example` to `.env` and adjust as needed (never commit `.env`):

```env
FLASK_ENV=development
SECRET_KEY=replace-with-a-long-random-secret-key
DATABASE_URL=sqlite:///instance/soil_whisperer.db

# Weather API: open-meteo (free, no key), openweathermap, or weatherapi
WEATHER_PROVIDER=open-meteo
OPENWEATHER_API_KEY=
WEATHERAPI_KEY=
ENABLE_OPEN_METEO_FALLBACK=true
WEATHER_CACHE_TTL_SECONDS=900
```

To use **OpenWeatherMap** or **WeatherAPI.com**, set `WEATHER_PROVIDER=openweathermap` (or `weatherapi`) and supply your key in `.env`. Keys are never exposed to frontend JavaScript.

---

## Dataset Generation & ML Model Training

The Flask app **never trains models at startup or per request**. Train once offline to save `.joblib` models in `app/ml/saved_models/`:

```bash
# 1. Regenerate starter agronomic datasets (optional — datasets/ are included)
python scripts/generate_datasets.py

# 2. Train & evaluate Crop Recommendation and Smart Irrigation models
python scripts/train_models.py
```

### Provenance & Transparency Note
The original `crops.csv` and `ml11.csv` files were not bundled with the source documents, so `scripts/generate_datasets.py` generates reproducible starter datasets grounded in FAO-56 / *Soil Whisperer IEEE Paper* Tables 3–4 and Blaney-Criddle ETo. See [`datasets/README.md`](datasets/README.md) for instructions on plugging in your own real-world agricultural CSV datasets.

### Sample Held-Out Test Metrics (Starter Datasets)
- **Crop Recommendation (Random Forest, 22 crops, 2,200 rows)**: Test Accuracy `60.7%` | Macro F1 `60.1%` *(realistic overlap across similar vegetable/grain NPK & climate niches; top-3 recommendations with authentic model probabilities are shown)*
- **Smart Irrigation Classifier (Random Forest, 3,200 rows)**: Test Accuracy `94.1%` | Precision `92.0%` | Recall `97.7%` | F1 `94.8%` | ROC-AUC `0.9918`
- **Smart Irrigation Depth Regressor**: MAE `2.24 mm` | RMSE `2.79 mm` | R² `0.8676`

---

## Database Setup & Optional Demo Seed

Tables are automatically created in SQLite (`instance/soil_whisperer.db`) on first launch.

To optionally seed a clearly labeled demonstration farmer account (`demo@soilwhisperer.com` / `DemoFarm123!`):

```bash
python scripts/seed_demo_data.py
```

All seeded soil readings are tagged `demo_sample` so they are never confused with real field measurements.

---

## Running the Application

```bash
python run.py
```

Open `http://127.0.0.1:5000` in your browser.

---

## Running Automated Tests

```bash
pytest -v
```

Tests run against an isolated in-memory SQLite database and cover registration/login/password hashing, CSRF protection, cross-user isolation, Blaney-Criddle ETo accuracy, saved ML model inference and unknown-crop warnings, all agriculture modules, mocked weather API caching/failures, CSV & PDF exports, and all 13 sidebar navigation destinations.

---

## Screenshots

> Add your screenshots here after launching locally (e.g., `docs/screenshots/dashboard.png`, `docs/screenshots/irrigation.png`).

- *Landing Page* — *(screenshot placeholder)*
- *Farmer Dashboard & Analytics Charts* — *(screenshot placeholder)*
- *Smart Irrigation & Blaney-Criddle ETo* — *(screenshot placeholder)*
- *Crop Recommendation & Soil Health Analysis* — *(screenshot placeholder)*

---

## Future Enhancements

Based on the **Soil Whisperer** research roadmap (IEEE Paper, Patent Draft & Yukthi Innovation Challenge):
- Live **ESP32 + Capacitive Soil Moisture + DHT22** IoT telemetry ingestion API with solar-powered pump relay control.
- Multi-depth soil moisture tracking (surface, 6 cm, 18 cm, 54 cm).
- Multilingual regional language UI and voice alert delivery.
- SMS / WhatsApp alert gateway integration when an external provider is configured.
- PostgreSQL production migration with Alembic migrations and Docker Compose deployment.

---

## Contributors

- Soil Whisperer Project Team (Sri Manakula Vinayagar Engineering College — YUKTI Innovation Challenge 2025 & AICTE Productization Fellowship)
- Open to community contributions — see [`CONTRIBUTING.md`](CONTRIBUTING.md).

## License

Licensed under the [MIT License](LICENSE).
