import os
from contextlib import closing, contextmanager
from functools import lru_cache
from hashlib import sha256
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from threading import RLock
from typing import Annotated

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StringConstraints

from rag.conversation import ask
from rag.document_loader import load_pdf
from rag.gemini import GeminiError
from rag.memory import Memory
from rag.vector_store import sync_index

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
ORIGINS = [f"http://{host}:{port}" for host in ("localhost", "127.0.0.1")
           for port in (5173, 8765)]
LIMIT = 15 * 1024 * 1024


class NewChat(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class Question(BaseModel):
    session_id: int = Field(gt=0, le=2**63 - 1)
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    direct: bool = False


def create_app(data=ROOT / "data", cloud=None):
    app = FastAPI(title="OmniMind", version="0.6")
    uploads = data / "uploads"
    lock = RLock()
    if cloud is None:
        cloud = bool(os.getenv("GEMINI_API_KEY", "").strip())

    app.add_middleware(CORSMiddleware, allow_origins=ORIGINS,
                       allow_methods=["GET", "POST", "DELETE"],
                       allow_headers=["Content-Type"])

    @app.middleware("http")
    async def check_origin(request, call_next):
        origin = request.headers.get("origin")
        if origin and origin not in ORIGINS:
            return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
        return await call_next(request)

    @lru_cache(maxsize=1)
    def library():
        return sync_index(uploads, data / "index")

    def refresh():
        library.cache_clear()
        try:
            library()
        except Exception as exc:
            raise HTTPException(503, "Index update failed. Check model and storage.") from exc

    @contextmanager
    def session(number=None):
        data.mkdir(parents=True, exist_ok=True)
        with closing(Memory(data / "chat.sqlite3")) as memory:
            if number is not None:
                if not any(r["id"] == number for r in memory.chats()):
                    raise HTTPException(404, "Chat not found")
                memory.current = number
            yield memory

    def documents():
        uploads.mkdir(parents=True, exist_ok=True)
        return {sha256(p.name.encode()).hexdigest(): p for p in sorted(uploads.iterdir())
                if p.is_file() and not p.is_symlink() and p.suffix.lower() == ".pdf"}

    @app.get("/health")
    def health():
        return {"status": "ok", "gemini_configured": cloud}

    @app.get("/documents")
    def list_documents():
        with lock:
            return [{"id": key, "name": p.name, "bytes": p.stat().st_size}
                    for key, p in documents().items()]

    @app.post("/upload", status_code=201)
    def upload(files: list[UploadFile]):
        if not 1 <= len(files) <= 5:
            raise HTTPException(422, "Choose 1 to 5 PDFs")
        with lock:
            names = {p.name.casefold() for p in documents().values()}
            with TemporaryDirectory(dir=data) as tmp:
                batch = []
                for item in files:
                    name = item.filename or ""
                    if (not name or len(name) > 150 or PureWindowsPath(name).name != name
                            or any(c in name for c in '<>:"/\\|?*')
                            or "\x00" in name or Path(name).suffix.lower() != ".pdf"
                            or getattr(os.path, "isreserved", lambda n: PureWindowsPath(n).is_reserved())(name)):
                        raise HTTPException(400, "Invalid PDF filename")
                    if name.casefold() in names or (uploads / name).exists():
                        raise HTTPException(409, f"Duplicate name: {name}")
                    names.add(name.casefold())
                    raw = item.file.read(LIMIT + 1)
                    if len(raw) > LIMIT:
                        raise HTTPException(413, "Maximum 15 MiB per PDF")
                    path = Path(tmp) / name
                    path.write_bytes(raw)
                    try:
                        if not raw.startswith(b"%PDF-") or not load_pdf(path):
                            raise ValueError()
                    except Exception:
                        raise HTTPException(422, f"Unreadable or image-only PDF: {name}") from None
                    batch.append(path)

                added = []
                try:
                    for path in batch:
                        dest = uploads / path.name
                        path.rename(dest)
                        added.append(dest)
                    refresh()
                except Exception:
                    for dest in added:
                        dest.unlink(missing_ok=True)
                    raise
                return {"uploaded": [p.name for p in added], "passages": library()[0].ntotal}

    @app.delete("/documents/{id}")
    def delete_document(id: str):
        with lock:
            path = documents().get(id)
            if not path:
                raise HTTPException(404, "Document not found")
            with TemporaryDirectory(dir=data) as tmp:
                backup = path.rename(Path(tmp) / path.name)
                try:
                    refresh()
                except Exception:
                    backup.rename(path)
                    raise
            return {"deleted": path.name}

    @app.post("/sessions", status_code=201)
    def new_chat(body: NewChat):
        with lock, session() as memory:
            memory.new(body.title)
            return {"id": memory.current, "title": body.title}

    @app.get("/sessions")
    def chats():
        with lock, session() as memory:
            return [dict(row) for row in memory.chats()]

    @app.get("/history/{id}")
    def history(id: int):
        with lock, session(id) as memory:
            return [dict(row) for row in memory.history(limit=-1)]

    @app.delete("/history/{id}")
    def clear(id: int):
        with lock, session(id) as memory:
            memory.clear()
            return {"cleared": id}

    @app.post("/chat")
    def chat(body: Question):
        with lock, session(body.session_id) as memory:
            index, passages = library()
            if not index.ntotal:
                raise HTTPException(409, "Upload a readable PDF first")
            try:
                query, response = ask(body.question, memory, index, passages, cloud, body.direct)
            except GeminiError as exc:
                raise HTTPException(502, str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            return {"session_id": body.session_id, "query": query, "answer": response}

    return app
