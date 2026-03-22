import sqlite3

DB_NAME = "aura.db"

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    db = get_db()

    # DROP old table if it exists (IMPORTANT)
    db.execute("DROP TABLE IF EXISTS meetings")

    # CREATE fresh table with ALL columns
    db.execute("""
        CREATE TABLE meetings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            transcript TEXT,
            summary TEXT,
            key_points TEXT,
            action_items TEXT,
            meeting_time TEXT,
            duration REAL,
            word_count INTEGER,
            audio_file TEXT
        )
    """)

    db.commit()
    db.close()
    print("✅ Database initialized with new schema")
