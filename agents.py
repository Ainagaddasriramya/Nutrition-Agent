import re
import json
from ibm_watsonx_ai import Credentials
from ibm_watsonx_ai.foundation_models import ModelInference
from config import IBM_API_KEY, IBM_PROJECT_ID, IBM_URL, MODEL_ID

# ── Shared model client ──────────────────────────────────────────────────────
_credentials = Credentials(api_key=IBM_API_KEY, url=IBM_URL)
_model = ModelInference(
    model_id=MODEL_ID,
    project_id=IBM_PROJECT_ID,
    credentials=_credentials,
    params={
        "max_new_tokens": 1024,
        "temperature": 0.7,
        "repetition_penalty": 1.1,
    }
)


def _call(prompt: str) -> str:
    response = _model.generate_text(prompt=prompt)
    return response.strip()


# ── Orchestrator ─────────────────────────────────────────────────────────────
ORCHESTRATOR_PROMPT = """You are the Orchestrator agent for a Nutrition AI assistant.
Your only job is to decide which specialist agent should handle the user's message.

Available agents:
- nutrition_analyzer : food identification, macro/calorie analysis, ingredient breakdown
- meal_planner       : weekly meal plans, diet schedules, grocery lists
- health_advisor     : health conditions, deficiencies, dietary advice, medical nutrition

Respond with ONLY one of these exact words (no explanation):
nutrition_analyzer
meal_planner
health_advisor

User message: {query}

Agent:"""


def route_query(query: str) -> str:
    prompt = ORCHESTRATOR_PROMPT.format(query=query)
    result = _call(prompt).strip().lower()
    for agent in ["nutrition_analyzer", "meal_planner", "health_advisor"]:
        if agent in result:
            return agent
    return "nutrition_analyzer"


# ── Nutrition Analyzer ───────────────────────────────────────────────────────
NUTRITION_PROMPT = """You are a professional nutritionist AI (Nutrition Analyzer).
The user has described a food item or meal. Provide a detailed nutritional analysis.

Structure your response EXACTLY as follows:

## Food Identified
[List the foods identified]

## Nutritional Breakdown
| Nutrient | Amount |
|----------|--------|
| Calories | X kcal |
| Protein  | Xg     |
| Carbs    | Xg     |
| Fat      | Xg     |
| Fiber    | Xg     |

## Health Insights
[2-3 bullet points about the nutritional value]

## Tips
[1-2 practical tips]

User query: {query}

Response:"""


def nutrition_analyzer(query: str) -> dict:
    prompt = NUTRITION_PROMPT.format(query=query)
    text = _call(prompt)

    # Try to extract macros from the response for DB logging
    macros = _extract_macros(text)
    return {"agent": "Nutrition Analyzer", "content": text, "macros": macros}


def _extract_macros(text: str) -> dict:
    """Extract numeric macro values from the response text."""
    macros = {"calories": 0.0, "protein": 0.0, "carbs": 0.0, "fat": 0.0}
    patterns = {
        "calories": r"[Cc]alories\s*[:\|]\s*([\d.]+)",
        "protein":  r"[Pp]rotein\s*[:\|]\s*([\d.]+)",
        "carbs":    r"[Cc]arbs\s*[:\|]\s*([\d.]+)",
        "fat":      r"[Ff]at\s*[:\|]\s*([\d.]+)",
    }
    for key, pattern in patterns.items():
        match = re.search(pattern, text)
        if match:
            try:
                macros[key] = float(match.group(1))
            except ValueError:
                pass
    return macros


# ── Meal Planner ─────────────────────────────────────────────────────────────
MEAL_PLANNER_PROMPT = """You are an expert Meal Planner AI.
Create a detailed, practical meal plan based on the user's request.

Structure your response with:
## Meal Plan Overview
[Brief summary of the plan]

## Daily Schedule
[Day-by-day or meal-by-meal breakdown with portions and calories]

## Nutritional Targets
[Daily macro targets]

## Shopping List Highlights
[Key ingredients needed]

User query: {query}

Response:"""


def meal_planner(query: str) -> dict:
    prompt = MEAL_PLANNER_PROMPT.format(query=query)
    text = _call(prompt)
    return {"agent": "Meal Planner", "content": text, "macros": None}


# ── Health Advisor ───────────────────────────────────────────────────────────
HEALTH_ADVISOR_PROMPT = """You are a Health Advisor AI specializing in evidence-based nutritional health guidance.
Provide clear, helpful, and responsible health advice.

Structure your response with:
## Assessment
[Overview of the health/nutrition topic]

## Evidence-Based Advice
[Key facts and recommendations backed by nutrition science]

## Recommended Foods
[Specific foods that help, with brief explanations]

## Important Notes
[Any cautions or recommendations to see a healthcare professional]

User query: {query}

Response:"""


def health_advisor(query: str) -> dict:
    prompt = HEALTH_ADVISOR_PROMPT.format(query=query)
    text = _call(prompt)
    return {"agent": "Health Advisor", "content": text, "macros": None}


# ── Dispatcher ───────────────────────────────────────────────────────────────
AGENT_FUNCTIONS = {
    "nutrition_analyzer": nutrition_analyzer,
    "meal_planner": meal_planner,
    "health_advisor": health_advisor,
}

AGENT_DISPLAY_NAMES = {
    "nutrition_analyzer": "Nutrition Analyzer",
    "meal_planner": "Meal Planner",
    "health_advisor": "Health Advisor",
}


def dispatch(query: str) -> dict:
    agent_key = route_query(query)
    fn = AGENT_FUNCTIONS[agent_key]
    result = fn(query)
    result["agent_key"] = agent_key
    return result
