# Smart Roster Management System

**Datastraw Technologies – AI + Tech Internship Assessment**

A full-stack workforce scheduling, operational pod management, dynamic working-rule configuration, deterministic monthly roster generation, and real-time conflict resolution platform built with **React.js**, **Tailwind CSS**, **Recharts**, **Lucide React**, **Python Flask**, and **MongoDB**.

---

## Key Features

- **Real-Time Operations Dashboard**: Live MongoDB-backed KPIs (headcount, brands, pods, processes, working today, leaves, weekly offs, pending approvals, coverage %, conflict count), 4 interactive Recharts visualizations, and an audit activity feed.
- **Employee Management**: Full CRUD, search, multi-filter (pod, brand, process), weekly-off preferences, shift preferences, availability statuses, and detailed employee drawers (seeded with 32 realistic employees).
- **Brand & Process Management**: Manage 15+ D2C brands and 4 core processes (`CS`, `ACC`, `RET`, `NDR`), configure minimum daily coverage per process, and model the real-world **80% single-resource vs. 20% multi-resource** staffing split.
- **Operational Pod Management**: Group pod leads, specialists, backup pools, brands, and processes into accountable pods with pod-wise roster views.
- **Employee Availability & Leaves**: Manage planned leaves, sick/emergency leaves, comp-offs, public holidays, and employee preferences **independently** from brand operating calendars. Approving a leave automatically updates active rosters and flags coverage gaps.
- **Dynamic Working Rules**: Brand-level and process-level schedule rules supporting 365-day operations, daily except public holidays, Mon–Sat (Sundays & holidays off), Mon–Fri, custom weekday schedules, and staggered weekly offs.
- **Deterministic Monthly Roster Engine**: Rule-based scheduling algorithm that prioritizes mandatory constraints (approved leaves, comp-offs, operating calendars, minimum coverage) over soft preferences (preferred weekly-off day) without relying on paid external AI APIs.
- **Conflict Detection & Backup Suggestions**: Separates **Mandatory Conflicts** (blocks publishing) from **Preference Warnings**, identifies 10 distinct conflict types, ranks available backup candidates by process certification, pod match, and capacity, and supports 1-click backup reassignment + manual cell editing.
- **5 Roster Views + Export**: Company-wide, Pod-wise, Brand-wise (with daily process staffing matrix), Process-wise, and Employee-wise calendar views, plus CSV, color-coded Excel (`.xlsx`), and Print exports.

---

## Project Architecture

```text
smart-roster-management/
├── .env.example
├── .gitignore
├── README.md
├── backend/
│   ├── app.py                   # Flask app factory, CORS, health & error handlers
│   ├── config.py                # Environment variable configuration
│   ├── db.py                    # MongoDB client, index definitions, activity logger
│   ├── seed.py                  # Realistic dataset seeder (32 employees, 15 brands, 4 pods)
│   ├── requirements.txt
│   ├── Procfile                 # Production Gunicorn entrypoint
│   ├── models/
│   │   └── validators.py        # Request payload & domain validation helpers
│   ├── services/
│   │   ├── rules_helper.py      # Brand/process effective operating calendar evaluator
│   │   ├── scheduler.py         # Deterministic monthly roster generation engine
│   │   ├── validator.py         # Conflict detection & roster validation engine
│   │   ├── suggestions.py       # Backup employee scoring & recommendation engine
│   │   └── exporter.py          # CSV & styled Excel (.xlsx) roster exporter
│   ├── routes/
│   │   ├── dashboard.py         # /api/dashboard KPIs, charts & activity feed
│   │   ├── employees.py         # /api/employees CRUD & search/filter
│   │   ├── brands.py            # /api/brands CRUD & staff assignment
│   │   ├── processes.py         # /api/processes CRUD
│   │   ├── pods.py              # /api/pods CRUD & pod lead/member assignment
│   │   ├── availability.py      # /api/leaves, /api/holidays, /api/availability
│   │   ├── rules.py             # /api/rules brand & process calendar overrides
│   │   └── rosters.py           # /api/rosters generate, validate, edit, reassign, export
│   └── tests/
│       └── test_roster_system.py # 10 end-to-end pytest scenarios
└── frontend/
    ├── package.json
    ├── vite.config.js           # Dev proxy (/api -> http://127.0.0.1:5000)
    ├── tailwind.config.js
    ├── vercel.json              # SPA rewrite config for Vercel
    └── src/
        ├── api/client.js        # Centralized REST API client
        ├── components/          # Layout, Modal, StatusBadge
        └── pages/               # Dashboard, MonthlyRoster, Employees, BrandsProcesses, Pods, AvailabilityLeaves, WorkingRules
```

