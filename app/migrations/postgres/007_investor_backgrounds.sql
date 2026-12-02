-- Account background and reusable Indian investor examples; provenance stays explicit.
CREATE TABLE IF NOT EXISTS investor_personas(id TEXT PRIMARY KEY,payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS investor_backgrounds(user_id TEXT PRIMARY KEY REFERENCES users(id),payload TEXT NOT NULL);
