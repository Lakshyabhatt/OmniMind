import json
from datetime import date
import os
import time
from httpx import TimeoutException
import re
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from typing import TypedDict

from dotenv import load_dotenv
from langgraph.graph import END, START, StateGraph
from evidence import URL, checked_rate, conversion, convert, fetch_rate, routing_excerpt
from web_search import web_search
from planner import FINAL, compute, gemini, plan
from rag.memory import Memory
from rules import PERSON, biography

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def pdf_search(query):
    import faiss
    import numpy as np
    from rag.vector_store import search_index
    from rag.qa import answer, make_context
    from rag.gemini import generate

    folder = DATA / "index"
    meta = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    path = folder / "vectors.faiss"
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != meta["checksum"]:
        raise ValueError("Index changed.")
    index = faiss.deserialize_index(np.frombuffer(raw, dtype="uint8"))
    hits = search_index(query, index, meta["passages"], top_k=3)
    if os.getenv("GEMINI_API_KEY", "").strip():
        return answer(query, hits, generate)
    return "\n\n".join(f"{p['metadata']['source']} · Page {p['metadata']['page']}\n{p['text']}"
                       for p in make_context(hits).values())


class State(TypedDict, total=False):
    question: str
    history: list
    money: tuple
    steps: list
    results: list
    answer: str


def search_with_retry(web, task, log, extra):
    """One additional web call at most. Never replay other agent steps."""
    def attempt(query):
        try:
            return web(query)
        except (TimeoutError, TimeoutException):
            return "Web search failed. Operation timed out."

    out = attempt(task)
    if not out.startswith("Web search failed."):
        return out
    reason = out.splitlines()[0]
    if re.search(r"\b(?:403|429)\b|rate.?limit|captcha|forbidden|access denied", reason, re.I):
        return out
    # DDGS can return a combined text + news failure. For population
    # requests retry with a year-specific text query, without another news call.
    population = re.fullmatch(
        r"(?:the )?(?:latest|current) population(?: estimate)? of ([^|?\n]{1,100})[?.]?",
        task, re.I)
    if population and re.search(r"No (?:results found|usable results)|timeout|timed out", reason, re.I):
        place = population[1].strip().rstrip(".")
        query = f"{place} population estimate {date.today().year} people"
        log(f"  Retry > {query}")
        retry = attempt(query)
        if retry.startswith("Web search failed."):
            return f"{retry}\nNo population figure was verified after the second search."
        if not retry or retry.startswith(("I couldn't", "No ", "Gemini summary")):
            return retry
        return f"Alternative DDGS search (recency unverified) · {query}\n" + retry
    if re.search(r"timeout|timed out", reason, re.I):
        extra["retry"] = "timeout"
        retry_task = re.sub(r"^modern\s+(?=(?:ip\s+)?routing\b)", "", task, flags=re.I)
        log(f"  Search timed out. Retry > {retry_task}")
        time.sleep(0.5)
        retry = attempt(retry_task)
        if retry.startswith("Web search failed.") and re.search(r"timeout|timed out", retry.splitlines()[0], re.I):
            extra["timed_out"] = True
            return "Web search failed. Both attempts timed out. Try /web again later."
        if retry_task != task and retry and not retry.startswith((
                "I couldn't", "No ", "Gemini summary", "Web search failed")):
            return f"Broader search (recency unverified) · {retry_task}\n" + retry
        return retry
    if re.search(r"No (?:results found|usable results)", reason, re.I) and "news:" not in reason.lower():
        shorter = re.sub(r"^(modern|current|latest)\s+", "", task, flags=re.I)
        if shorter != task:
            log(f"  Retry > {shorter}")
            retry = attempt(shorter)
            if retry.startswith("Web search failed."):
                return f"{retry}\nBroader DDGS query also failed: {shorter}"
            if retry and not retry.startswith(("I couldn't", "No ", "Gemini summary", "Web search failed")):
                return f"Broader search (recency unverified) · {shorter}\n" + retry
            return retry
    return out


