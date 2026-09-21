# RISE — AI-Assisted Predictive Analytics for Student Academic Performance

**R**isk assessment & **I**ntervention **S**ystem for **E**arly warning
Web-Based AI-Assisted Predictive Analytics System for Student Academic Performance Analysis and Early Intervention
**Triala National High School – Senior High School**

RISE is a web application that predicts which senior high school students are at risk of academic failure and guides early intervention. It uses machine learning (scikit-learn Random Forest) on attendance, class participation, homework completion, conduct, and grade data to produce a **risk score** per student per quarter, visible to teachers, guidance counselors, parents, and students according to their role.

---

## Features

| Feature | Who uses it |
|---|---|
| Role-based dashboards (Admin, Teacher, Guidance, Parent, Student) | Everyone |
| Student master list with LRN tracking (`/students/`) | Teacher, Guidance, Admin |
| Add/edit students, grades, and student attributes | Teacher, Guidance, Admin |
| CSV import/export of student records | Teacher, Guidance, Admin |
| AI risk prediction (Random Forest) with LOW / MODERATE / HIGH risk levels | Teacher, Guidance, Admin |
| Printable per-student academic report (`/students/<pk>/report/`) | Teacher, Guidance, Admin, Parent |
| School risk report by strand and section + CSV export (`/reports/school/`) | Guidance, Admin |
| Insights: section risk, weakest subjects, intervention effectiveness (`/insights/`) | Guidance, Admin |
| Intervention recording and tracking (`/interventions/`) | Teacher, Guidance, Admin |
| Model retraining from CSV in the browser (`/ml/retrain/`) | Staff |
| Audit log of system activity (`/activity/`) | Admin |
| User management (`/users/`, `/users/create/`) | Admin |
| `/how-it-works/` explainer page | Everyone |

---

## Tech Stack

- **Backend:** Django 6.0.2 (Python 3.14)
- **Machine Learning:** scikit-learn `RandomForestClassifier`, pandas, numpy, joblib
- **Database:** SQLite (built-in, zero-config)
- **Frontend:** Server-rendered Django templates + CSS (no heavy JS framework)

No external cloud or API services are required — the ML model runs locally, keeping student records on-premise (consistent with the Data Privacy Act of 2012).

---

## Setup & Run

```bash
# 1. (Recommended) Create a virtual environment
python -m venv .venv
.venv\Scripts\activate        # Windows

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment (optional — dev defaults work out of the box)
copy .env.example .env        # Windows

# 4. Migrate and seed demo data (600 synthetic students)
python manage.py migrate
python manage.py seed_demo_data --count 600

# 5. Train the model and generate predictions
python manage.py train_model
python manage.py run_predictions

# 6. Run the server
python manage.py runserver
```

Open http://127.0.0.1:8000 and sign in.

---

## Demo Accounts

> ⚠️ **Demo-only credentials** — for the capstone demo/defense. Never use these on a real deployment.

| Username | Password | Role |
|---|---|---|
| admin | RiseAdmin#2026 | Administrator |
| teacher1 | teacher123 | Teacher |
| guidance1 | guidance123 | Guidance |
| parent1 | parent123 | Parent (Rosa Reyes) |
| student1 | student123 | Student (Juan Reyes, LRN 136400123456) |

---

## Management Commands

```bash
python manage.py seed_demo_data --count 600   # Seed synthetic students + grades + attributes
python manage.py train_model                  # Train/save Random Forest model
python manage.py train_model --csv data.csv   # Retrain from a CSV file
python manage.py run_predictions              # Generate risk predictions for current term
python manage.py test                         # Run the full test suite (slow, ~6-7 min)
python manage.py test accounts analytics      # Quick subset
```

---

## REST API (`/api/v1/`)

Minimal DRF-based API for staff roles (ADMIN, TEACHER, GUIDANCE). Authenticate with the same web session, or HTTP Basic auth.

| Endpoint | Method | Description |
|---|---|---|
| `/api/v1/students/` | GET | Paginated student list with latest prediction |
| `/api/v1/students/<pk>/` | GET | One student + latest prediction |
| `/api/v1/predictions/?risk=HIGH` | GET | Latest prediction per student, filter by `risk` (LOW/MODERATE/HIGH), sorted by probability |
| `/api/v1/school-summary/` | GET | Risk totals by risk level and by strand |
| `/api/v1/score/` | POST | Score a feature vector → `{probability, risk_level, risk_score}` |

```bash
curl -u teacher1:teacher123 http://127.0.0.1:8000/api/v1/students/
curl -u teacher1:teacher123 http://127.0.0.1:8000/api/v1/predictions/?risk=HIGH
curl -u teacher1:teacher123 -H "Content-Type: application/json" \
  -d '{"features":{"absences":2,"tardiness":1,"attendance_rate":95,"homework_completion":90,"participation":85,"conduct_grade":88,"gwa":90,"failed_subjects":0}}' \
  http://127.0.0.1:8000/api/v1/score/
# -> {"probability": 0.0, "risk_level": "LOW", "risk_score": 1.11}
```

Non-staff and anonymous clients receive HTTP 403. Tests: `analytics/test_api.py`.

---

## Machine Learning Pipeline

1. **Features** (`analytics/ml/features.py`) — 8 features per student: `absences`, `tardiness`, `attendance_rate`, `homework_completion`, `participation`, `conduct_grade`, `gwa`, `failed_subjects`.
2. **Label** — a student is labeled *at risk* when `gwa < 80` or at least one subject is below the passing grade (75).
3. **Model** — `RandomForestClassifier` (300 trees, max depth 12), stratified train/test split, 5-fold cross-validation.
4. **Output** — probability of being at risk → risk level:
   - `probability >= 0.70` → **HIGH**
   - `probability >= 0.40` → **MODERATE**
   - otherwise → **LOW**
5. **Baseline** (synthetic data): ~99.17% accuracy on 600 samples; precision 100%, recall 90–92%.
6. Live school data can be used via the web retrain page (`/ml/retrain/`) or `train_model --csv`.

---

## Project Structure

```
rise/                    # Project configuration (settings, URLs)
accounts/                # Custom User model (5 roles), auth views
analytics/               # Feature app: models, views, forms, permissions
analytics/ml/            # ML pipeline (features, dataset, train, predictor)
analytics/management/    # seed_demo_data, train_model, run_predictions commands
analytics/templates/     # App templates
templates/               # Shared/base templates
static/                  # CSS and static assets
ml_models/               # model.joblib, features.json, metrics.json (git-ignored)
docs/                    # Requirements document, architecture, demo script
```

---

## Documentation

- [Requirements Specification](docs/REQUIREMENTS.md) (+ `docs/requirements.docx` for submission)
- [System Architecture](docs/ARCHITECTURE.md)
- [Demo Walkthrough](docs/DEMO_SCRIPT.md)

---

## Note for defense

- No internet/cloud dependency; all inference is local.
- Data model and flow are explained in `docs/ARCHITECTURE.md`.
- The full test suite runs 58 tests across app features and the ML pipeline.