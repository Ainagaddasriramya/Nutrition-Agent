import os
import re
import uuid
import sqlite3
from datetime import datetime
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from dotenv import load_dotenv
from ibm_watsonx_ai import Credentials
from ibm_watsonx_ai.foundation_models import ModelInference
from ibm_watsonx_ai.metanames import GenTextParamsMetaNames as GenParams

# ── Load environment ──────────────────────────────────────────────────────────
load_dotenv()

IBM_API_KEY    = os.getenv("IBM_API_KEY")
IBM_PROJECT_ID = os.getenv("IBM_PROJECT_ID")
IBM_URL        = os.getenv("IBM_URL", "https://us-south.ml.cloud.ibm.com")
MODEL_ID       = os.getenv("MODEL_ID", "ibm/granite-4-h-small")
PORT           = int(os.getenv("FLASK_PORT", 5000))

# ── Flask app ─────────────────────────────────────────────────────────────────
app = Flask(__name__, static_folder="static")
CORS(app)

# ── IBM watsonx.ai model (lazy init — re-reads .env each time so key updates work) ──
_model = None

def get_model():
    global _model
    if _model is None:
        load_dotenv(override=True)          # re-read .env so key/project updates are picked up
        _model = ModelInference(
            model_id=os.getenv("MODEL_ID", MODEL_ID),
            project_id=os.getenv("IBM_PROJECT_ID", IBM_PROJECT_ID),
            credentials=Credentials(
                api_key=os.getenv("IBM_API_KEY"),
                url=os.getenv("IBM_URL", IBM_URL)
            ),
            params={
                GenParams.MAX_NEW_TOKENS:    1024,
                GenParams.TEMPERATURE:       0.7,
                GenParams.REPETITION_PENALTY: 1.1,
            },
        )
    return _model

def reset_model():
    """Call this to force a fresh connection (e.g. after key change)."""
    global _model
    _model = None

