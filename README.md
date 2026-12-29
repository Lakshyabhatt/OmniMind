# OmniMind

**Ask questions about PDFs, check the cited pages, and combine research with calculations in one conversation.**

OmniMind is a local research assistant built with React, FastAPI and LangGraph. You can ask it to choose a tool or specify the steps yourself. When a source is missing, the interface shows which part of the answer you can still use.

![OmniMind workspace with document uploads, search modes and session history](docs/images/workspace.png)

[Quick start](#quick-start) · [API guide](docs/API.md) · [Architecture](#architecture) · [Development](docs/DEVELOPMENT.md)

## Try it in one minute

Create a chat and choose **Auto**. Enter `Calculate the square of 50`, then `Double it.` with memory on. The expected answers are **2,500** and **5,000**. This example works without an API key.

![OmniMind using the previous result to answer a follow-up](docs/images/memory.png)

| Mode | Example | What to check |
| --- | --- | --- |
| PDFs | What does the network layer do? | Upload relevant notes first. Open a page citation to check the excerpt. |
| Web | Who is Mark Zuckerberg? | Inspect the linked sources and retrieval warnings. |
| Calculator | 25% of 48500 | Local result of 12125. |
| Auto | Find the latest population estimate of India and calculate 15% of it. | Check the estimate date and which number was used. |
| Auto | Convert USD 100 to INR | Check the reference rate and date before using the conversion. |

To specify a two-step comparison in Auto, enter

```text
/pdf What is the network layer? | /web modern IP routing protocols
```

A failed web lookup leaves the PDF evidence visible. The web-only retry creates a separate turn. Retry the whole question to request a new comparison.

## Quick start

Use a local computer with Docker Desktop and Linux containers. For Python and Node setup without Docker, follow [Development](docs/DEVELOPMENT.md).

From the project root, open PowerShell.

```powershell
docker version
docker compose version
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Check that Docker reports a **Server**. For generated answers and automatic planning, open the new local `.env` and enter your Gemini key and an available model. Keep credentials out of Git. The calculator and local PDF excerpt retrieval can run without Gemini.

```powershell
docker compose config --quiet
docker compose up --build -d --wait
docker compose ps
```

Open [OmniMind](http://localhost:5173) or [Swagger](http://127.0.0.1:8765/docs). The first build downloads CPU PyTorch and other dependencies. The first PDF operation downloads MiniLM. To stop the application, run `docker compose down`.

If Windows reports a missing `dockerDesktopLinuxEngine` pipe, start Docker Desktop and wait for the Linux engine. Check `docker version` again before building. The native setup also works without Docker.

## Architecture

```mermaid
flowchart TD
    UI[React workspace] --> API[FastAPI]
    API --> Graph[LangGraph planner]
    API <--> DB[(SQLite chat history)]
    Graph --> PDF[PDF retrieval]
    Graph --> Web[Web search]
    Graph --> Math[Calculator and exchange rates]
    PDF --> Index[(FAISS index)]
    Index --> Result[Evidence and tool results]
    Web --> Result
    Math --> Result
    Result --> Reply[Answer with sources and status]
    Reply --> UI
```

- **Document retrieval** uses PyMuPDF to read each page, LangChain to split text, and MiniLM to generate normalized 384-dimensional embeddings. FAISS ranks passages by inner product. Generated PDF quotes are checked against the retrieved passage.
- **Tool execution** supports up to four steps. Local rules handle common requests. Gemini can plan other questions and combine successful results. Dependent calculations need an identifiable input.
- **Search** uses DDGS in auto mode. Selected date-sensitive questions use specialized sources. Successful cited search results can be reused for five minutes per chat. Use **Fresh web** to bypass the application cache.
- **Storage** keeps uploaded files, the FAISS index and SQLite under `data/`. Docker mounts the same directory and saves embedding weights in a separate volume.

## Privacy and limits

This is a local single-user application. All chats share the uploaded document collection. Session IDs are not access controls. Keep the servers on localhost.

Gemini may receive the question, excerpts, recent conversation and tool output. DDGS can forward search queries to several providers. The currency tool requests the USD/INR pair from Frankfurter. Use PDFs mode to avoid web search. With a configured Gemini key, PDF answers can still send selected text to Google.

Text extraction needs readable PDF text. There is no OCR. A citation verifies the location of an excerpt, not every conclusion drawn from it. Search results can be incomplete or dated. Confirm important claims in the original sources.
