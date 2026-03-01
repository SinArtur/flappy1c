CREATE TABLE IF NOT EXISTS players (
  user_id BIGINT PRIMARY KEY,
  username VARCHAR(255) NULL,
  first_name VARCHAR(255) NULL,
  display_name VARCHAR(255) NOT NULL,
  best_score INTEGER NOT NULL DEFAULT 0,
  best_score_updated_at TIMESTAMP NULL,
  last_score_submit_at TIMESTAMP NULL,
  created_at TIMESTAMP NOT NULL,
  updated_at TIMESTAMP NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_players_best ON players (best_score DESC, updated_at ASC, user_id ASC);

CREATE TABLE IF NOT EXISTS score_submissions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id BIGINT NOT NULL,
  score INTEGER NOT NULL,
  accepted BOOLEAN NOT NULL,
  reason VARCHAR(255) NOT NULL,
  created_at TIMESTAMP NOT NULL,
  FOREIGN KEY (user_id) REFERENCES players(user_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_score_submissions_user_created ON score_submissions (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS top_post_state (
  id INTEGER PRIMARY KEY,
  chat_id TEXT NULL,
  message_id INTEGER NULL,
  last_published_at TIMESTAMP NULL,
  last_content_hash VARCHAR(64) NULL,
  updated_at TIMESTAMP NOT NULL
);
