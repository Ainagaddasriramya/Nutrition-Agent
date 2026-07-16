"""
╔══════════════════════════════════════════════════════════════════════╗
║          NUTRITION AGENT — IBM watsonx.ai Granite Powered           ║
║          Multi-Agent AI System  |  Flask + Bootstrap + SQLite       ║
╚══════════════════════════════════════════════════════════════════════╝
"""

import os, json, re, sqlite3, textwrap
from datetime import datetime, timedelta
from flask import Flask, request, jsonify, render_template_string, g

import requests as http_requests   # renamed to avoid shadowing Flask's 'request'

# ─────────────────────────────────────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────────────────────────────────────
IBM_API_KEY = "hQmxaupZhOUrcHYRXCmrokYlOS9fPL45mXo6zIbQVVTw"
IBM_URL     = "https://us-south.ml.cloud.ibm.com/ml/v1/text/chat?version=2023-05-29"
MODEL_ID    = "ibm/granite-4-h-small"
PROJECT_ID  = "6a166bf0-eb20-42d3-92b6-5581a58fa974"
DATABASE    = "nutrition_agent.db"

app = Flask(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# IBM watsonx.ai — TOKEN + CORE GENERATE
# ─────────────────────────────────────────────────────────────────────────────
_iam_token_cache: dict = {}

def get_iam_token() -> str:
    """Fetch (and cache for 50 min) an IAM bearer token."""
    now = datetime.utcnow()
    if _iam_token_cache.get("token") and _iam_token_cache.get("expires_at", now) > now:
        return _iam_token_cache["token"]
    resp = http_requests.post(
        "https://iam.cloud.ibm.com/identity/token",
        data={"apikey": IBM_API_KEY, "grant_type": "urn:ibm:params:oauth:grant-type:apikey"},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=15,
    )
    resp.raise_for_status()
    token = resp.json()["access_token"]
    _iam_token_cache["token"] = token
    _iam_token_cache["expires_at"] = now + timedelta(minutes=50)
    return token


def generate_response(system_prompt: str, user_message: str,
                      max_tokens: int = 800, temperature: float = 0.7) -> str:
    """
    Core IBM watsonx.ai chat completion.
    All agents call this single reusable function.
    """
    token = get_iam_token()
    payload = {
        "model_id": MODEL_ID,
        "project_id": PROJECT_ID,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": user_message},
        ],
        "parameters": {
            "max_new_tokens": max_tokens,
            "temperature": temperature,
            "repetition_penalty": 1.1,
        },
    }
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type":  "application/json",
        "Accept":        "application/json",
    }
    resp = http_requests.post(IBM_URL, json=payload, headers=headers, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"].strip()


# ─────────────────────────────────────────────────────────────────────────────
# SPECIALIZED AGENTS
# ─────────────────────────────────────────────────────────────────────────────

class NutritionAnalystAgent:
    """Breaks down macros & micros from food descriptions."""
    NAME = "Nutrition Analyst"
    ICON = "🥗"

    SYSTEM = textwrap.dedent("""
        You are an expert Registered Dietitian and Nutrition Analyst.
        When given a food item or meal description you ALWAYS respond with:
        1. Estimated calories (kcal)
        2. Macronutrients: Protein (g), Carbohydrates (g), Fat (g), Fiber (g)
        3. Key micronutrients present
        4. Health score out of 10
        5. One-line summary advice
        Be concise, factual, and use bullet points.
    """).strip()

    def run(self, user_input: str) -> dict:
        response = generate_response(self.SYSTEM, user_input, max_tokens=600)
        return {"agent": self.NAME, "icon": self.ICON, "response": response,
                "reasoning": "Analysed nutritional composition using dietitian knowledge base."}


class MealPlannerAgent:
    """Creates personalised daily/weekly meal plans."""
    NAME = "Meal Planner"
    ICON = "📋"

    SYSTEM = textwrap.dedent("""
        You are a professional Meal Planning Specialist.
        Create structured, realistic meal plans based on user goals and preferences.
        Always include: Breakfast, Lunch, Dinner, and 2 Snacks.
        Label each meal with approximate calories.
        Factor in dietary restrictions if mentioned.
        End with a brief grocery list summary.
    """).strip()

    def run(self, user_input: str) -> dict:
        response = generate_response(self.SYSTEM, user_input, max_tokens=800)
        return {"agent": self.NAME, "icon": self.ICON, "response": response,
                "reasoning": "Generated personalised meal plan based on user profile and goals."}


class FoodSafetyAgent:
    """Checks food safety, allergens, and expiry concerns."""
    NAME = "Food Safety Inspector"
    ICON = "🛡️"

    SYSTEM = textwrap.dedent("""
        You are a certified Food Safety Inspector and Allergen Specialist.
        For any food or ingredient mentioned:
        1. Identify potential allergens (Big-9 allergens)
        2. Safe storage temperature and shelf life
        3. Cross-contamination risks
        4. Any food safety warnings
        5. Safe handling tips
        Be precise and safety-first in your responses.
    """).strip()

    def run(self, user_input: str) -> dict:
        response = generate_response(self.SYSTEM, user_input, max_tokens=600)
        return {"agent": self.NAME, "icon": self.ICON, "response": response,
                "reasoning": "Evaluated allergen profile and food safety guidelines."}


class WellnessCoachAgent:
    """Gives holistic wellness advice tied to nutrition."""
    NAME = "Wellness Coach"
    ICON = "💪"

    SYSTEM = textwrap.dedent("""
        You are a holistic Wellness Coach specialising in nutrition-based health goals.
        Provide motivational, evidence-based advice on:
        - Weight management strategies
        - Energy optimisation through diet
        - Gut health and digestion
        - Hydration guidance
        - Sleep and nutrition connection
        Keep responses warm, encouraging, and actionable.
    """).strip()

    def run(self, user_input: str) -> dict:
        response = generate_response(self.SYSTEM, user_input, max_tokens=700)
        return {"agent": self.NAME, "icon": self.ICON, "response": response,
                "reasoning": "Applied wellness coaching framework linking nutrition to lifestyle goals."}


class RecipeChefAgent:
    """Generates healthy recipes from available ingredients."""
    NAME = "Recipe Chef"
    ICON = "👨‍🍳"

    SYSTEM = textwrap.dedent("""
        You are a healthy-cooking Chef specialising in nutritious recipes.
        When given ingredients or a dish request:
        1. Provide a full recipe with measurements
        2. Cooking time and difficulty level
        3. Nutritional highlights of the dish
        4. Possible healthy substitutions
        5. Serving size and storage tips
        Make recipes practical, delicious, and health-conscious.
    """).strip()

    def run(self, user_input: str) -> dict:
        response = generate_response(self.SYSTEM, user_input, max_tokens=800)
        return {"agent": self.NAME, "icon": self.ICON, "response": response,
                "reasoning": "Created recipe using culinary expertise optimised for nutritional value."}


# ─────────────────────────────────────────────────────────────────────────────
# ORCHESTRATOR
# ─────────────────────────────────────────────────────────────────────────────

AGENTS = {
    "nutrition":  NutritionAnalystAgent(),
    "meal_plan":  MealPlannerAgent(),
    "food_safety": FoodSafetyAgent(),
    "wellness":   WellnessCoachAgent(),
    "recipe":     RecipeChefAgent(),
}

ORCHESTRATOR_SYSTEM = textwrap.dedent("""
    You are the Orchestrator of a Nutrition AI system.
    You must read the user query and route it to EXACTLY ONE of these agents:
    - nutrition    : calorie counts, macros, nutritional breakdown of a food/meal
    - meal_plan    : creating meal plans, weekly diet schedules, diet goals
    - food_safety  : allergens, food storage, expiry, cross-contamination
    - wellness     : lifestyle advice, weight loss, energy, hydration, sleep
    - recipe       : cooking recipes, ingredient ideas, how to prepare food

    Reply with ONLY the agent key (e.g. "nutrition") and nothing else.
    If ambiguous, default to "nutrition".
""").strip()


def orchestrate(user_input: str) -> dict:
    """Route user input to the best agent, run it, return structured result."""
    raw = generate_response(ORCHESTRATOR_SYSTEM, user_input,
                            max_tokens=10, temperature=0.1)
    agent_key = raw.strip().lower().split()[0]
    agent_key = re.sub(r"[^a-z_]", "", agent_key)
    if agent_key not in AGENTS:
        agent_key = "nutrition"
    agent = AGENTS[agent_key]
    result = agent.run(user_input)
    result["agent_key"] = agent_key
    result["routing_decision"] = (
        f"Orchestrator selected '{agent_key}' agent based on query intent analysis."
    )
    return result


# ─────────────────────────────────────────────────────────────────────────────
# SQLITE DATABASE
# ─────────────────────────────────────────────────────────────────────────────

def get_db():
    db = getattr(g, "_database", None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db


@app.teardown_appcontext
def close_db(exception):
    db = getattr(g, "_database", None)
    if db is not None:
        db.close()


def init_db():
    with app.app_context():
        db = get_db()
        db.executescript("""
            CREATE TABLE IF NOT EXISTS conversations (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                session   TEXT NOT NULL,
                role      TEXT NOT NULL,
                content   TEXT NOT NULL,
                agent     TEXT,
                agent_key TEXT,
                reasoning TEXT,
                timestamp TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS analytics (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                agent_key TEXT NOT NULL,
                query_len INTEGER,
                resp_len  INTEGER,
                timestamp TEXT NOT NULL
            );
        """)
        db.commit()


def save_exchange(session_id: str, user_msg: str, result: dict):
    db = get_db()
    ts = datetime.utcnow().isoformat()
    db.execute(
        "INSERT INTO conversations(session,role,content,timestamp) VALUES(?,?,?,?)",
        (session_id, "user", user_msg, ts),
    )
    db.execute(
        """INSERT INTO conversations(session,role,content,agent,agent_key,reasoning,timestamp)
           VALUES(?,?,?,?,?,?,?)""",
        (session_id, "assistant", result["response"],
         result["agent"], result["agent_key"], result["reasoning"], ts),
    )
    db.execute(
        "INSERT INTO analytics(agent_key,query_len,resp_len,timestamp) VALUES(?,?,?,?)",
        (result["agent_key"], len(user_msg), len(result["response"]), ts),
    )
    db.commit()


def get_history(session_id: str, limit: int = 40) -> list:
    db = get_db()
    rows = db.execute(
        """SELECT role,content,agent,agent_key,reasoning,timestamp
           FROM conversations WHERE session=? ORDER BY id DESC LIMIT ?""",
        (session_id, limit),
    ).fetchall()
    return [dict(r) for r in reversed(rows)]


def get_analytics() -> dict:
    db = get_db()
    total = db.execute("SELECT COUNT(*) as c FROM analytics").fetchone()["c"]
    by_agent = db.execute(
        "SELECT agent_key, COUNT(*) as c FROM analytics GROUP BY agent_key"
    ).fetchall()
    recent = db.execute(
        "SELECT agent_key, timestamp FROM analytics ORDER BY id DESC LIMIT 20"
    ).fetchall()
    daily = db.execute(
        """SELECT substr(timestamp,1,10) as day, COUNT(*) as c
           FROM analytics GROUP BY day ORDER BY day DESC LIMIT 7"""
    ).fetchall()
    return {
        "total_queries": total,
        "by_agent": [dict(r) for r in by_agent],
        "recent": [dict(r) for r in recent],
        "daily": [dict(r) for r in daily],
    }


# ─────────────────────────────────────────────────────────────────────────────
# FLASK ROUTES
# ─────────────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template_string(HTML_TEMPLATE)


@app.route("/api/chat", methods=["POST"])
def api_chat():
    body = request.get_json(force=True)
    user_msg = (body.get("message") or "").strip()
    session_id = body.get("session_id", "default")
    if not user_msg:
        return jsonify({"error": "Empty message"}), 400
    try:
        result = orchestrate(user_msg)
        save_exchange(session_id, user_msg, result)
        return jsonify(result)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/history")
def api_history():
    session_id = request.args.get("session_id", "default")
    return jsonify(get_history(session_id))


@app.route("/api/analytics")
def api_analytics():
    return jsonify(get_analytics())


@app.route("/api/agents")
def api_agents():
    return jsonify([
        {"key": k, "name": v.NAME, "icon": v.ICON}
        for k, v in AGENTS.items()
    ])


# ─────────────────────────────────────────────────────────────────────────────
# HTML TEMPLATE  (Bootstrap 5.3 + vanilla JS — fully inline, no CDN scripts)
# ─────────────────────────────────────────────────────────────────────────────

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>🥗 Nutrition Agent — IBM watsonx.ai</title>
<link rel="stylesheet"
  href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css"/>
<link rel="stylesheet"
  href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css"/>
<style>
  :root{--ibm:#0f62fe;--ibm-dark:#003087;--surface:#f4f4f4;--card:#ffffff;
        --border:#e0e0e0;--text:#161616;--muted:#525252;}
  body{background:var(--surface);color:var(--text);font-family:'IBM Plex Sans',
       -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;}
  /* ── NAV ── */
  .navbar{background:var(--ibm-dark)!important;border-bottom:3px solid var(--ibm);}
  .navbar-brand{font-weight:700;letter-spacing:.5px;color:#fff!important;}
  .nav-link{color:rgba(255,255,255,.8)!important;font-size:.9rem;}
  .nav-link.active,.nav-link:hover{color:#fff!important;}
  /* ── PANELS ── */
  .panel{display:none;}.panel.active{display:block;}
  /* ── CHAT ── */
  #chat-box{height:62vh;overflow-y:auto;background:var(--card);
            border:1px solid var(--border);border-radius:8px;padding:1rem;}
  .msg{max-width:80%;margin-bottom:.9rem;}
  .msg.user{margin-left:auto;}
  .msg.user .bubble{background:var(--ibm);color:#fff;border-radius:18px 18px 4px 18px;}
  .msg.assistant .bubble{background:#fff;border:1px solid var(--border);
                          border-radius:18px 18px 18px 4px;}
  .bubble{padding:.65rem 1rem;font-size:.93rem;line-height:1.55;}
  .msg-meta{font-size:.72rem;color:var(--muted);margin-top:.2rem;}
  .agent-badge{display:inline-block;font-size:.72rem;font-weight:600;
               padding:1px 8px;border-radius:20px;margin-bottom:.3rem;
               background:var(--ibm);color:#fff;}
  .reasoning-pill{font-size:.7rem;color:var(--muted);margin-top:.3rem;
                  font-style:italic;border-left:2px solid var(--ibm);
                  padding-left:.4rem;}
  /* ── INPUT ── */
  #user-input{border:2px solid var(--border);border-radius:8px;resize:none;
              font-size:.93rem;transition:border .2s;}
  #user-input:focus{border-color:var(--ibm);outline:none;box-shadow:none;}
  #send-btn{background:var(--ibm);border:none;border-radius:8px;
            font-weight:600;padding:.55rem 1.4rem;}
  #send-btn:hover{background:#0353e9;}
  /* ── QUICK PROMPTS ── */
  .quick-chip{cursor:pointer;background:#e8f0fe;color:var(--ibm);
              border:1px solid #c6d9fc;border-radius:20px;
              font-size:.78rem;padding:3px 12px;display:inline-block;margin:3px;}
  .quick-chip:hover{background:var(--ibm);color:#fff;}
  /* ── AGENTS SIDEBAR ── */
  .agent-card{background:var(--card);border:1px solid var(--border);
              border-radius:8px;padding:.7rem 1rem;margin-bottom:.5rem;
              font-size:.85rem;cursor:default;transition:border .2s;}
  .agent-card:hover{border-color:var(--ibm);}
  .agent-card .icon{font-size:1.4rem;}
  /* ── DASHBOARD ── */
  .stat-card{background:var(--card);border-radius:8px;padding:1.2rem 1.5rem;
             border-left:4px solid var(--ibm);box-shadow:0 1px 3px rgba(0,0,0,.07);}
  .stat-card h2{font-size:2rem;font-weight:700;color:var(--ibm);margin:0;}
  .stat-card p{margin:0;font-size:.82rem;color:var(--muted);}
  .chart-bar-wrap{margin-top:1rem;}
  .chart-bar-row{display:flex;align-items:center;margin-bottom:.5rem;font-size:.83rem;}
  .chart-bar-label{width:130px;flex-shrink:0;color:var(--muted);}
  .chart-bar{height:22px;background:var(--ibm);border-radius:4px;
             min-width:4px;transition:width .6s;}
  .chart-bar-val{margin-left:.5rem;font-weight:600;color:var(--text);}
  /* ── ABOUT ── */
  .about-badge{display:inline-block;background:#e8f0fe;color:var(--ibm);
               border-radius:20px;padding:3px 12px;font-size:.8rem;
               margin:3px;font-weight:500;}
  .flow-step{display:flex;align-items:flex-start;gap:.75rem;margin-bottom:1rem;}
  .step-num{background:var(--ibm);color:#fff;border-radius:50%;
            width:28px;height:28px;flex-shrink:0;display:flex;
            align-items:center;justify-content:center;font-size:.8rem;font-weight:700;}
  /* ── TYPING ── */
  .typing-dot{display:inline-block;width:7px;height:7px;margin:0 2px;
              border-radius:50%;background:var(--ibm);animation:blink 1.2s infinite;}
  .typing-dot:nth-child(2){animation-delay:.2s;}
  .typing-dot:nth-child(3){animation-delay:.4s;}
  @keyframes blink{0%,80%,100%{opacity:.2}40%{opacity:1}}
  /* scrollbar */
  #chat-box::-webkit-scrollbar{width:5px;}
  #chat-box::-webkit-scrollbar-thumb{background:#c6c6c6;border-radius:3px;}
</style>
</head>
<body>

<!-- NAVBAR -->
<nav class="navbar navbar-expand-lg navbar-dark">
  <div class="container-fluid px-4">
    <span class="navbar-brand">
      <i class="bi bi-robot me-2"></i>Nutrition Agent
      <small class="fw-normal opacity-75 ms-2" style="font-size:.72rem">
        Powered by IBM watsonx.ai Granite</small>
    </span>
    <button class="navbar-toggler" type="button" data-bs-toggle="collapse"
            data-bs-target="#navCollapse">
      <span class="navbar-toggler-icon"></span></button>
    <div class="collapse navbar-collapse" id="navCollapse">
      <ul class="navbar-nav ms-auto">
        <li class="nav-item">
          <a class="nav-link active" onclick="showPanel('chat')" href="#">
            <i class="bi bi-chat-dots me-1"></i>Chat</a></li>
        <li class="nav-item">
          <a class="nav-link" onclick="showPanel('dashboard')" href="#">
            <i class="bi bi-bar-chart-line me-1"></i>Dashboard</a></li>
        <li class="nav-item">
          <a class="nav-link" onclick="showPanel('about')" href="#">
            <i class="bi bi-info-circle me-1"></i>About</a></li>
      </ul>
    </div>
  </div>
</nav>

<div class="container-fluid px-3 px-md-4 py-3">

<!-- ═══════════════ CHAT PANEL ═══════════════ -->
<div id="panel-chat" class="panel active">
  <div class="row g-3">

    <!-- LEFT: agents sidebar -->
    <div class="col-lg-3 d-none d-lg-block">
      <div class="p-3 bg-white rounded border h-100">
        <p class="fw-bold mb-2" style="font-size:.85rem;color:var(--muted)">
          <i class="bi bi-diagram-3 me-1"></i>ACTIVE AGENTS</p>
        <div id="agents-sidebar"></div>
        <hr class="my-3"/>
        <p class="fw-bold mb-2" style="font-size:.85rem;color:var(--muted)">
          <i class="bi bi-lightning-charge me-1"></i>QUICK PROMPTS</p>
        <div id="quick-chips"></div>
      </div>
    </div>

    <!-- RIGHT: chat -->
    <div class="col-lg-9">
      <div id="chat-box">
        <!-- welcome -->
        <div class="text-center py-5 text-muted">
          <div style="font-size:3rem">🥗</div>
          <h5 class="mt-2 fw-bold" style="color:var(--ibm-dark)">
            Welcome to Nutrition Agent</h5>
          <p style="font-size:.88rem">
            Ask me anything about food, nutrition, meal plans, recipes or wellness.<br/>
            Powered by <strong>IBM watsonx.ai Granite</strong> multi-agent AI.</p>
        </div>
      </div>

      <!-- input area -->
      <div class="mt-2 d-flex gap-2">
        <textarea id="user-input" class="form-control" rows="2"
          placeholder="Ask about nutrition, recipes, meal plans, food safety…"></textarea>
        <button id="send-btn" class="btn btn-primary text-white"
                onclick="sendMessage()">
          <i class="bi bi-send-fill"></i></button>
      </div>
      <div class="d-flex justify-content-between align-items-center mt-1">
        <small class="text-muted" style="font-size:.72rem">
          <i class="bi bi-shield-check text-success me-1"></i>
          Responses generated by IBM watsonx.ai Granite — ibm/granite-4-h-small</small>
        <button class="btn btn-outline-secondary btn-sm" style="font-size:.72rem"
                onclick="clearChat()">
          <i class="bi bi-trash me-1"></i>Clear</button>
      </div>
    </div>
  </div>
</div>

<!-- ═══════════════ DASHBOARD PANEL ═══════════════ -->
<div id="panel-dashboard" class="panel">
  <div class="row g-3 mb-3">
    <div class="col-12">
      <h5 class="fw-bold mb-0"><i class="bi bi-bar-chart-line me-2 text-primary"></i>
        Analytics Dashboard</h5>
      <small class="text-muted">Real-time usage stats from SQLite</small>
    </div>
  </div>
  <div class="row g-3" id="stat-cards">
    <div class="col-6 col-md-3">
      <div class="stat-card">
        <h2 id="stat-total">—</h2>
        <p>Total Queries</p>
      </div>
    </div>
    <div class="col-6 col-md-3">
      <div class="stat-card" style="border-color:#24a148">
        <h2 id="stat-agents" style="color:#24a148">5</h2>
        <p>Active Agents</p>
      </div>
    </div>
    <div class="col-6 col-md-3">
      <div class="stat-card" style="border-color:#8a3ffc">
        <h2 id="stat-today" style="color:#8a3ffc">—</h2>
        <p>Queries Today</p>
      </div>
    </div>
    <div class="col-6 col-md-3">
      <div class="stat-card" style="border-color:#ff7f00">
        <h2 id="stat-top-agent" style="color:#ff7f00;font-size:1.1rem">—</h2>
        <p>Top Agent</p>
      </div>
    </div>
  </div>

  <div class="row g-3 mt-1">
    <div class="col-md-6">
      <div class="bg-white rounded border p-3">
        <p class="fw-bold mb-2" style="font-size:.88rem;color:var(--muted)">
          <i class="bi bi-pie-chart me-1"></i>QUERIES BY AGENT</p>
        <div id="agent-chart" class="chart-bar-wrap"></div>
      </div>
    </div>
    <div class="col-md-6">
      <div class="bg-white rounded border p-3">
        <p class="fw-bold mb-2" style="font-size:.88rem;color:var(--muted)">
          <i class="bi bi-calendar3 me-1"></i>DAILY ACTIVITY (last 7 days)</p>
        <div id="daily-chart" class="chart-bar-wrap"></div>
      </div>
    </div>
  </div>

  <div class="row g-3 mt-1">
    <div class="col-12">
      <div class="bg-white rounded border p-3">
        <p class="fw-bold mb-2" style="font-size:.88rem;color:var(--muted)">
          <i class="bi bi-clock-history me-1"></i>RECENT QUERIES</p>
        <table class="table table-sm table-hover mb-0" style="font-size:.82rem">
          <thead><tr>
            <th>Agent</th><th>Time</th>
          </tr></thead>
          <tbody id="recent-table"></tbody>
        </table>
      </div>
    </div>
  </div>
  <div class="text-end mt-2">
    <button class="btn btn-outline-primary btn-sm" onclick="loadAnalytics()">
      <i class="bi bi-arrow-clockwise me-1"></i>Refresh</button>
  </div>
</div>

<!-- ═══════════════ ABOUT PANEL ═══════════════ -->
<div id="panel-about" class="panel">
  <div class="row g-3">
    <div class="col-md-8 mx-auto">
      <div class="bg-white rounded border p-4">
        <h4 class="fw-bold mb-1">
          <i class="bi bi-robot me-2 text-primary"></i>Nutrition Agent</h4>
        <p class="text-muted" style="font-size:.85rem">
          An IBM watsonx.ai–powered multi-agent nutrition intelligence platform.</p>

        <hr/>
        <h6 class="fw-bold text-uppercase" style="font-size:.78rem;color:var(--muted)">
          Technology Stack</h6>
        <div class="mb-3">
          <span class="about-badge">IBM watsonx.ai</span>
          <span class="about-badge">Granite-4-H-Small</span>
          <span class="about-badge">Python 3</span>
          <span class="about-badge">Flask</span>
          <span class="about-badge">Bootstrap 5.3</span>
          <span class="about-badge">SQLite</span>
          <span class="about-badge">Vanilla JS</span>
        </div>

        <hr/>
        <h6 class="fw-bold text-uppercase" style="font-size:.78rem;color:var(--muted)">
          Multi-Agent Architecture</h6>
        <div class="row g-2 mb-3">
          <div class="col-12">
            <div class="flow-step">
              <div class="step-num">1</div>
              <div>
                <strong>User Query</strong><br/>
                <small class="text-muted">User submits a natural-language question via the chat interface.</small>
              </div>
            </div>
            <div class="flow-step">
              <div class="step-num">2</div>
              <div>
                <strong>Orchestrator Agent</strong><br/>
                <small class="text-muted">Calls IBM watsonx.ai Granite to classify intent and route to the best specialist agent.</small>
              </div>
            </div>
            <div class="flow-step">
              <div class="step-num">3</div>
              <div>
                <strong>Specialist Agent</strong><br/>
                <small class="text-muted">One of 5 agents (Nutrition Analyst, Meal Planner, Food Safety, Wellness Coach, Recipe Chef) processes the query.</small>
              </div>
            </div>
            <div class="flow-step">
              <div class="step-num">4</div>
              <div>
                <strong>Explainable Response</strong><br/>
                <small class="text-muted">Response, routing decision, and reasoning are surfaced to the user.</small>
              </div>
            </div>
            <div class="flow-step">
              <div class="step-num">5</div>
              <div>
                <strong>SQLite Logging</strong><br/>
                <small class="text-muted">Every exchange is persisted for analytics and history replay.</small>
              </div>
            </div>
          </div>
        </div>

        <hr/>
        <h6 class="fw-bold text-uppercase" style="font-size:.78rem;color:var(--muted)">
          IBM watsonx.ai Integration</h6>
        <p style="font-size:.85rem">
          All AI responses flow through a single reusable
          <code>generate_response(system_prompt, user_message)</code> function
          that authenticates via IBM IAM, calls the
          <strong>ibm/granite-4-h-small</strong> model on
          <code>us-south.ml.cloud.ibm.com</code>, and returns the model completion.
          The orchestrator and all 5 specialist agents share this function.
        </p>

        <hr/>
        <p class="text-muted mb-0" style="font-size:.78rem">
          Built for IBM SkillsBuild Hackathon · Nutrition Domain ·
          <i class="bi bi-heart-fill text-danger"></i> Powered by IBM watsonx.ai
        </p>
      </div>
    </div>
  </div>
</div>

</div><!-- /container -->

<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js"></script>
<script>
// ── state ──────────────────────────────────────────────────────────────────
const SESSION_ID = 'session_' + Math.random().toString(36).slice(2,9);
let agents = [];

const QUICK_PROMPTS = [
  "How many calories in a bowl of oatmeal?",
  "Create a 7-day weight-loss meal plan",
  "Is peanut butter safe for nut allergies?",
  "Give me a high-protein chicken recipe",
  "How can I improve my gut health through diet?",
  "What are the macros in a banana?",
  "Plan a vegan meal for muscle gain",
  "How should I store cooked rice safely?",
];

const AGENT_COLORS = {
  nutrition:'#0f62fe', meal_plan:'#24a148',
  food_safety:'#da1e28', wellness:'#8a3ffc', recipe:'#ff7f00'
};

// ── panels ─────────────────────────────────────────────────────────────────
function showPanel(name) {
  document.querySelectorAll('.panel').forEach(p=>p.classList.remove('active'));
  document.querySelectorAll('.nav-link').forEach(l=>l.classList.remove('active'));
  document.getElementById('panel-'+name).classList.add('active');
  event.currentTarget && event.currentTarget.classList.add('active');
  if (name==='dashboard') loadAnalytics();
}

// ── agents sidebar ─────────────────────────────────────────────────────────
async function loadAgents() {
  const res = await fetch('/api/agents');
  agents = await res.json();
  const sidebar = document.getElementById('agents-sidebar');
  sidebar.innerHTML = agents.map(a=>`
    <div class="agent-card">
      <span class="icon">${a.icon}</span>
      <span class="ms-2 fw-semibold" style="font-size:.82rem">${a.name}</span>
    </div>`).join('');
  const chips = document.getElementById('quick-chips');
  chips.innerHTML = QUICK_PROMPTS.slice(0,6).map(q=>`
    <span class="quick-chip" onclick="usePrompt(this)">${q}</span>`).join('');
}

function usePrompt(el) {
  document.getElementById('user-input').value = el.textContent;
  sendMessage();
}

// ── chat ───────────────────────────────────────────────────────────────────
function escapeHtml(s) {
  return s.replace(/&/g,'&amp;').replace(/</g,'&lt;')
          .replace(/>/g,'&gt;').replace(/\n/g,'<br/>');
}

function appendMsg(role, content, agent, agentKey, reasoning, ts) {
  const box = document.getElementById('chat-box');
  const color = AGENT_COLORS[agentKey] || '#0f62fe';
  let badge = '';
  if (role==='assistant' && agent) {
    badge = `<div class="agent-badge" style="background:${color}">${agent}</div>`;
  }
  let reasonHtml = '';
  if (reasoning) {
    reasonHtml = `<div class="reasoning-pill">
      <i class="bi bi-lightbulb me-1"></i>${escapeHtml(reasoning)}</div>`;
  }
  const time = ts ? new Date(ts+'Z').toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'}) : '';
  const html = `
    <div class="msg ${role}">
      ${badge}
      <div class="bubble">${escapeHtml(content)}</div>
      ${reasonHtml}
      <div class="msg-meta">${time}</div>
    </div>`;
  box.insertAdjacentHTML('beforeend', html);
  box.scrollTop = box.scrollHeight;
}

function showTyping() {
  const box = document.getElementById('chat-box');
  box.insertAdjacentHTML('beforeend',
    `<div id="typing-indicator" class="msg assistant">
       <div class="bubble" style="padding:.5rem .9rem">
         <span class="typing-dot"></span>
         <span class="typing-dot"></span>
         <span class="typing-dot"></span>
       </div></div>`);
  box.scrollTop = box.scrollHeight;
}

function hideTyping() {
  const el = document.getElementById('typing-indicator');
  if (el) el.remove();
}

async function sendMessage() {
  const inp = document.getElementById('user-input');
  const msg = inp.value.trim();
  if (!msg) return;
  inp.value = '';

  // clear welcome
  const box = document.getElementById('chat-box');
  const welcome = box.querySelector('.text-center');
  if (welcome) welcome.remove();

  appendMsg('user', msg, null, null, null, new Date().toISOString().slice(0,19));
  showTyping();

  const btn = document.getElementById('send-btn');
  btn.disabled = true;

  try {
    const res = await fetch('/api/chat', {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({message:msg, session_id:SESSION_ID})
    });
    const data = await res.json();
    hideTyping();
    if (data.error) {
      appendMsg('assistant','⚠️ Error: '+data.error, 'System','nutrition',null,
                new Date().toISOString().slice(0,19));
    } else {
      appendMsg('assistant', data.response, data.agent, data.agent_key,
                data.routing_decision, new Date().toISOString().slice(0,19));
    }
  } catch(e) {
    hideTyping();
    appendMsg('assistant','⚠️ Network error. Please try again.','System',
              'nutrition',null,new Date().toISOString().slice(0,19));
  } finally {
    btn.disabled = false;
  }
}

function clearChat() {
  const box = document.getElementById('chat-box');
  box.innerHTML = `<div class="text-center py-5 text-muted">
    <div style="font-size:3rem">🥗</div>
    <h5 class="mt-2 fw-bold" style="color:#003087">Welcome to Nutrition Agent</h5>
    <p style="font-size:.88rem">Ask me anything about food, nutrition, meal plans, recipes or wellness.<br/>
    Powered by <strong>IBM watsonx.ai Granite</strong> multi-agent AI.</p></div>`;
}

// enter key
document.addEventListener('DOMContentLoaded',()=>{
  document.getElementById('user-input').addEventListener('keydown', e=>{
    if (e.key==='Enter' && !e.shiftKey){e.preventDefault();sendMessage();}
  });
  loadAgents();
});

// ── analytics ──────────────────────────────────────────────────────────────
const AGENT_LABELS = {
  nutrition:'🥗 Nutrition Analyst', meal_plan:'📋 Meal Planner',
  food_safety:'🛡️ Food Safety', wellness:'💪 Wellness Coach',
  recipe:'👨‍🍳 Recipe Chef'
};

async function loadAnalytics() {
  const res = await fetch('/api/analytics');
  const d = await res.json();

  document.getElementById('stat-total').textContent = d.total_queries;

  const today = new Date().toISOString().slice(0,10);
  const todayRow = (d.daily||[]).find(r=>r.day===today);
  document.getElementById('stat-today').textContent = todayRow ? todayRow.c : 0;

  const top = (d.by_agent||[]).sort((a,b)=>b.c-a.c)[0];
  document.getElementById('stat-top-agent').textContent =
    top ? (AGENT_LABELS[top.agent_key]||top.agent_key) : '—';

  // agent bar chart
  const maxA = Math.max(...(d.by_agent||[{c:1}]).map(r=>r.c), 1);
  document.getElementById('agent-chart').innerHTML =
    (d.by_agent||[]).map(r=>`
      <div class="chart-bar-row">
        <div class="chart-bar-label">${AGENT_LABELS[r.agent_key]||r.agent_key}</div>
        <div class="chart-bar"
             style="width:${Math.round(r.c/maxA*220)}px;
                    background:${AGENT_COLORS[r.agent_key]||'#0f62fe'}"></div>
        <div class="chart-bar-val">${r.c}</div>
      </div>`).join('') || '<small class="text-muted">No data yet.</small>';

  // daily bar chart
  const maxD = Math.max(...(d.daily||[{c:1}]).map(r=>r.c), 1);
  document.getElementById('daily-chart').innerHTML =
    (d.daily||[]).map(r=>`
      <div class="chart-bar-row">
        <div class="chart-bar-label">${r.day}</div>
        <div class="chart-bar" style="width:${Math.round(r.c/maxD*220)}px"></div>
        <div class="chart-bar-val">${r.c}</div>
      </div>`).join('') || '<small class="text-muted">No data yet.</small>';

  // recent table
  document.getElementById('recent-table').innerHTML =
    (d.recent||[]).map(r=>`
      <tr>
        <td><span class="badge" style="background:${AGENT_COLORS[r.agent_key]||'#0f62fe'}">
          ${AGENT_LABELS[r.agent_key]||r.agent_key}</span></td>
        <td class="text-muted">${r.timestamp.replace('T',' ').slice(0,16)}</td>
      </tr>`).join('') || '<tr><td colspan="2" class="text-muted">No queries yet.</td></tr>';
}
</script>
</body>
</html>"""


# ─────────────────────────────────────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    init_db()
    print("\n" + "═"*60)
    print("  🥗  NUTRITION AGENT  —  IBM watsonx.ai Granite")
    print("  Multi-Agent AI System  |  Flask + Bootstrap + SQLite")
    print("═"*60)
    print("  → http://127.0.0.1:5000")
    print("  Model  : ibm/granite-4-h-small")
    print("  Agents : Nutrition Analyst · Meal Planner · Food Safety")
    print("           Wellness Coach · Recipe Chef · Orchestrator")
    print("═"*60 + "\n")
    app.run(debug=True, port=5000)
