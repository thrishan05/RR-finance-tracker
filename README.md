# Exora Corporate Expense Tracker
### Flask + PostgreSQL + HTML/CSS/JS

---

## What You Need First

- Python 3.9+
- PostgreSQL 13+ installed on your machine

---

## Step-by-Step Setup

### Step 1 — Install PostgreSQL

**Windows:**
Download from https://www.postgresql.org/download/windows/ and run the installer.
Default port: 5432 | Default user: postgres

**Mac (Homebrew):**
```bash
brew install postgresql
brew services start postgresql
```

**Ubuntu/Debian:**
```bash
sudo apt install postgresql postgresql-contrib
sudo systemctl start postgresql
```

---

### Step 2 — Create the Database

```bash
psql -U postgres
```
Then inside psql:
```sql
CREATE DATABASE exora_db;
\q
```

Or run the setup script (creates tables + sample data):
```bash
psql -U postgres -f setup_db.sql
```

---

### Step 3 — Set Your DB Password in app.py

Open app.py and find DB_CONFIG near the top:

```python
DB_CONFIG = {
    "host":     "localhost",
    "port":     "5432",
    "dbname":   "exora_db",
    "user":     "postgres",
    "password": "YOUR_PASSWORD_HERE",   # change this
}
```

---

### Step 4 — Install Python packages

```bash
pip install -r requirements.txt
```

---

### Step 5 — Run the app

```bash
python app.py
```

Open browser at: http://localhost:5000

---

## Project Structure

```
exora-app/
├── app.py           Flask backend + PostgreSQL
├── setup_db.sql     Run once to create tables + seed data
├── requirements.txt Python dependencies
├── README.md
└── static/
    ├── index.html   App UI
    ├── style.css    Styles
    └── app.js       Frontend logic
```

---

## Database Tables

### transactions
- id (BIGINT) — unique ID
- type (VARCHAR) — in / out / auto
- company (VARCHAR) — company or entity
- amount (NUMERIC) — transaction amount
- category (VARCHAR) — expense category
- reason (TEXT) — description
- date (DATE) — transaction date
- frequency (VARCHAR) — for auto pays
- next_due (DATE) — next payment date
- created_at (TIMESTAMP)

### companies
- id (SERIAL)
- name (VARCHAR UNIQUE)
- created_at (TIMESTAMP)

---

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /api/transactions | List all (supports ?type= and ?q=) |
| POST | /api/transactions | Add transaction |
| PUT | /api/transactions/id | Update transaction |
| DELETE | /api/transactions/id | Delete transaction |
| GET | /api/summary | KPIs and breakdowns |
| GET | /api/companies | All companies |

---

## Troubleshooting

**"password authentication failed"** — wrong password in DB_CONFIG

**"database does not exist"** — run CREATE DATABASE exora_db; in psql

**"connection refused"** — PostgreSQL is not running, start it first

**Port conflict** — change port in app.py: app.run(port=8080)
