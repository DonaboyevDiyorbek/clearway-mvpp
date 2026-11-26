import sqlite3
from .config import DB_PATH

def connect():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con

def init_db():
    with connect() as con:
        con.executescript('''
        CREATE TABLE IF NOT EXISTS users (
          id TEXT PRIMARY KEY, full_name TEXT NOT NULL, phone TEXT NOT NULL UNIQUE,
          email TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS incidents (
          id TEXT PRIMARY KEY, incident_type TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
          latitude REAL, longitude REAL, created_at TEXT NOT NULL, description TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS evidence (
          id INTEGER PRIMARY KEY AUTOINCREMENT, incident_id TEXT NOT NULL,
          kind TEXT NOT NULL, filename TEXT NOT NULL, stored_path TEXT NOT NULL,
          note TEXT DEFAULT '', created_at TEXT NOT NULL,
          FOREIGN KEY(incident_id) REFERENCES incidents(id)
        );
        CREATE TABLE IF NOT EXISTS participants (
          id INTEGER PRIMARY KEY AUTOINCREMENT, incident_id TEXT NOT NULL,
          display_name TEXT NOT NULL, plate_number TEXT DEFAULT '',
          status TEXT NOT NULL DEFAULT 'participating', created_at TEXT NOT NULL,
          FOREIGN KEY(incident_id) REFERENCES incidents(id)
        );
        ''')
