CREATE INDEX IF NOT EXISTS conversations_recent ON conversations(updated_at DESC);
CREATE INDEX IF NOT EXISTS activity_owner_recent ON activity_events(user_id,id DESC);
CREATE INDEX IF NOT EXISTS continuity_owner_recent ON continuity_items(user_id,workspace_hash,created_at DESC);
