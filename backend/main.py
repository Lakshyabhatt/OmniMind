"""Start with python -m uvicorn main:app --app-dir backend."""
import re
import sqlite3
from collections import OrderedDict
from contextlib import closing
from pathlib import Path
from threading import Lock
from time import monotonic

from typing import Literal
from urllib.parse import urlsplit

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

import api
from rules import PERSON
from agent import DATA, build_agent
from web_search import web_search
from rag.memory import Memory


class AgentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    session_id: int = Field(strict=True, gt=0, le=2**63 - 1)
    question: str = Field(min_length=1, max_length=1000)
    use_memory: bool = Field(True, strict=True, description="Read recent turns before answering.")


class Source(BaseModel):
    kind: Literal["pdf", "web", "fx"]
    title: str
    page: int | None = None
    quote: str | None = None
    url: str | None = None
    reference: int | None = None


class Step(BaseModel):
    id: str
    tool: Literal["pdf", "web", "calc", "fx"]
    task: str
    ok: bool
    output: str
    sources: list[Source]


class AgentReply(BaseModel):
    session_id: int
    status: Literal["complete", "partial", "failed"]
    answer: str
    steps: list[Step]
    saved: bool
    warnings: list[str]


def sources(tool, output):
    """Parse tool output. Keep web reference numbers local to each step."""
    if tool == "web" and output.lstrip().startswith("Web search failed"):
        # A manual search link is not supporting evidence.
        return []
    found = []
    title, ref = "", None
    for line in output.splitlines():
        line = line.strip()
        if tool == "pdf":
            m = re.fullmatch(r"(.+?\.pdf) · Page ([1-9]\d{0,8})(?: · “(.*)”)?", line, re.I)
            if m:
                found.append(Source(kind="pdf", title=m[1], page=int(m[2]), quote=m[3]))
        elif tool in ("web", "fx"):
            m = re.fullmatch(r"\[(\d{1,4})\]\s+(.+)", line)
            if m:
                title, ref = m[2], int(m[1])
            elif line.startswith(("https://", "http://")) and not re.search(r"[\s\\]", line):
                try:
                    parsed = urlsplit(line)
                    if not parsed.hostname or parsed.username is not None:
                        continue
                except ValueError:
                    continue
                name = "Frankfurter USD/INR" if tool == "fx" else title or parsed.hostname
                found.append(Source(kind=tool, title=name, url=line, reference=ref))
                title, ref = "", None
    return found


def run(agent, memory, body):
    recent = []
    if body.use_memory:
        recent = [{"question": t["question"], "answer": t["answer"][:1800]}
                  for t in memory.history(limit=4)]
    try:
        result = agent.invoke({"question": body.question, "history": recent})
    except ValueError as exc:
        if str(exc).startswith("Planner unavailable"):
            raise HTTPException(503, "Planner unavailable. Try /pdf, /web or /calc.") from exc
        raise HTTPException(422, "Check the question, amount or command. Use up to four steps.") from exc

    steps, warnings = [], []
    for i, row in enumerate(result["results"], 1):
        tool, out = row["tool"], row["out"]
        step = Step(id=f"S{i}", tool=tool, task=row["task"], ok=row["ok"],
                    output=out, sources=sources(tool, out))
        steps.append(step)
        if row.get("timed_out"):
            warnings.append(f"{step.id} timed out twice. Retry the web query later.")
        elif row.get("retry") == "timeout":
            warnings.append(f"{step.id} retried once after a timeout.")
        if not step.ok and not row.get("timed_out"):
            warnings.append(f"{step.id} did not complete.")
        if row.get("excerpt") or "recency unverified" in out.lower():
            warnings.append(f"{step.id} does not verify how current the information is.")
        if "amount not refreshed" in out:
            warnings.append(f"{step.id} reuses the earlier amount. Only the rate was refreshed.")

    count = sum(step.ok for step in steps)
    status = "failed" if not count else "complete" if count == len(steps) else "partial"
    answer = result["answer"]
    if any("recency unverified" in s.output.lower() for s in steps):
        answer = "Search freshness could not be verified.\n\n" + answer

    saved = False
    if count:
        memory.save(body.question, steps[0].task, answer)
        saved = True
    elif steps and steps[0].tool == "web" and PERSON.fullmatch(body.question):
        # Preserve the subject for a follow-up, without treating failed text as evidence.
        memory.save(body.question, steps[0].task, "Person lookup incomplete. No verified answer.")
        saved = True
    return AgentReply(session_id=body.session_id, status=status, answer=answer,
                      steps=steps, saved=saved, warnings=warnings)


class Question(AgentRequest):
    refresh_web: bool = False


class SearchCache:
    def __init__(self, ttl=300, limit=128, clock=monotonic):
        self.ttl, self.limit, self.clock = ttl, limit, clock
        self.items = OrderedDict()
        self.lock = Lock()

    def clear(self, sid):
        with self.lock:
            for key in list(self.items):
                if key[0] == sid:
                    del self.items[key]

    def lookup(self, sid, query, fetch, fresh, hits):
        key = (sid, query.strip())
        with self.lock:
            item = self.items.pop(key, None)
            if item and not fresh:
                age = self.clock() - item[0]
                if age < self.ttl:
                    self.items[key] = item
                    hits.append(int(age))
                    return item[1]

        text = fetch(query)
        if (text and len(text) <= 32000 and
                not text.lstrip().startswith(("Web search failed", "I couldn't", "No ",
                                              "Gemini summary", "Search unavailable")) and
                sources("web", text)):
            with self.lock:
                self.items[key] = (self.clock(), text)
                while len(self.items) > self.limit:
                    self.items.popitem(last=False)
        return text


def create_app(data=DATA, fetch=web_search):
    data = Path(data)
    server = api.create_app(data)
    server.version = "0.13"
    cache = SearchCache()
    locks = [Lock() for _ in range(64)]

    @server.middleware("http")
    async def clear_history_cache(request, call_next):
        response = await call_next(request)
        if request.method == "DELETE" and response.status_code == 200:
            sid = request.path_params.get("id")
            if request.url.path.startswith("/history/") and sid is not None:
                cache.clear(int(sid))
        return response

    @server.post("/agent/chat", response_model=AgentReply, tags=["Agent"])
    def chat(body: Question):
        """Use refresh_web to bypass the five-minute per-chat search cache."""
        sid = body.session_id
        hits = []

        def web(query):
            return cache.lookup(sid, query, fetch, body.refresh_web, hits)

        try:
            data.mkdir(parents=True, exist_ok=True)
            with locks[sid % len(locks)], closing(Memory(data / "chat.sqlite3")) as memory:
                if not any(c["id"] == sid for c in memory.chats()):
                    raise HTTPException(404, "Chat not found. Create a new chat.")
                memory.current = sid
                graph = build_agent(web=web, log=lambda _: None)
                reply = run(graph, memory, body)
                for age in hits:
                    reply.warnings.append(f"Cached web result · retrieved {age}s before this request.")
                return reply
        except HTTPException:
            raise
        except (sqlite3.Error, OSError) as exc:
            raise HTTPException(503, "Storage or service unavailable. Try again later.") from exc
        except Exception as exc:
            raise HTTPException(500, "Agent failed. Check the backend and try again.") from exc

    return server


app = create_app()
