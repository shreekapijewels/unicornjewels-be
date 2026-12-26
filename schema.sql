-- Initialized automatically by cloud.py. No manual SQL import required.
CREATE TABLE IF NOT EXISTS users (username TEXT PRIMARY KEY, role TEXT NOT NULL, salt TEXT NOT NULL, pwhash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY CHECK(id=1), revision BIGINT NOT NULL, body JSONB NOT NULL);
CREATE TABLE IF NOT EXISTS audit (revision BIGINT PRIMARY KEY, time TEXT NOT NULL, username TEXT NOT NULL, action TEXT NOT NULL, old_body JSONB NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, username TEXT NOT NULL REFERENCES users(username), expires DOUBLE PRECISION NOT NULL);
CREATE TABLE IF NOT EXISTS attempts (key TEXT NOT NULL, time DOUBLE PRECISION NOT NULL);
CREATE INDEX IF NOT EXISTS attempts_key_time ON attempts(key,time);
CREATE INDEX IF NOT EXISTS sessions_expires ON sessions(expires);
