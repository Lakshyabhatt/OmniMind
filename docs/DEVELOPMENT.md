# Development

## Windows without Docker

Use Python 3.12 x64 and Node.js 24. From a fresh copy of the project root, run these PowerShell commands.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.8.0+cpu
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

If you use Gemini, set your local key and model in .env before starting the API. Leave the key blank for the calculator demo.

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8765
```

In a second terminal, run the following from the same root.

```powershell
cd frontend
npm ci
npm run build
npm run dev
```

Open http://localhost:5173. Use one API worker. Avoid running Docker and the native application simultaneously with the same data folder.

## Verify the application

Open http://127.0.0.1:8765/health and check that the status is "ok".
Create a conversation and ask "Calculate the square of 50", then "Double it."
With memory enabled, expect 2500 and 5000. Refresh and check the conversation history.

## Code map

| Path | Responsibility |
| --- | --- |
| backend/main.py | FastAPI entry point, agent responses, source parsing and search cache |
| backend/api.py | Session, history, upload, document and PDF chat routes |
| backend/agent.py | LangGraph execution, retries and CLI |
| backend/planner.py and rules.py | Commands, tool selection, numeric inputs and follow-ups |
| backend/tools.py, web_search.py and evidence.py | Calculator, web summaries, dated sources and exchange rates |
| backend/rag/ | PDF loading, embeddings, retrieval, citations and SQLite |
| frontend/main.jsx | Workspace, sessions, uploads and chat |
| frontend/AgentReply.jsx and Answer.jsx | Tool details, warnings, retries and citations |
| frontend/agent.js and api.js | Requests, history display and HTTP client |
