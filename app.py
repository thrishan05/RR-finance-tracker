"""
Exora Corporate Expense Tracker — Flask + PostgreSQL Backend
============================================================
Setup:
    1. pip install flask psycopg2-binary
    2. Create database: createdb exora_db
    3. Edit DB_CONFIG below (or set environment variables)
    4. python app.py
"""

import os
import time
import datetime
import threading
import webbrowser
import psycopg2
import psycopg2.extras
from flask import Flask, request, jsonify, send_from_directory, session, redirect, make_response

app = Flask(__name__, static_folder=".", static_url_path="")
# Use a random key so every time you restart the server, it forces the login page to appear first
app.secret_key = os.getenv("SECRET_KEY") or os.urandom(24)

# ── Prevent browsers from caching old redirects ─────────
@app.after_request
def add_header(r):
    r.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    r.headers["Pragma"] = "no-cache"
    r.headers["Expires"] = "0"
    return r

# Admin credentials (set via env vars in production)

ADMIN_USER = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASS = os.getenv("ADMIN_PASSWORD", "Exora@2026")

# ── Database Config ────────────────────────────────────────────
DATABASE_URL = os.getenv("DATABASE_URL")   # Render provides this automatically

# Local fallback using individual env vars
DB_CONFIG = {
    "host":     os.getenv("DB_HOST",     "localhost"),
    "port":     os.getenv("DB_PORT",     "5432"),
    "dbname":   os.getenv("DB_NAME",     "exora_db"),
    "user":     os.getenv("DB_USER",     "postgres"),
    "password": os.getenv("DB_PASSWORD", "Thrishan@05"),
}


# ── DB Helpers ─────────────────────────────────────────────
def get_db():
    if DATABASE_URL:
        return psycopg2.connect(DATABASE_URL, sslmode="require")
    return psycopg2.connect(**DB_CONFIG)


def init_db():
    """Create all tables and indexes on first run."""
    sql = """
    CREATE TABLE IF NOT EXISTS companies (
        id         SERIAL PRIMARY KEY,
        name       VARCHAR(255) UNIQUE NOT NULL,
        created_at TIMESTAMP DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS transactions (
        id          BIGINT PRIMARY KEY,
        type        VARCHAR(10)    NOT NULL CHECK (type IN ('in', 'out', 'auto')),
        company     VARCHAR(255)   NOT NULL,
        amount      NUMERIC(15,2)  NOT NULL CHECK (amount > 0),
        category    VARCHAR(100)   DEFAULT 'Uncategorized',
        reason      TEXT           NOT NULL,
        date        DATE           NOT NULL,
        frequency   VARCHAR(20),
        next_due    DATE,
        created_at  TIMESTAMP      DEFAULT NOW()
    );

    CREATE INDEX IF NOT EXISTS idx_tx_type    ON transactions(type);
    CREATE INDEX IF NOT EXISTS idx_tx_company ON transactions(company);
    CREATE INDEX IF NOT EXISTS idx_tx_date    ON transactions(date DESC);
    CREATE INDEX IF NOT EXISTS idx_tx_cat     ON transactions(category);
    """
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
        conn.commit()
        print("  ✓  Tables ready")
    except Exception as e:
        conn.rollback()
        print(f"  ✗  DB init failed: {e}")
        raise
    finally:
        conn.close()


# ── Pages ─────────────────────────────────────────────
@app.route("/")
def login_page():
    # If already logged in, skip to dashboard
    if session.get("logged_in"):
        return redirect("/dashboard")
    return send_from_directory(".", "login.html")


@app.route("/dashboard")
def index():
    if not session.get("logged_in"):
        return redirect("/")
    return send_from_directory(".", "index.html")


# ── API ────────────────────────────────────────────────────
@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.json or {}
    if data.get("username") == ADMIN_USER and data.get("password") == ADMIN_PASS:
        session["logged_in"] = True
        session["username"] = ADMIN_USER
        return jsonify({"success": True})
    return jsonify({"success": False, "error": "Invalid credentials"}), 401