---

## Database Schema (MongoDB)

| Collection | Key Fields & Relationships |
|---|---|
| `pods` | `_id`, `name`, `description`, `lead_employee_id` -> `employees._id` |
| `processes` | `_id`, `name`, `code` (`CS`, `ACC`, `RET`, `NDR`), `default_min_coverage`, `color` |
| `brands` | `_id`, `name`, `pod_id` -> `pods._id`, `tier` (`single_resource` / `multi_resource`), `processes: [{ process_id, min_coverage }]` |
| `employees` | `_id`, `employee_id`, `full_name`, `email`, `contact_number`, `pod_id`, `is_pod_lead`, `is_backup_pool`, `assigned_brands[]`, `assigned_processes[]`, `weekly_off_preferences[]`, `availability_status`, `joining_date`, `shift_preference`, `max_concurrent_brands` |
| `operating_rules` | `_id`, `brand_id` -> `brands._id`, `schedule_type`, `working_days[]`, `observe_public_holidays`, `allow_staggered_offs`, `process_overrides[]` |
| `holidays` | `_id`, `date` (`YYYY-MM-DD`), `name`, `type`, `description` |
| `leaves` | `_id`, `employee_id` -> `employees._id`, `leave_type`, `start_date`, `end_date`, `reason`, `status` (`Pending`/`Approved`/`Rejected`) |
| `rosters` | `_id`, `month`, `year`, `status` (`Draft`/`Validated`/`Published`), `is_stale`, `summary{}` |
| `roster_entries` | `_id`, `roster_id`, `employee_id`, `pod_id`, `date`, `status` (`Working`/`Weekly Off`/`Leave`/`Comp-Off`/`Holiday`), `assignments: [{ brand_id, process_id, shift, is_backup }]`, `manually_edited` |
| `conflicts` | `_id`, `roster_id`, `date`, `severity` (`mandatory`/`warning`), `conflict_type`, `employee_id`, `brand_id`, `process_id`, `description`, `suggested_resolution`, `suggested_backups[]` |
| `activity_logs` | `_id`, `action`, `entity_type`, `entity_id`, `description`, `actor`, `created_at` |

---

## Local Setup & Running Instructions

### Prerequisites
- Python 3.11+
- Node.js 18+ & npm
- MongoDB running locally on `mongodb://localhost:27017` (or a MongoDB Atlas URI)

### 1. Configure Environment Variables
Copy `.env.example` to `backend/.env` (never commit `.env` files to GitHub):
```bash
cp .env.example backend/.env
```
Optionally create `frontend/.env` from `frontend/.env.example` if deploying the API on a separate domain. Locally, Vite proxies `/api` directly to `http://127.0.0.1:5000`.

### 2. Backend Setup & Database Seeding
```bash
cd backend
python -m venv venv
# Windows PowerShell: .\venv\Scripts\Activate.ps1
# macOS/Linux: source venv/bin/activate
pip install -r requirements.txt

# Seed MongoDB with 4 pods, 4 processes, 15 brands (80% single / 20% multi), 32 employees & Dec 2026 roster
python seed.py

# Start Flask API server (http://localhost:5000)
python app.py
```

### 3. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` in your browser.

### 4. Run Automated Tests
```bash
cd backend
pytest -v
```

### 5. Demonstrating the Section 12 UrbanCart Unavailability Workflow
1. Navigate to **Monthly Roster** (`http://localhost:5173/roster`) and view **December 2026**.
2. Click **"Demo: UrbanCart Leave Impact"** (or go to **Availability & Leaves** and approve an emergency leave for `EMP-001` Aarav Sharma on `2026-12-16`).
3. Observe how the system immediately marks Aarav as `Leave` on `2026-12-16`, flags all 4 affected UrbanCart processes (`CS`, `ACC`, `RET`, `NDR`) as `COVERAGE_GAP_POST_LEAVE`, ranks Pod Alpha backup specialists (e.g., `EMP-025 Varun Khanna`, `EMP-021 Karan Mehta`), and allows 1-click **"Cover All Brand Processes"** reassignment with instant roster revalidation and coverage recalculation.

---

## Public Deployment Instructions