def llm(prompt: str) -> str:
    """Call the model using the chat API (replaces deprecated generate_text)."""
    response = get_model().chat(
        messages=[{"role": "user", "content": prompt}]
    )
    # response shape: {"choices": [{"message": {"content": "..."}}]}
    try:
        return response["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError):
        # fallback: try generate_text if chat response shape differs
        return get_model().generate_text(prompt=prompt).strip()

# ── SQLite database ───────────────────────────────────────────────────────────
DB = "nutrition_sessions.db"

def db_init():
    con = sqlite3.connect(DB)
    con.executescript("""
        CREATE TABLE IF NOT EXISTS messages (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            role       TEXT NOT NULL,
            agent      TEXT,
            content    TEXT NOT NULL,
            ts         TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS nutrition_logs (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id  TEXT NOT NULL,
            food        TEXT,
            calories    REAL DEFAULT 0,
            protein     REAL DEFAULT 0,
            carbs       REAL DEFAULT 0,
            fat         REAL DEFAULT 0,
            ts          TEXT DEFAULT (datetime('now'))
        );
    """)
    con.commit(); con.close()

def db_save_msg(sid, role, content, agent=None):
    con = sqlite3.connect(DB)
    con.execute("INSERT INTO messages(session_id,role,agent,content) VALUES(?,?,?,?)",
                (sid, role, agent, content))
    con.commit(); con.close()

def db_save_nutrition(sid, food, cal, pro, carbs, fat):
    con = sqlite3.connect(DB)
    con.execute("INSERT INTO nutrition_logs(session_id,food,calories,protein,carbs,fat) VALUES(?,?,?,?,?,?)",
                (sid, food, cal, pro, carbs, fat))
    con.commit(); con.close()

def db_analytics():
    con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
    total_msg = con.execute("SELECT COUNT(*) c FROM messages").fetchone()["c"]
    cal  = con.execute("SELECT COALESCE(SUM(calories),0) s FROM nutrition_logs").fetchone()["s"]
    pro  = con.execute("SELECT COALESCE(SUM(protein),0)  s FROM nutrition_logs").fetchone()["s"]
    carb = con.execute("SELECT COALESCE(SUM(carbs),0)    s FROM nutrition_logs").fetchone()["s"]
    agents = {r["agent"]: r["cnt"] for r in con.execute(
        "SELECT agent, COUNT(*) cnt FROM messages WHERE agent IS NOT NULL AND role='assistant' GROUP BY agent"
    ).fetchall()}
    daily = [{"date": r["day"], "calories": r["total"]} for r in con.execute(
        "SELECT DATE(ts) day, SUM(calories) total FROM nutrition_logs "
        "WHERE ts >= DATE('now','-7 days') GROUP BY DATE(ts) ORDER BY day ASC"
    ).fetchall()]
    con.close()
    return {"total_messages": total_msg, "total_calories": round(cal,1),
            "total_protein": round(pro,1), "total_carbs": round(carb,1),
            "agent_usage": agents, "daily_calories": daily}

def db_clear(sid):
    con = sqlite3.connect(DB)
    con.execute("DELETE FROM messages WHERE session_id=?", (sid,))
    con.execute("DELETE FROM nutrition_logs WHERE session_id=?", (sid,))
    con.commit(); con.close()

# ── Agent prompts ─────────────────────────────────────────────────────────────
def route(query):
    p = f"""You are an orchestrator. Choose ONE agent for this query.
Agents: nutrition_analyzer, meal_planner, health_advisor
Reply with ONLY the agent name.
Query: {query}
Agent:"""
    r = llm(p).lower()
    for a in ["nutrition_analyzer","meal_planner","health_advisor"]:
        if a in r: return a
    return "nutrition_analyzer"

def extract_macros(text):
    m = {"calories":0.0,"protein":0.0,"carbs":0.0,"fat":0.0}
    for k,pat in [("calories",r"[Cc]alories\s*[:\|]\s*([\d.]+)"),
                  ("protein", r"[Pp]rotein\s*[:\|]\s*([\d.]+)"),
                  ("carbs",   r"[Cc]arbs\s*[:\|]\s*([\d.]+)"),
                  ("fat",     r"[Ff]at\s*[:\|]\s*([\d.]+)")]:
        mt = re.search(pat, text)
        if mt:
            try: m[k]=float(mt.group(1))
            except: pass
    return m

PROMPTS = {
"nutrition_analyzer": """You are a professional Nutrition Analyzer AI.
Analyse the food described and respond with EXACTLY this structure:

## Food Identified
[list each food item]

## Nutritional Breakdown
| Nutrient | Amount |
|----------|--------|
| Calories | X kcal |
| Protein  | Xg |
| Carbs    | Xg |
| Fat      | Xg |
| Fiber    | Xg |

## Health Insights
[2-3 bullet points]

## Tips
[1-2 practical tips]

User: {query}
Response:""",

"meal_planner": """You are an expert Meal Planner AI.
Create a practical meal plan. Use this structure:

## Meal Plan Overview
[brief summary]

## Daily Schedule
[day-by-day breakdown with meals and calories]

## Nutritional Targets
[daily macro targets]

## Shopping List
[key ingredients]

User: {query}
Response:""",

"health_advisor": """You are a Health Advisor AI giving evidence-based dietary guidance.
Use this structure:

## Assessment
[overview of the topic]

## Evidence-Based Advice
[key science-backed recommendations]

## Recommended Foods
[specific foods with brief explanations]

## Important Notes
[cautions and professional advice reminders]

User: {query}
Response:"""
}

AGENT_NAMES = {
    "nutrition_analyzer": "Nutrition Analyzer",
    "meal_planner":        "Meal Planner",
    "health_advisor":      "Health Advisor",
}

# ── Routes ────────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return send_from_directory("static", "index.html")

@app.route("/<path:filename>")
def static_files(filename):
    return send_from_directory("static", filename)

@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(force=True)
    query      = data.get("message","").strip()
    session_id = data.get("session_id", str(uuid.uuid4()))
    if not query:
        return jsonify({"error": "message required"}), 400

    db_save_msg(session_id, "user", query)

    try:
        agent_key  = route(query)
        prompt     = PROMPTS[agent_key].format(query=query)
        content    = llm(prompt)
        agent_name = AGENT_NAMES[agent_key]
    except Exception as e:
        err_msg = str(e)
        reset_model()   # clear cached model so next request retries with fresh .env
        if "not a member" in err_msg or "Permission Denied" in err_msg or "403" in err_msg or "Forbidden" in err_msg:
            content = ("⚠️ **Project Permission Error.**\n\n"
                       "The API key's IBM account is not a member of this project.\n\n"
                       "**Fix:** Go to [watsonx.ai Projects](https://dataplatform.cloud.ibm.com/projects), "
                       "open the project, go to **Access Control → Add collaborators**, "
                       "and add the email linked to your API key — OR create a new Project ID "
                       "under the same account as your API key and update `IBM_PROJECT_ID` in `.env`.")
        elif "disabled" in err_msg or "BXNIM" in err_msg or "credential" in err_msg.lower() or "invalid" in err_msg.lower():
            content = ("⚠️ **IBM API Key error.** The key may be disabled or incorrect.\n\n"
                       "Update `IBM_API_KEY` in `.env` with a valid key, then send your message again.")
        else:
            content = f"⚠️ **Error calling watsonx.ai:**\n\n{err_msg}"
        agent_name = "System"
        agent_key  = "system"
        db_save_msg(session_id, "assistant", content, agent=agent_name)
        return jsonify({"session_id": session_id, "agent": agent_name,
                        "agent_key": agent_key, "content": content})

    db_save_msg(session_id, "assistant", content, agent=agent_name)

    macros = extract_macros(content)
    if macros["calories"] > 0:
        db_save_nutrition(session_id, query,
                          macros["calories"], macros["protein"],
                          macros["carbs"],    macros["fat"])

    return jsonify({"session_id": session_id, "agent": agent_name,
                    "agent_key": agent_key, "content": content})

@app.route("/api/analytics")
def analytics():
    return jsonify(db_analytics())

@app.route("/api/clear/<sid>", methods=["DELETE"])
def clear(sid):
    db_clear(sid); return jsonify({"status": "cleared"})

# ── Start ─────────────────────────────────────────────────────────────────────
db_init()
if __name__ == "__main__":
    print(f"\n🥗  Nutrition Agent running → http://localhost:{PORT}\n")
    app.run(debug=True, host="0.0.0.0", port=PORT, use_reloader=False)
