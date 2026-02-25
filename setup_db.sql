-- ============================================================
--  Exora Corporate Finance Tracker — PostgreSQL Setup Script
--  Run this ONCE to set up your database from scratch.
--
--  How to run:
--    psql -U postgres -f setup_db.sql
-- ============================================================

-- 1. Create the database
CREATE DATABASE exora_db
    ENCODING    'UTF8'
    LC_COLLATE  'en_US.UTF-8'
    LC_CTYPE    'en_US.UTF-8';

-- Connect to it
\c exora_db;

-- ── 2. Companies table ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS companies (
    id         SERIAL PRIMARY KEY,
    name       VARCHAR(255) UNIQUE NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);

COMMENT ON TABLE companies IS 'Unique company/entity names linked to transactions';

-- ── 3. Transactions table ──────────────────────────────────────
CREATE TABLE IF NOT EXISTS transactions (
    id          BIGINT         PRIMARY KEY,
    type        VARCHAR(10)    NOT NULL
                    CHECK (type IN ('in', 'out', 'auto')),
    company     VARCHAR(255)   NOT NULL
                    REFERENCES companies(name) ON UPDATE CASCADE,
    amount      NUMERIC(15,2)  NOT NULL
                    CHECK (amount > 0),
    category    VARCHAR(100)   NOT NULL DEFAULT 'Uncategorized',
    reason      TEXT           NOT NULL,
    date        DATE           NOT NULL,
    frequency   VARCHAR(20)
                    CHECK (frequency IN ('Weekly','Monthly','Quarterly','Annually') OR frequency IS NULL),
    next_due    DATE,
    created_at  TIMESTAMP      DEFAULT NOW()
);

COMMENT ON TABLE  transactions          IS 'All financial transactions for Exora';
COMMENT ON COLUMN transactions.type     IS 'in=money received, out=money spent, auto=recurring payment';
COMMENT ON COLUMN transactions.id       IS 'Unix timestamp in milliseconds (unique)';
COMMENT ON COLUMN transactions.frequency IS 'Only used when type=auto';

-- ── 4. Indexes ─────────────────────────────────────────────────
CREATE INDEX idx_tx_type     ON transactions(type);
CREATE INDEX idx_tx_company  ON transactions(company);
CREATE INDEX idx_tx_date     ON transactions(date DESC);
CREATE INDEX idx_tx_category ON transactions(category);
CREATE INDEX idx_tx_created  ON transactions(created_at DESC);

-- ── 5. Optional: seed a few sample rows ───────────────────────
INSERT INTO companies (name) VALUES
    ('Exora Holdings'),
    ('AWS Cloud'),
    ('GitHub Enterprise'),
    ('Client Alpha Ltd'),
    ('Office Supplies Co');

INSERT INTO transactions (id, type, company, amount, category, reason, date) VALUES
    (1740000000001, 'in',   'Client Alpha Ltd',   8500.00, 'Client Invoice Received', 'Q1 2026 project milestone payment',    '2026-01-15'),
    (1740000000002, 'out',  'Office Supplies Co',  340.50, 'Office & Rent',           'Monthly stationery and supplies order', '2026-01-20'),
    (1740000000003, 'out',  'AWS Cloud',           512.00, 'Cloud Services',          'January cloud hosting invoice',         '2026-02-01');

INSERT INTO transactions (id, type, company, amount, category, reason, date, frequency, next_due) VALUES
    (1740000000004, 'auto', 'GitHub Enterprise',    99.00, 'Software Subscription', 'Monthly GitHub Enterprise plan', '2026-02-01', 'Monthly', '2026-03-01'),
    (1740000000005, 'auto', 'AWS Cloud',           200.00, 'Cloud Services',        'Recurring cloud storage plan',   '2026-02-01', 'Monthly', '2026-03-01');

-- Done
SELECT 'Exora DB setup complete!' AS status;
SELECT type, COUNT(*) AS count, SUM(amount) AS total FROM transactions GROUP BY type;
