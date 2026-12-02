-- Shared across Vercel workers. Deleting news snapshots never resets this ledger.
CREATE TABLE IF NOT EXISTS news_provider_budget (
    provider_key TEXT NOT NULL,
    day TEXT NOT NULL,
    requests INTEGER NOT NULL DEFAULT 0,
    next_at DOUBLE PRECISION NOT NULL DEFAULT 0,
    lease_until DOUBLE PRECISION NOT NULL DEFAULT 0,
    lease_owner TEXT NOT NULL DEFAULT '',
    PRIMARY KEY(provider_key, day)
);
