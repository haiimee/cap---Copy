# RISE — Progress Checkpoint

> Session note: saved `2026-09-10`. Open kapag bumalik ka.

## Status: ~95% complete
- Foundation, AI/ML, Features: **done** (27-item checklist: 25 done, 2 remaining)
- Design polish: **done** (8/8)
- New features: **done** (11/11)
- Tests: **green** (47 quick + 10 ML = 57)

## Demo accounts
| Username | Password | Role |
|---|---|---|
| admin | RiseAdmin#2026 | Administrator |
| teacher1 | teacher123 | Teacher |
| guidance1 | guidance123 | Guidance |
| parent1 | parent123 | Parent (Rosa Reyes) |
| student1 | student123 | Student (Juan Reyes, LRN 136400123456) |

## Commands
- `python manage.py runserver`
- `python manage.py seed_demo_data --count 600`
- `python manage.py train_model` / `python manage.py train_model --csv <file>`
- `python manage.py run_predictions`
- `python manage.py test` (mabagal ~6-7min dahil sa ML training)

## New pages (dapat may design; restart server + Ctrl+Shift+R)
- `/insights/` — section risk, weakest subjects, intervention effectiveness
- `/students/<pk>/report/` — printable student report
- `/reports/school/` — school risk report + CSV
- `/users/` + `/users/create/` (ADMIN) — user management
- `/ml/retrain/` (staff) — CSV retrain model sa web
- `/activity/` (ADMIN) — audit log
- `/how-it-works/` — explainer para sa defense

## Important notes para sa susunod
- ACTIVE templates: `templates/` (BASE_DIR/templates) at `analytics/templates/` — HINDI `rise/templates/` (inalis na ang duplicate).
- `static/` nasa STATICFILES_DIRS na — kung wala design, hard refresh (Ctrl+Shift+R) o restart ng runserver.
- May 3 runserver pa na bukas (PID 20584, 22236, 21544) — pwede patayin para malinis.
- Model: RandomForest v1.0.0, 99.17% accuracy sa synthetic data (real data: retrain via `/ml/retrain/` o CLI).
- RuntimeWarning "naive datetime" sa RiskPrediction.predicted_at — harmless, pwede i-fix later.

## Remaining (ito ang gagawin bukas)
1. **Documentation** — README.md + `docs/requirements.docx` (requirements doc para sa defense)
2. **Deploy/demo prep** — ALLOWED_HOSTS para sa LAN/presentation, backup db.sqlite3, demo walkthrough
3. **API (pending decision)** — user tinanong kung anong API (REST/DRF, ML scoring, Import/Export) pero hindi pa napili