@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"success": True})


# ── API: GET all transactions ──────────────────────────────────
@app.route("/api/transactions", methods=["GET"])
def get_transactions():
    tx_type = request.args.get("type", "")
    company = request.args.get("company", "")
    q       = request.args.get("q", "")

    conditions, params = [], []

    if tx_type and tx_type != "all":
        conditions.append("type = %s")
        params.append(tx_type)

    if company:
        conditions.append("LOWER(company) LIKE %s")
        params.append(f"%{company.lower()}%")

    if q:
        conditions.append("(LOWER(company) LIKE %s OR LOWER(reason) LIKE %s OR LOWER(category) LIKE %s)")
        params += [f"%{q.lower()}%"] * 3

    where = "WHERE " + " AND ".join(conditions) if conditions else ""
    sql   = f"SELECT * FROM transactions {where} ORDER BY id DESC"

    conn = get_db()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, params)
            rows = [dict(r) for r in cur.fetchall()]
        # Convert dates/decimals to strings for JSON
        for r in rows:
            r["amount"] = float(r["amount"])
            if r.get("date"):      r["date"]     = r["date"].isoformat()
            if r.get("next_due"):  r["next_due"]  = r["next_due"].isoformat()
            if r.get("created_at"):r["created_at"]= r["created_at"].isoformat()
        return jsonify(rows)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()


# ── API: POST new transaction ──────────────────────────────────
@app.route("/api/transactions", methods=["POST"])
def add_transaction():
    data = request.json or {}

    # Validate required fields
    for field in ["company", "amount", "type"]:
        if not data.get(field):
            return jsonify({"error": f"Missing field: {field}"}), 400

    if data["type"] not in ("in", "out", "auto"):
        return jsonify({"error": "type must be in / out / auto"}), 400

    try:
        amount = float(data["amount"])
        if amount <= 0:
            raise ValueError
    except (ValueError, TypeError):
        return jsonify({"error": "Amount must be a positive number"}), 400

    tx_date  = data.get("date") or datetime.date.today().isoformat()
    tx_id    = int(time.time() * 1000)

    conn = get_db()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            # Save company name (ignore if duplicate) first to satisfy any foreign keys
            cur.execute(
                "INSERT INTO companies (name) VALUES (%s) ON CONFLICT (name) DO NOTHING",
                (data["company"].strip(),)
            )

            cur.execute("""
                INSERT INTO transactions
                    (id, type, company, amount, category, reason, date, frequency, next_due)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                RETURNING *
            """, (
                tx_id,
                data["type"],
                data["company"].strip(),
                amount,
                data.get("category", "Uncategorized"),
                data.get("reason", "").strip(),
                tx_date,
                data.get("frequency"),
                data.get("next_due"),
            ))
            row = dict(cur.fetchone())
        conn.commit()

        # Serialize for JSON
        row["amount"] = float(row["amount"])
        if row.get("date"):      row["date"]     = row["date"].isoformat()
        if row.get("next_due"):  row["next_due"]  = row["next_due"].isoformat()
        if row.get("created_at"):row["created_at"]= row["created_at"].isoformat()

        return jsonify(row), 201

    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()


# ── API: DELETE transaction ────────────────────────────────────
@app.route("/api/transactions/<int:tx_id>", methods=["DELETE"])
def delete_transaction(tx_id):
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM transactions WHERE id=%s RETURNING id", (tx_id,))
            deleted = cur.fetchone()
        conn.commit()
        if not deleted:
            return jsonify({"error": "Not found"}), 404
        return jsonify({"success": True})
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()


