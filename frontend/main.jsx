import React, { useEffect, useState, useRef } from "react";
import { createRoot } from "react-dom/client";
import { motion } from "framer-motion";
import {
  BookOpen,
  FileText,
  PanelLeft,
  Sun,
  Moon,
  ArrowUp,
  Trash2,
  MessageSquare,
  MessagesSquare,
  Paperclip,
  CloudUpload,
  Plus,
  Search,
  X,
  Globe,
  Calculator,
  Sparkles,
  ChevronDown,
  ListChecks,
  LoaderCircle,
  ChevronRight,
  LibraryBig,
  RefreshCw,
  CircleAlert,
  Clock3,
} from "lucide-react";
import { api, explain } from "./api";
import { AgentReply } from "./AgentReply";
import { modes, requestFor } from "./agent";
import { Book } from "./Answer";
import "@fontsource-variable/manrope";
import "@fontsource-variable/newsreader";
import "./style.css";

const prompts = [
  [
    ListChecks,
    "Summarize a PDF",
    "Summarize the main points in my documents.",
    "pdf",
  ],
  [Globe, "Search the web", "What is the latest stable Python release?", "web"],
  [Calculator, "Calculate", "25% of 48500", "calc"],
];
function Waiting({ label }) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const start = Date.now();
    const timer = setInterval(
      () => setSeconds(Math.floor((Date.now() - start) / 1000)),
      1000,
    );
    return () => clearInterval(timer);
  }, []);
  return (
    <div className="agent-progress">
      <div>
        <LoaderCircle className="animate-spin" />
        <b role="status">{label}…</b>
        <span role="timer">{seconds}s</span>
      </div>
      {seconds >= 15 && (
        <small>Still waiting for the server. You can keep this tab open.</small>
      )}
    </div>
  );
}

