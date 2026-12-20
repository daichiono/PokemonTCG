CREATE TABLE local_sessions (
  token_hash TEXT PRIMARY KEY,
  user_id TEXT NOT NULL CHECK(user_id IN ('member1','member2')),
  credential_hash TEXT NOT NULL,
  expires_at INTEGER NOT NULL
);
CREATE INDEX local_sessions_expiry ON local_sessions(expires_at);
