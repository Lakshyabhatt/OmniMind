"""One local SQLite database. A turn contains one question and its answer."""
import sqlite3


class Memory:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA foreign_keys = ON;
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS turns (
                id INTEGER PRIMARY KEY,
                session_id INTEGER NOT NULL REFERENCES sessions(id),
                question TEXT NOT NULL,
                query TEXT NOT NULL,
                answer TEXT NOT NULL,
                created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS by_session ON turns(session_id, id);
        """)
        row = self.db.execute("SELECT id FROM sessions WHERE active=1").fetchone()
        if row is None:
            self.new("First chat")
        else:
            self.current = row["id"]

    def new(self, title):
        with self.db:
            self.db.execute("UPDATE sessions SET active=0")
            cursor = self.db.execute(
                "INSERT INTO sessions(title, active) VALUES (?, 1)",
                (title.strip()[:80] or "New chat",))
        self.current = cursor.lastrowid

    def use(self, number):
        with self.db:
            if not self.db.execute("SELECT 1 FROM sessions WHERE id=?", (number,)).fetchone():
                raise ValueError("Unknown chat. Use /chats to list IDs.")
            self.db.execute("UPDATE sessions SET active=(id=?)", (number,))
        self.current = number

    def chats(self):
        return self.db.execute("SELECT * FROM sessions ORDER BY id DESC").fetchall()

    def save(self, question, query, answer):
        with self.db:
            self.db.execute(
                "INSERT INTO turns(session_id, question, query, answer) VALUES(?,?,?,?)",
                (self.current, question, query, answer))

    def history(self, limit=4):
        rows = self.db.execute(
            "SELECT * FROM turns WHERE session_id=? ORDER BY id DESC LIMIT ?",
            (self.current, limit)).fetchall()
        return rows[::-1]

    def clear(self):
        with self.db:
            self.db.execute("DELETE FROM turns WHERE session_id=?", (self.current,))

    def close(self):
        self.db.close()
