-- Password-free public entry creates an isolated fictional investor, never an admin.
CREATE TABLE IF NOT EXISTS public_demo_workspaces (
    workspace_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL UNIQUE REFERENCES users(id),
    created_at BIGINT NOT NULL,
    last_started_at BIGINT NOT NULL,
    last_seen_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS public_demo_created ON public_demo_workspaces(created_at);