1. **Database (MongoDB Atlas)**:
   - Create a free M0 cluster on [MongoDB Atlas](https://www.mongodb.com/atlas), add a database user, allow network access (`0.0.0.0/0` for PaaS IP ranges or specific egress IPs), and copy the `mongodb+srv://...` connection string.
   - Run `MONGO_URI="mongodb+srv://..." python seed.py` once from your local terminal to seed Atlas.
2. **Backend (Render / Railway)**:
   - Deploy the `backend/` directory as a Python web service.
   - Start command: `gunicorn app:app --bind 0.0.0.0:$PORT` (included in `backend/Procfile`).
   - Set environment variables: `MONGO_URI`, `MONGO_DB_NAME=smart_roster_db`, `SECRET_KEY`, `FLASK_ENV=production`, `CORS_ORIGINS=https://your-frontend.vercel.app`.
3. **Frontend (Vercel / Netlify)**:
   - Import the `frontend/` directory (`npm run build`, output `dist/`). `frontend/vercel.json` is preconfigured for React Router SPA rewrites.
   - Set environment variable: `VITE_API_URL=https://your-backend.onrender.com/api`.

---

## Architecture & Assessment Questions

### 1. How did you model employees, brands, processes, pods, and their relationships?
We modeled each domain entity in its own normalized MongoDB collection (`pods`, `brands`, `processes`, `employees`) linked via explicit string-serialized `ObjectId` references:
- **Pods** own a `lead_employee_id` (`employees._id`) and serve as the grouping unit (`pod_id`) for both **Brands** and **Employees**.
- **Processes** (`CS`, `ACC`, `RET`, `NDR`) are first-class reusable templates with codes and default coverage requirements.
- **Brands** reference their `pod_id` and embed a `processes` array of `{ process_id, min_coverage }`, allowing each brand to require a tailored subset of processes with brand-specific staffing minimums.
- **Employees** reference `pod_id`, `assigned_brands[]`, and `assigned_processes[]`, enabling three real-world patterns uniformly: single-brand dedicated specialists, multi-brand specialists, and cross-trained Pod Leads / Backup Pool specialists (`assigned_brands: []`, `is_backup_pool: true` or `is_pod_lead: true`).
- **Schedules (`roster_entries`)** bridge `roster_id`, `employee_id`, and `date`, storing a list of `{ brand_id, process_id, shift, is_backup }` assignments so an employee can cover multiple processes on one brand (or step in as a backup on another brand) without duplicating employee-day rows.

### 2. How does your system generate a roster and determine whether it satisfies the required constraints?
`generate_monthly_roster` (`backend/services/scheduler.py`) uses a four-stage deterministic pipeline:
1. **Hard Unavailability Pass**: Locks `Approved` leaves, `Approved` comp-offs, and `Inactive`/unavailable dates first so an unavailable employee is never scheduled to work.
2. **Fair Weekly-Off Allocation Pass**: Groups the month into ISO weeks and scores each candidate off-day per employee—awarding a preference bonus for `weekly_off_preferences` while heavily penalizing days where taking off would drop any assigned `(brand, process)` below `min_coverage`. This naturally staggers weekly offs on multi-employee brands while honoring Sunday offs on Mon–Sat brands.
3. **Operating-Day Assignment Pass**: Evaluates `get_effective_rule(brand, process_id)` and `is_operating_day(rule, date, holiday_dates)` for every `(brand, process, date)`. If a brand/process is closed for a public holiday, employees are marked `Holiday`; if active, the employee is marked `Working` with those exact operating `(brand, process)` duties.
4. **Full Validation Pass (`validate_roster`)**: Independently audits every `roster_entry` and every required `(date, brand, process)` slot against live DB state, separating **Mandatory Conflicts** (`severity: "mandatory"`, which block publishing) from **Preference Warnings** (`severity: "warning"`).

### 3. How did you handle the difference between single-resource brands and multiple-employee brands?
- **Single-resource brands (80% of portfolio, 12/15 brands)**: One dedicated specialist handles all processes configured on that brand. On `MON_SAT_EXCEPT_HOLIDAYS` brands, Sunday is cleanly a `Weekly Off`. However, if a single-resource brand has a `365_DAYS` or `DAILY_EXCEPT_HOLIDAYS` rule (like `UrbanCart` CS or `FreshBasket`), the dedicated employee still receives 1 mandatory weekly off per week, and the validator transparently surfaces the weekly-off coverage gap (or fills it from the Pod Backup Pool when `"Auto-assign Pod Backups"` is enabled).
- **Multiple-employee brands (20% of portfolio, 3/15 brands)**: Employees assigned to `StyleNest`, `BeautyBox`, and `LuxeLiving` carry staggered `weekly_off_preferences` (e.g., Sun, Wed, Fri). During weekly-off allocation, the scheduler tracks how many assigned employees remain working each day; if two employees prefer the same off-day and both taking off would breach `min_coverage`, it rotates one employee's off-day to preserve full brand coverage and emits only an advisory `PREFERENCE_MISMATCH` warning.

### 4. What happens when an employee managing all processes for a brand is unavailable on a required working day?
When an employee like `EMP-001` (Aarav Sharma, dedicated to `UrbanCart`) has an Approved Leave on a working day (`2026-12-16`):
1. The leave approval endpoint (`PUT /api/leaves/<id>` or `POST /api/leaves` with `Approved`) automatically updates the employee's `roster_entries` for those dates to `Leave` (clearing their working assignments) and triggers `validate_roster`.
2. The validator inspects every required `(UrbanCart, process)` on that date, detects `scheduled (0) < min_coverage (1)`, and records a `COVERAGE_GAP_POST_LEAVE` mandatory conflict for **each** affected operating process (`CS`, `ACC`, `RET`, `NDR`).
3. `find_backup_candidates` automatically scores and attaches top available backups (prioritizing certified same-pod Backup Pool specialists and Pod Leads with free capacity).
4. The roster is automatically prevented from being `Published` (and reverted to `Draft` if previously validated) until the manager reassigns backup coverage and revalidates.

### 5. How does your system handle conflicting requirements or insufficient staffing?
The engine never silently drops constraints or publishes an invalid schedule:
- **Constraint Priority Hierarchy**: Approved Leave / Comp-Off > Brand/Process Operating Calendar & Min Coverage > Rest Rules (<=6 consecutive days) > Employee Weekly-Off & Shift Preferences.
- **Explicit Conflict Classification**: Every unresolvable gap or rule violation is persisted in `conflicts` with `severity: "mandatory"`, the exact date/brand/process, a plain-English explanation, and actionable backup suggestions.
- **Publishing Guardrail**: `POST /api/rosters/<id>/status` rejects transitioning a roster to `Validated` or `Published` with HTTP `400` whenever `mandatory_conflicts > 0`.

### 6. Which parts of the process did you automate, and which did you leave under human control? Why?
- **Automated**: Calendar expansion, holiday/operating-rule evaluation, weekly-off staggering, initial monthly schedule generation, real-time conflict detection, post-leave impact propagation, and backup candidate ranking. These are deterministic, high-volume rule checks where manual spreadsheets are error-prone.
- **Human-Controlled**: Leave approval/rejection, choosing which backup employee covers an unplanned absence (unless `"Auto-assign Pod Backups"` is explicitly opted into), manual shift overrides, and final roster publishing. Operations managers carry accountability for client SLAs, interpersonal fairness, and cross-pod trade-offs that pure math shouldn't override without consent.

### 7. If the company doubled its team and brand count, what would you change?
1. **Constraint Solver Upgrade**: Replace greedy weekly scoring with an ILP/CP-SAT solver (e.g., Google OR-Tools) to guarantee global optimality across 60+ employees, 30+ brands, and multi-shift constraints.
2. **MongoDB Optimization**: Switch `validate_roster` and `roster_entries` writes to bulk `InsertOne`/`UpdateOne` operations (`bulk_write`), add compound covering indexes on `(roster_id, date, status)`, and paginate/stream monthly grid payloads by pod or week.
3. **Async Job Queue**: Offload full-company roster generation and Excel exports to Celery/Redis background workers with WebSocket progress updates so HTTP requests remain sub-100ms.

### 8. If you had one additional week, what would you improve first?
1. **Shift-Level Granularity & Timezone Overlap Checks**: Model explicit start/end timestamps (e.g., 07:00–16:00 vs. 13:00–22:00) so overlapping shift hours are validated down to the minute rather than shift labels.
2. **Skill Proficiency & Brand Onboarding Matrix**: Track primary vs. shadow proficiency levels per employee-brand pair so backup suggestions factor in brand-specific SOP readiness.
3. **Role-Based Auth & Employee Self-Service Portal**: Add JWT-based authentication with separate Operations Manager, Pod Lead, and Employee views for submitting leave/swap requests directly.
