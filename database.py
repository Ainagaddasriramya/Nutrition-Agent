import sqlite3
import json
from datetime import datetime

DB_PATH = "nutrition_sessions.db"


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()
    cur.executescript("""
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            role TEXT NOT NULL,
            agent TEXT,
            content TEXT NOT NULL,
            timestamp TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS nutrition_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            food_description TEXT,
            calories REAL DEFAULT 0,
            protein REAL DEFAULT 0,
            carbs REAL DEFAULT 0,
            fat REAL DEFAULT 0,
            timestamp TEXT DEFAULT (datetime('now'))
        );
    """)
    conn.commit()
    conn.close()


def save_message(session_id: str, role: str, content: str, agent: str = None):
    conn = get_connection()
    conn.execute(
        "INSERT INTO messages (session_id, role, agent, content) VALUES (?, ?, ?, ?)",
        (session_id, role, agent, content)
    )
    conn.commit()
    conn.close()


def save_nutrition_log(session_id: str, food_description: str,
                       calories: float, protein: float, carbs: float, fat: float):
    conn = get_connection()
    conn.execute(
        """INSERT INTO nutrition_logs
           (session_id, food_description, calories, protein, carbs, fat)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (session_id, food_description, calories, protein, carbs, fat)
    )
    conn.commit()
    conn.close()


def get_session_messages(session_id: str):
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM messages WHERE session_id = ? ORDER BY id ASC",
        (session_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_analytics():
    conn = get_connection()

    total_messages = conn.execute("SELECT COUNT(*) as c FROM messages").fetchone()["c"]

    cal_row = conn.execute("SELECT SUM(calories) as s FROM nutrition_logs").fetchone()
    protein_row = conn.execute("SELECT SUM(protein) as s FROM nutrition_logs").fetchone()
    carbs_row = conn.execute("SELECT SUM(carbs) as s FROM nutrition_logs").fetchone()

    total_calories = cal_row["s"] or 0
    total_protein = protein_row["s"] or 0
    total_carbs = carbs_row["s"] or 0

    # agent usage breakdown
    agent_rows = conn.execute(
        """SELECT agent, COUNT(*) as cnt FROM messages
           WHERE agent IS NOT NULL AND role = 'assistant'
           GROUP BY agent"""
    ).fetchall()
    agent_usage = {r["agent"]: r["cnt"] for r in agent_rows}

    # daily calories last 7 days
    daily_rows = conn.execute(
        """SELECT DATE(timestamp) as day, SUM(calories) as total
           FROM nutrition_logs
           WHERE timestamp >= DATE('now', '-7 days')
           GROUP BY DATE(timestamp)
           ORDER BY day ASC"""
    ).fetchall()
    daily_calories = [{"date": r["day"], "calories": r["total"]} for r in daily_rows]

    conn.close()
    return {
        "total_messages": total_messages,
        "total_calories": round(total_calories, 1),
        "total_protein": round(total_protein, 1),
        "total_carbs": round(total_carbs, 1),
        "agent_usage": agent_usage,
        "daily_calories": daily_calories
    }


def clear_session(session_id: str):
    conn = get_connection()
    conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
    conn.execute("DELETE FROM nutrition_logs WHERE session_id = ?", (session_id,))
    conn.commit()
    conn.close()
