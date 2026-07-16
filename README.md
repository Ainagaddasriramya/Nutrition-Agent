# ?? Nutrition Agent

A multi-agent AI application powered by **IBM watsonx.ai (Granite-4)** that routes nutrition queries to specialist agents.

## Features
- ?? **AI Chat** — Ask about food, nutrition, meal plans, or health
- ?? **Orchestrator** — Automatically routes to the right specialist agent
- ?? **Nutrition Analyzer** — Identifies foods and calculates macros
- ?? **Meal Planner** — Creates personalised weekly meal plans
- ?? **Health Advisor** — Evidence-based dietary health guidance
- ?? **Analytics Dashboard** — Session insights powered by SQLite

## Tech Stack
| Layer | Technology |
|---|---|
| AI Model | IBM watsonx.ai · ibm/granite-4-h-small |
| Backend | Python · Flask · ibm-watsonx-ai SDK |
| Database | SQLite |
| Frontend | HTML · CSS · Vanilla JS |

## Setup

### 1. Clone the repo
```bash
git clone https://github.com/Ainagaddasriramya/Nutrition-Agent.git
cd Nutrition-Agent
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure credentials
Create a .env file in the project root:
```
IBM_API_KEY=your_ibm_api_key
IBM_PROJECT_ID=your_project_id
IBM_URL=https://eu-de.ml.cloud.ibm.com
MODEL_ID=ibm/granite-4-h-small
FLASK_PORT=5000
```

### 4. Run
```bash
python app.py
```

Open **http://localhost:5000** in your browser.

## Project Structure
```
Nutrition_Agent/
+-- app.py              # Flask backend + IBM watsonx.ai integration
+-- requirements.txt    # Python dependencies
+-- static/
¦   +-- index.html      # Single-page frontend
¦   +-- style.css       # Dark-theme stylesheet
+-- README.md
```

## Architecture
```
User Query ? Orchestrator ? Nutrition Analyzer
                         ? Meal Planner
                         ? Health Advisor
                         ? SQLite Store
```