# ── API: PUT update transaction ────────────────────────────────
@app.route("/api/transactions/<int:tx_id>", methods=["PUT"])
def update_transaction(tx_id):
    data    = request.json or {}
    allowed = ["company", "amount", "category", "reason", "date", "type", "frequency", "next_due"]
    sets, params = [], []

    for key in allowed:
        if key in data:
            sets.append(f"{key} = %s")
            params.append(data[key])

    if not sets:
        return jsonify({"error": "Nothing to update"}), 400

    params.append(tx_id)
    conn = get_db()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            if "company" in data:
                cur.execute(
                    "INSERT INTO companies (name) VALUES (%s) ON CONFLICT (name) DO NOTHING",
                    (data["company"].strip(),)
                )

            cur.execute(
                f"UPDATE transactions SET {', '.join(sets)} WHERE id=%s RETURNING *",
                params
            )
            row = cur.fetchone()
        conn.commit()
        if not row:
            return jsonify({"error": "Not found"}), 404

        row = dict(row)
        row["amount"] = float(row["amount"])
        if row.get("date"):      row["date"]     = row["date"].isoformat()
        if row.get("next_due"):  row["next_due"]  = row["next_due"].isoformat()
        if row.get("created_at"):row["created_at"]= row["created_at"].isoformat()
        return jsonify(row)
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()