function App() {
  const [fresh, setFresh] = useState(false);
  const [tool, setTool] = useState("auto");
  const ToolIcon = {
    auto: Sparkles,
    pdf: FileText,
    web: Globe,
    calc: Calculator,
  }[tool];
  const [dark, theme] = useState(localStorage.theme === "dark");
  const [open, sidebar] = useState(innerWidth >= 800);
  const [docs, files] = useState([]),
    [chats, sessions] = useState([]),
    [id, select] = useState(null);
  const [turns, history] = useState([]),
    [draft, type] = useState(""),
    [direct, toggle] = useState(false);
  const [cloud, mode] = useState(null),
    [busy, working] = useState(""),
    [error, warn] = useState("");
  const [filter, find] = useState(""),
    [drag, hover] = useState(false),
    [pending, queue] = useState("");
  const picker = useRef(),
    field = useRef(),
    end = useRef(),
    modal = useRef(),
    title = useRef(),
    locked = useRef(false);
  const current = chats.find((s) => s.id === id);
  function closeMobile() {
    if (innerWidth < 800) sidebar(false);
  }
  async function run(label, task) {
    if (locked.current) return;
    locked.current = true;
    working(label);
    warn("");
    try {
      await task();
    } catch (e) {
      warn(explain(e));
    } finally {
      locked.current = false;
      working("");
    }
  }
  async function switchChat(n) {
    const { data } = await api.get("/history/" + n);
    select(n);
    localStorage.chat = String(n);
    history(data);
    type("");
    toggle(false);
    setTool("auto");
    setFresh(false);
    closeMobile();
  }
  function boot(preserve = false) {
    run("Connecting", async () => {
      const [health, d, s] = await Promise.all(
        ["/health", "/documents", "/sessions"].map((p) => api.get(p)),
      );
      const active =
        s.data.find((c) => c.id === Number(localStorage.chat)) ||
        s.data.find((c) => c.active) ||
        s.data[0];
      await switchChat(active.id);
      if (preserve) {
        type(draft);
        setTool(tool);
        toggle(direct);
        setFresh(fresh);
      }
      mode(health.data.gemini_configured);
      files(d.data);
      sessions(s.data);
    });
  }
  useEffect(() => {
    boot();
  }, []);
  useEffect(() => {
    localStorage.theme = dark ? "dark" : "light";
  }, [dark]);
  useEffect(() => {
    const node = end.current?.previousElementSibling;
    if (node)
      node.scrollIntoView({
        block:
          node.offsetHeight > node.closest(".scroll").clientHeight
            ? "start"
            : "end",
      });
  }, [turns, pending]);
  function create(e) {
    e.preventDefault();
    const name = title.current.value.trim();
    if (!name) return;
    modal.current.close();
    run("Creating chat", async () => {
      const { data } = await api.post("/sessions", { title: name });
      sessions([data, ...chats]);
      find("");
      await switchChat(data.id);
    });
  }
  function upload(list) {
    hover(false);
    closeMobile();
    const batch = Array.from(list);
    if (!batch.length) return;
    if (
      batch.length > 5 ||
      batch.some(
        (f) =>
          !f.name.toLowerCase().endsWith(".pdf") || f.size > 15 * 1024 * 1024,
      )
    ) {
      warn("Choose up to 5 PDFs, each no larger than 15 MiB.");
      return;
    }
    run("Indexing PDFs", async () => {
      const form = new FormData();
      batch.forEach((f) => form.append("files", f));
      await api.post("/upload", form);
      files((await api.get("/documents")).data);
    });
  }
  function remove(d) {
    if (
      confirm(
        "Delete " +
          d.name +
          " from disk and search for all chats? Previous answers will remain.",
      )
    ) {
      closeMobile();
      run("Removing PDF", async () => {
        await api.delete("/documents/" + d.id);
        files(docs.filter((f) => f.id !== d.id));
      });
    }
  }
  function clear() {
    if (confirm("Clear the messages in this chat?"))
      run("Clearing", async () => {
        await api.delete("/history/" + id);
        history([]);
      });
  }
  function send(
    text = draft,
    memory = !direct,
    selected = tool,
    repeat = false,
  ) {
    if (!id || !text.trim() || busy) return;
    let body;
    try {
      body = requestFor(text, selected, id, memory, docs.length > 0);
    } catch (e) {
      warn(e.message);
      return;
    }
    const label = {
      auto: "Working on your question",
      web: "Searching the web",
      pdf: "Reading your PDFs",
      calc: "Calculating",
    }[selected];
    run(label, async () => {
      queue(body.question);
      if (!repeat) type("");
      try {
        const start = performance.now();
        const { data } = await api.post("/agent/chat", {
          ...body,
          refresh_web: repeat || fresh,
        });
        const elapsed = ((performance.now() - start) / 1000).toFixed(1);
        if (!Array.isArray(data.steps) || typeof data.answer !== "string")
          throw Error("Unexpected agent response. Check main:app.");
        history((old) => [
          ...old,
          {
            ...data,
            elapsed,
            question: body.question,
            memory: body.use_memory,
          },
        ]);
      } catch (e) {
        if (!repeat) type(text);
        if (e.response?.status === 503)
          throw Error(
            "Service unavailable. Check FastAPI and your Gemini configuration, then retry.",
          );
        if (e.response?.status === 429)
          throw Error("Request limit reached. Wait before trying again.");
        if (
          e.response?.status === 404 &&
          e.response?.data?.detail === "Not Found"
        )
          throw Error("Agent endpoint missing. Start main:app on port 8765.");
        throw e;
      } finally {
        queue("");
      }
    });
  }
  function retry(question, memory) {
    send(question, memory, "auto", true);
  }
  const composer = (
    <div className="composer">
      <textarea
        aria-label="Ask a question"
        ref={field}
        value={draft}
        onChange={(e) => type(e.target.value)}
        maxLength={1000}
        placeholder={modes[tool][1]}
        disabled={!!busy}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            send();
          }
        }}
      />
      <div className="controls">
        <label className="tool-select">
          <ToolIcon />
          <span>{modes[tool][0]}</span>
          <ChevronDown />
          <select
            aria-label="Research mode"
            value={tool}
            onChange={(e) => setTool(e.target.value)}
            disabled={!!busy}
          >
            {Object.entries(modes).map(([key, [name]]) => (
              <option key={key} value={key}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <button
          className="clip"
          aria-label="Attach PDFs"
          disabled={!!busy || !id}
          onClick={() => picker.current.click()}
        >
          <Paperclip />
        </button>
        <button
          className="memory"
          disabled={!!busy}
          aria-pressed={!direct}
          title="Use previous turns for context. Successful replies are still saved."
          onClick={() => toggle(!direct)}
        >
          <MessagesSquare />
          {direct ? "Memory off" : "Memory on"}
        </button>
        <span className={"hint ml-auto" + (draft.length >= 800 ? " near" : "")}>
          {draft.length >= 800 ? draft.length + " / 1000" : "Enter to send"}
        </span>
        <button
          className="send"
          aria-label="Send question"
          disabled={!!busy || !draft.trim() || !id}
          onClick={() => send()}
        >
          <ArrowUp />
        </button>
      </div>
    </div>
  );
  return (
    <div
      className={"app " + (dark ? "dark" : "")}
      onKeyDown={(e) => {
        if (e.key === "Escape") closeMobile();
      }}
    >
      <input
        type="file"
        multiple
        accept=".pdf"
        hidden
        ref={picker}
        onChange={(e) => {
          upload(e.target.files);
          e.target.value = "";
        }}
      />
      <dialog
        ref={modal}
        onClick={(e) => {
          if (e.target === modal.current) modal.current.close();
        }}
      >
        <form onSubmit={create}>
          <h2>New chat</h2>
          <label>
            Chat name
            <input
              ref={title}
              maxLength={80}
              required
              pattern=".*\S.*"
              placeholder="Computer Networks"
            />
          </label>
          <div className="flex justify-end gap-3">
            <button type="button" onClick={() => modal.current.close()}>
              Cancel
            </button>
            <button className="primary">Create chat</button>
          </div>
        </form>
      </dialog>
      {open && (
        <>
          <div className="shade" onClick={() => sidebar(false)} />
          <aside>
            <div className="brand">
              <BookOpen />
              OmniMind
              <button
                className="ml-auto mobile"
                aria-label="Close sidebar"
                onClick={() => sidebar(false)}
              >
                <X />
              </button>
            </div>
            <button
              className="primary"
              disabled={!!busy || !id}
              onClick={() => {
                title.current.value = "";
                modal.current.showModal();
                title.current.focus();
              }}
            >
              <Plus />
              New chat
            </button>
            <h3>
              Documents <span>{docs.length}</span>
            </h3>
            <button
              className={"drop " + (drag ? "drag" : "")}
              disabled={!!busy || !id}
              onDragOver={(e) => {
                e.preventDefault();
                hover(true);
              }}
              onDragLeave={() => hover(false)}
              onDrop={(e) => {
                e.preventDefault();
                upload(e.dataTransfer.files);
              }}
              onClick={() => picker.current.click()}
            >
              <CloudUpload />
              Upload PDFs<small>Click or drop files here</small>
            </button>
            <div className="docs">
              {docs.map((d) => (
                <div className="file" key={d.id}>
                  <FileText />
                  <div className="truncate" title={d.name}>
                    {d.name}
                    <small>{Math.ceil(d.bytes / 1024)} KB</small>
                  </div>
                  <button
                    aria-label={"Delete " + d.name}
                    className="ml-auto"
                    disabled={!!busy}
                    onClick={() => remove(d)}
                  >
                    <Trash2 />
                  </button>
                </div>
              ))}
            </div>
            <h3>
              Chats<span>{chats.length}</span>
            </h3>
            <div className="search">
              <Search />
              <input
                value={filter}
                onChange={(e) => find(e.target.value)}
                placeholder="Search chats"
                aria-label="Search chats"
              />
            </div>
            <nav>
              {chats
                .filter((c) =>
                  c.title.toLowerCase().includes(filter.toLowerCase()),
                )
                .map((c) => (
                  <button
                    key={c.id}
                    className={c.id === id ? "selected" : ""}
                    disabled={!!busy}
                    onClick={() => run("Opening chat", () => switchChat(c.id))}
                  >
                    <MessageSquare />
                    <span className="truncate">{c.title}</span>
                  </button>
                ))}
              {filter &&
                !chats.some((c) =>
                  c.title.toLowerCase().includes(filter.toLowerCase()),
                ) && <small className="empty">No matching chats</small>}
            </nav>
            <footer>
              <i className={cloud ? "" : "off"} />
              {cloud === null
                ? "Disconnected"
                : cloud
                  ? "Gemini configured"
                  : "Gemini not configured"}
              <button
                className="ml-auto"
                aria-label="Toggle theme"
                onClick={() => theme(!dark)}
              >
                {dark ? <Sun /> : <Moon />}
              </button>
            </footer>
          </aside>
        </>
      )}
      <main>
        <header>
          <button aria-label="Toggle sidebar" onClick={() => sidebar(!open)}>
            <PanelLeft />
          </button>
          <span className="crumb">Workspace</span>
          <ChevronRight className="crumb" />
          <b className="truncate">{current?.title || "OmniMind"}</b>
          <button
            className="ml-auto freshness"
            disabled={!!busy}
            aria-pressed={fresh}
            title="Skip the five-minute web cache for new questions"
            onClick={() => setFresh(!fresh)}
          >
            <RefreshCw />
            {fresh ? "Fresh web" : "Web cache"}
          </button>
          <button
            title="Clear chat"
            aria-label="Clear chat"
            disabled={!turns.length || !!busy}
            onClick={clear}
          >
            <Trash2 />
          </button>
          {!open && (
            <button aria-label="Toggle theme" onClick={() => theme(!dark)}>
              {dark ? <Sun /> : <Moon />}
            </button>
          )}
        </header>
        {error && (
          <div className="alert" role="alert">
            <CircleAlert />
            <span>{error}</span>
            <button disabled={!!busy} onClick={() => boot(true)}>
              Reconnect
            </button>
            <button aria-label="Dismiss" onClick={() => warn("")}>
              <X />
            </button>
          </div>
        )}
        {turns.length || pending ? (
          <section className="scroll">
            <div className="thread">
              {turns.map((t, i) => (
                <div key={id + "-" + i}>
                  <p className="bubble">{t.question}</p>
                  <AgentReply turn={t} retry={retry} busy={!!busy} />
                  {t.elapsed && (
                    <div className="timing">
                      <Clock3 />
                      {t.elapsed}s · {t.steps.length}{" "}
                      {t.steps.length === 1 ? "step" : "steps"}
                      {t.steps.some((step) => step.tool === "web") &&
                        t.status === "complete" && (
                          <button
                            disabled={!!busy}
                            onClick={() => retry(t.question, t.memory)}
                          >
                            <RefreshCw />
                            Run again with fresh search
                          </button>
                        )}
                    </div>
                  )}
                </div>
              ))}
              {pending && (
                <div>
                  <p className="bubble">{pending}</p>
                  <Waiting label={busy} />
                </div>
              )}
              <div ref={end} />
            </div>
          </section>
        ) : (
          <section className="intro">
            <motion.div
              className="welcome"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
            >
              <Book />
              <h1>
                {
                  {
                    auto: "What are you researching?",
                    pdf: "Ask your documents",
                    web: "Explore the web",
                    calc: "What should we calculate?",
                  }[tool]
                }
              </h1>
              <p>
                {tool === "web"
                  ? "Follow the links to check each source and its publication date."
                  : tool === "calc"
                    ? "Try percentages, powers or a follow-up like “Double it.”"
                    : tool === "pdf"
                      ? "Check each answer against the quoted text and page number."
                      : docs.length
                        ? "Explore your PDFs, compare web sources and run calculations."
                        : "Search the web, run calculations or upload PDFs to explore your notes."}
              </p>
              {composer}
              <div className="ideas">
                {prompts.map(([Icon, label, q, pick]) => (
                  <button
                    key={label}
                    disabled={!!busy}
                    onClick={() => {
                      setTool(pick);
                      type(q);
                      if (pick === "pdf" && !docs.length)
                        picker.current.click();
                      field.current.focus();
                    }}
                  >
                    <Icon />
                    {label}
                  </button>
                ))}
              </div>
            </motion.div>
          </section>
        )}
        {busy && !pending && <Waiting label={busy} />}
        {Boolean(turns.length || pending) && (
          <div className="dock">{composer}</div>
        )}
        <div className="note">
          <LibraryBig />
          {cloud
            ? "Gemini may receive context and excerpts. Web searches go to DDGS."
            : "Web searches go to DDGS. All chats share one PDF collection."}
        </div>
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")).render(<App />);
