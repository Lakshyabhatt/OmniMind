# OmniMind - AI Research and Knowledge agent

**Ask questions about PDFs, compare your notes with web sources, and calculate from the results in one conversation.**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?logo=react&logoColor=61DAFB)
![LangGraph](https://img.shields.io/badge/LangGraph-1C3C3C)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)

[Quick start](#quick-start) · [Examples](#examples) · [Architecture](#architecture) · [API guide](docs/API.md) · [Development](docs/DEVELOPMENT.md)

OmniMind is a local research assistant that combines retrieval-augmented generation (RAG) with a LangGraph agent. Each answer shows which tools ran, what evidence they found, and which steps need another attempt.

![OmniMind workspace with PDF uploads, chat history and tool selection](docs/images/workspace.png)

## Features

- **PDF search** — Search multiple documents and inspect quoted passages with filenames and page numbers.
- **Web research** — Compare your notes with linked web sources and retry failed searches independently.
- **Multi-step tasks** — Let Auto choose up to four steps or specify the tools in order.
- **Conversation memory** — Refer to an earlier topic or reuse a calculation in a follow-up.
- **Partial answers** — Keep successful results when another tool fails. The calculator skips dependent steps if it cannot verify the input.

## Quick start

Start Docker Desktop with Linux containers enabled. For a setup without Docker, see the [development guide](docs/DEVELOPMENT.md).

### 1. Clone the repository

```powershell
git clone https://github.com/Lakshyabhatt/OmniMind.git
cd OmniMind
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

### 2. Configure Gemini

You can leave the key blank to try the calculator and local PDF retrieval. For generated answers and AI-assisted planning, get a key from [Google AI Studio](https://aistudio.google.com/api-keys) and edit your local `.env` file.

```dotenv
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
```

Choose a model available to your account. Keep `.env` out of Git.

### 3. Start the application

```powershell
docker compose up --build -d --wait
docker compose ps
```

Once both services are healthy, open **[OmniMind](http://localhost:5173)**. You can also check [API health](http://127.0.0.1:8765/health) or explore [Swagger UI](http://127.0.0.1:8765/docs).

The first build downloads CPU PyTorch and other dependencies. The first PDF operation downloads the embedding model.

## Examples

### Try conversation memory without an API key

Create a chat, select **Auto** and turn on **Memory**.

| You ask | Expected result |
| --- | ---: |
| Calculate the square of 50 | 2,500 |
| Double it. | 5,000 |
| Calculate 25% of the previous result. | 1,250 |

![OmniMind doubling the result of a previous calculation](docs/images/memory.png)

### Compare your notes with web sources

Upload networking notes, then enter this in **Auto** mode.

```text
/pdf What is the network layer? | /web modern IP routing protocols
```

The first step searches your PDFs. The second searches the web. If the lookup fails, **Retry web only** starts a separate turn. Retry the full question to generate a new comparison.

### Explore other tools

| Mode | Prompt |
| --- | --- |
| PDFs | Compare inheritance in my Java and C++ notes. |
| Web | What is the latest stable Python release? |
| Calculator | 25% of 48500 |
| Auto | Find the latest population estimate for India and calculate 15% of it. |
| Auto | Convert USD 100 to INR. |

## Architecture

```mermaid
flowchart TD
    UI[React workspace] --> API[FastAPI]
    API <--> DB[(SQLite chat history)]
    API --> Plan[LangGraph planner]
    Plan --> PDF[PDF retrieval]
    Plan --> Web[Web search]
    Plan --> Calc[Calculator and exchange rates]
    PDF <--> Index[(FAISS index)]
    PDF --> Results[Tool results and evidence]
    Web --> Results
    Calc --> Results
    Results --> Reply[Answer with citations and step status]
    Reply --> UI
```

### Document retrieval

1. PyMuPDF extracts text page by page. LangChain splits it into passages with page references.
2. Sentence Transformers uses `all-MiniLM-L6-v2` to encode each passage as a normalized 384-dimensional vector.
3. FAISS ranks passages by inner product against the question embedding.
4. When Gemini generates an answer, OmniMind checks quoted text against the retrieved passages.

### Tool execution

Local rules handle common requests. Gemini can plan more complex questions and combine successful results. DDGS handles general web searches, and Frankfurter supplies USD/INR reference rates.

Successful cited web results can be reused for five minutes per chat. Enable **Fresh web** to bypass the cache.

## Running locally

| Task | Command |
| --- | --- |
| Start existing services | `docker compose up -d` |
| Rebuild after code changes | `docker compose up --build -d` |
| View logs | `docker compose logs -f` |
| Stop the application | `docker compose down` |

Uploaded PDFs, the FAISS index and SQLite history live in `data/`. Docker stores embedding weights in a separate volume.

## Privacy and limitations

- **Single-user workspace.** All chats share one document collection. There is no user authentication. Keep the services on localhost.
- **External requests.** Gemini may receive questions, recent conversation, selected excerpts and tool outputs. DDGS may send queries to multiple providers. Frankfurter receives the currency pair.
- **PDF mode** avoids web search. With Gemini enabled, selected PDF text may still be sent to Google.
- **Scanned documents** need OCR before upload. OmniMind requires selectable PDF text.
- **Citations** help locate evidence. Check the original sources for context and publication dates before relying on a conclusion.