# ── API: Summary / KPIs ────────────────────────────────────────
@app.route("/api/summary", methods=["GET"])
def get_summary():
    conn = get_db()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:

            # Overall totals
            cur.execute("""
                SELECT
                    COUNT(*)                                           AS total_transactions,
                    COALESCE(SUM(amount) FILTER(WHERE type='in'),  0) AS inflow,
                    COALESCE(SUM(amount) FILTER(WHERE type='out'), 0) AS outflow,
                    COALESCE(SUM(amount) FILTER(WHERE type='auto'),0) AS autopay,
                    COUNT(*) FILTER(WHERE type='in')                   AS in_count,
                    COUNT(*) FILTER(WHERE type='out')                  AS out_count,
                    COUNT(*) FILTER(WHERE type='auto')                 AS auto_count
                FROM transactions
            """)
            t = dict(cur.fetchone())

            balance = float(t["inflow"]) - float(t["outflow"]) - float(t["autopay"])

            # Category breakdown
            cur.execute("""
                SELECT category, SUM(amount)::float AS total
                FROM transactions
                GROUP BY category
                ORDER BY total DESC
            """)
            categories = {r["category"]: float(r["total"]) for r in cur.fetchall()}

            # Monthly trend (last 12 months)
            cur.execute("""
                SELECT
                    TO_CHAR(date,'YYYY-MM') AS month,
                    type,
                    SUM(amount)::float      AS total
                FROM transactions
                WHERE date >= CURRENT_DATE - INTERVAL '12 months'
                GROUP BY month, type
                ORDER BY month
            """)
            monthly = {}
            for r in cur.fetchall():
                m = r["month"]
                if m not in monthly:
                    monthly[m] = {"in": 0, "out": 0, "auto": 0}
                monthly[m][r["type"]] = float(r["total"])

        return jsonify({
            "total_transactions": int(t["total_transactions"]),
            "inflow":   float(t["inflow"]),
            "outflow":  float(t["outflow"]),
            "autopay":  float(t["autopay"]),
            "balance":  round(balance, 2),
            "in_count": int(t["in_count"]),
            "out_count":int(t["out_count"]),
            "auto_count":int(t["auto_count"]),
            "categories": categories,
            "monthly":    monthly,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()


# ── API: Companies ─────────────────────────────────────────────
@app.route("/api/companies", methods=["GET"])
def get_companies():
    conn = get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT name FROM companies ORDER BY name")
            return jsonify([r[0] for r in cur.fetchall()])
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        conn.close()


# ── Auto Pay Processor ─────────────────────────────────────────
FREQ_DELTA = {
    "Weekly":    datetime.timedelta(weeks=1),
    "Monthly":   None,   # handled specially
    "Quarterly": None,
    "Annually":  None,
}

def advance_date(d: datetime.date, frequency: str) -> datetime.date:
    """Advance next_due by one period based on frequency."""
    freq = (frequency or "Monthly").strip().capitalize()
    if freq == "Weekly":
        return d + datetime.timedelta(weeks=1)
    elif freq == "Monthly":
        # Same day next month (clamped to last day if needed)
        month = d.month + 1 if d.month < 12 else 1
        year  = d.year + (1 if d.month == 12 else 0)
        day   = min(d.day, [31,29 if year%4==0 else 28,31,30,31,30,31,31,30,31,30,31][month-1])
        return datetime.date(year, month, day)
    elif freq == "Quarterly":
        month = d.month + 3
        year  = d.year + (month - 1) // 12
        month = (month - 1) % 12 + 1
        day   = min(d.day, [31,29 if year%4==0 else 28,31,30,31,30,31,31,30,31,30,31][month-1])
        return datetime.date(year, month, day)
    elif freq == "Annually":
        try:
            return d.replace(year=d.year + 1)
        except ValueError:  # Feb 29 on non-leap year
            return d.replace(year=d.year + 1, day=28)
    return d + datetime.timedelta(days=30)


def process_autopay():
    """Check all auto-pay schedules; fire any that are due today or overdue."""
    today = datetime.date.today()
    conn = get_db()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("""
                SELECT * FROM transactions
                WHERE type = 'auto'
                  AND next_due IS NOT NULL
                  AND next_due <= %s
            """, (today,))
            due = cur.fetchall()

        fired = 0
        for sched in due:
            new_id   = int(time.time() * 1000)
            new_next = advance_date(sched["next_due"], sched["frequency"])
            conn2 = get_db()
            try:
                with conn2.cursor() as c:
                    # Insert a new 'out' transaction for this payment
                    c.execute("""
                        INSERT INTO transactions
                            (id, type, company, amount, category, reason, date, frequency, next_due)
                        VALUES (%s,'out',%s,%s,%s,%s,%s,NULL,NULL)
                    """, (
                        new_id,
                        sched["company"],
                        float(sched["amount"]),
                        sched["category"],
                        f"[Auto] {sched['reason']}",
                        today.isoformat(),
                    ))
                    # Advance the schedule's next_due
                    c.execute(
                        "UPDATE transactions SET next_due=%s WHERE id=%s",
                        (new_next, sched["id"])
                    )
                conn2.commit()
                fired += 1
                print(f"  ↻  Auto-pay fired: {sched['company']} ${sched['amount']} → next due {new_next}")
                # small delay so IDs don't collide
                time.sleep(0.002)
            except Exception as e:
                conn2.rollback()
                print(f"  ✗  Auto-pay error for {sched['company']}: {e}")
            finally:
                conn2.close()

        if fired:
            print(f"  ✓  Auto-pay: {fired} payment(s) processed for {today}")
    except Exception as e:
        print(f"  ✗  Auto-pay scheduler error: {e}")
    finally:
        conn.close()


# ── Manual trigger endpoint ────────────────────────────────────
@app.route("/api/autopay/process", methods=["POST"])
def trigger_autopay():
    try:
        process_autopay()
        return jsonify({"success": True, "message": "Auto-pay processing complete"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── Background scheduler ───────────────────────────────────────
def autopay_scheduler():
    """Runs in background thread: process auto-pays on startup, then every 60 s."""
    time.sleep(3)  # wait for DB to be ready
    while True:
        try:
            process_autopay()
        except Exception as e:
            print(f"  ✗  Scheduler loop error: {e}")
        time.sleep(60)


# ── Startup (runs for both gunicorn and python app.py) ──────────────
if not os.environ.get("SCHEDULER_STARTED"):
    os.environ["SCHEDULER_STARTED"] = "1"
    try:
        init_db()
        t = threading.Thread(target=autopay_scheduler, daemon=True)
        t.start()
        print("  ↻  Auto-Pay Scheduler started")
    except Exception as e:
        print(f"  ✗  Startup error: {e}")


# ── Local dev entry point ─────────────────────────────────
if __name__ == "__main__":
    print("\n  ══════════════════════════════════════")
    print("    EXORA — Corporate Finance Tracker   ")
    print("  ══════════════════════════════════════")
    print("  Server   : http://localhost:5000\n")
    # Launch browser automatically after a short delay
    threading.Timer(1.5, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(debug=True, port=5000, use_reloader=False)
