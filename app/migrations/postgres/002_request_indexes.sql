-- Keep owner-scoped reads and expired-session cleanup indexed as demo data grows.
CREATE INDEX IF NOT EXISTS session_expiry ON sessions(expires_at);
CREATE INDEX IF NOT EXISTS continuity_owner_kind ON continuity_items(user_id,workspace_hash,kind,created_at DESC);
CREATE INDEX IF NOT EXISTS continuity_kind_created ON continuity_items(kind,created_at DESC);
CREATE INDEX IF NOT EXISTS sips_owner ON sips(user_id);
CREATE INDEX IF NOT EXISTS instalment_sip_date ON sip_instalments(sip_id,scheduled_date DESC);
