-- Relational model for banking operations data (SQLite).
CREATE TABLE IF NOT EXISTS accounts (
    account_id   TEXT PRIMARY KEY,
    segment      TEXT NOT NULL,          -- Retail / SME / Corporate
    branch       TEXT NOT NULL,
    opened_on    DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    txn_id       TEXT PRIMARY KEY,
    account_id   TEXT NOT NULL REFERENCES accounts(account_id),
    txn_date     DATE NOT NULL,
    channel      TEXT NOT NULL,          -- ATM / Online / Branch / Wire
    txn_type     TEXT NOT NULL,          -- Credit / Debit
    amount       REAL NOT NULL
);

-- Ledger postings from the core banking system; should match transactions 1:1.
CREATE TABLE IF NOT EXISTS ledger (
    posting_id   TEXT PRIMARY KEY,
    txn_id       TEXT,
    posted_date  DATE NOT NULL,
    amount       REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS exceptions (
    exception_id TEXT PRIMARY KEY,
    txn_id       TEXT,
    category     TEXT NOT NULL,          -- MISSING_POSTING / AMOUNT_MISMATCH / ORPHAN_POSTING / HIGH_RISK
    raised_on    DATE NOT NULL,
    resolved_on  DATE
);
