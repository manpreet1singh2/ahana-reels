CREATE TABLE IF NOT EXISTS reels (
  id TEXT PRIMARY KEY,                 -- unique content id, derived from the script text
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  title TEXT NOT NULL, source TEXT NOT NULL, script TEXT NOT NULL,
  is_test INTEGER NOT NULL DEFAULT 0,
  state TEXT NOT NULL CHECK (state IN
    ('scripted','rendering','ready','publishing','uncertain','published','failed','rejected')),
  renderer TEXT, video_path TEXT, cover_path TEXT, qa TEXT,
  render_attempts INTEGER NOT NULL DEFAULT 0,
  publish_attempts INTEGER NOT NULL DEFAULT 0,
  publish_step TEXT, container_id TEXT, media_id TEXT UNIQUE, permalink TEXT,
  publish_sent_at TEXT, published_at TEXT, slot TEXT UNIQUE, error TEXT
);
CREATE INDEX IF NOT EXISTS reels_state ON reels(state, created_at);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, level TEXT NOT NULL,
  area TEXT NOT NULL, reel_id TEXT, message TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS topics (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, title TEXT NOT NULL UNIQUE,
  source_url TEXT, excerpt TEXT, used INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, state TEXT NOT NULL,
  started_at TEXT NOT NULL, finished_at TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS ledger (    -- every rupee ever spent by this system; expected to stay empty
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, amount_inr REAL NOT NULL, note TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT NOT NULL);