def build_agent(model=gemini, web=web_search, pdf=pdf_search, log=print, fx=fetch_rate):
    def prepare(s):
        q = s["question"].strip()
        if not 1 <= len(q) <= 1000:
            raise ValueError("Use 1 to 1000 characters.")
        money = conversion(q, s.get("history", []))
        if money:
            return {"steps": [["fx", "USD/INR"], ["calc", "USD to INR"]], "money": money, "results": []}
        return {"steps": plan(q, s.get("history", []), model), "results": []}

    def execute(s):
        done = s["results"]
        i = len(done)
        tool, task = s["steps"][i]
        log(f"[S{i+1}/{len(s['steps'])}] {tool} > {task}")
        extra = {}
        try:
            if tool == "fx":
                rate, day = checked_rate(fx())
                extra["rate"] = rate
                out = f"Frankfurter reference rate ({day}) · 1 USD = {rate:f} INR\n{URL}"
            elif tool == "calc" and s.get("money"):
                if not done[0]["ok"]:
                    raise ValueError("Conversion skipped because no recent rate was available.")
                out = convert(*s["money"], done[0]["rate"])
            elif tool == "calc":
                past = s.get("history", [])
                out = compute(s["question"], task, past[-1]["answer"] if past else "", done, model)
            elif tool == "web":
                out = search_with_retry(web, task, log, extra)
                out = biography(task, out)
            else:
                out = pdf(task)
            ok = bool(out.strip()) and not out.startswith((
                "I couldn't", "Web search failed", "No usable", "No Gemini key",
                "Gemini summary unavailable", "No supported Gemini"))
            if not out.strip():
                out = "No evidence found."
            if tool == "web" and not ok and "\nWeb sources\n" in out:
                excerpt = routing_excerpt(task, out)
                if excerpt:
                    extra["excerpt"] = True
                    ok = True
                    out = excerpt
                else:
                    out = "Web results retrieved, but the summary was not verified.\n" + out
        except Exception as exc:
            ok = False
            out = {"fx": "No valid recent USD/INR rate. Try again later.", "web": "Search unavailable.", "pdf": "Check uploaded PDFs and index.",
                   "calc": "Cannot verify the inputs. Try /calc with explicit numbers."}[tool]
            if tool == "calc" and isinstance(exc, ValueError):
                out = str(exc) if s.get("money") else out + " " + str(exc)
        log("  OK" if ok else "  Incomplete")
        return {"results": done + [dict(tool=tool, task=task, out=out, ok=ok, **extra)]}

    def finish(s):
        rows = s["results"]
        blocks = [f"[S{i}] {r['tool']} · {r['task']}\n{r['out']}"
                  for i, r in enumerate(rows, 1)]
        good = {str(i): r["out"][:3000] for i, r in enumerate(rows, 1) if r["ok"]}
        if any(r.get("excerpt") for r in rows):
            blocks.insert(0, "Only a search excerpt was available. Current adoption is unverified.")
            if len(rows) == 2 and rows[0]["tool"] == "pdf" and rows[0]["ok"] and rows[1].get("excerpt"):
                quote = rows[1]["out"].splitlines()[2]
                protocols = list(dict.fromkeys(re.findall(r"\b(?:OSPF|BGP|RIPv2|IS-IS|EIGRP)\b", quote)))
                if protocols and "routing packets between" in rows[0]["out"].lower():
                    blocks.insert(0, "Your notes describe the task of routing packets between networks [S1]. "
                                  "The search excerpt names specific protocols, including "
                                  + ", ".join(protocols) + " [S2].")
        elif len(rows) > 1 and len(good) == len(rows) and not s.get("money"):
            try:
                summary = model(FINAL, {"question": s["question"], "steps": good})["summary"]
                refs = set(re.findall(r"\[S(\d+)\]", summary))
                if refs == set(good) and "://" not in summary:
                    blocks.insert(0, summary)
            except Exception:
                pass
        if len(good) != len(rows):
            blocks.insert(0, "Incomplete answer. Check the tool results below.")
        return {"answer": "\n\n".join(blocks)}

    graph = StateGraph(State)
    for name, fn in (("plan", prepare), ("run", execute), ("finish", finish)):
        graph.add_node(name, fn)
    graph.add_edge(START, "plan")
    graph.add_edge("plan", "run")
    graph.add_conditional_edges("run", lambda s: "run" if len(s["results"]) < len(s["steps"]) else "finish")
    graph.add_edge("finish", END)
    return graph.compile()


def ask(agent, memory, question):
    recent = [{"question": r["question"], "answer": r["answer"][:1800]}
              for r in memory.history(limit=4)]
    result = agent.invoke({"question": question, "history": recent})
    if any(r["ok"] for r in result["results"]):
        memory.save(question, result["steps"][0][1], result["answer"])
    elif PERSON.fullmatch(question) and result["steps"][0][0] == "web":
        memory.save(question, result["steps"][0][1], "Person lookup incomplete. No verified answer.")
    return result["answer"]


def main():
    load_dotenv(ROOT / ".env")
    DATA.mkdir(exist_ok=True)
    agent = build_agent()
    help_text = "/docs /history /chats /new TITLE /use ID /pdf Q /web Q /calc EXPR /exit"
    print("OmniMind |", help_text)
    print("Gemini may receive recent chat and tool outputs. DDGS may receive planned web queries.")
    print("USD to INR conversions request only the currency pair from Frankfurter.")
    print("Use /pdf for private document questions. Separate manual steps using |.")
    with closing(Memory(DATA / "chat.sqlite3")) as memory:
        while True:
            q = input(f"Chat {memory.current} > ").strip()
            cmd, _, arg = q.partition(" ")
            try:
                if q in ("exit", "/exit", "quit"):
                    break
                elif q == "/help":
                    print(help_text)
                elif q == "/docs":
                    print(*[p.name for p in (DATA / "uploads").glob("*") if p.suffix.lower() == ".pdf"], sep="\n")
                elif q == "/chats":
                    for c in memory.chats():
                        print(c["id"], c["title"])
                elif cmd == "/use":
                    memory.use(int(arg))
                elif cmd == "/new" and arg.strip():
                    memory.new(arg)
                elif q == "/history":
                    for r in memory.history(limit=5):
                        print(r["question"], r["answer"], sep="\n")
                elif q:
                    print(ask(agent, memory, q))
            except ValueError as exc:
                print(exc)


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print("Goodbye.")
