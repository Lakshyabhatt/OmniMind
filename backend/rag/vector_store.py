import hashlib
import json
from pathlib import Path

import faiss
import numpy as np

from .chunking import split_documents
from .document_loader import load_pdf
from .embeddings import encode, fits, prepare_chunks


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def sync_index(uploads, store):
    uploads.mkdir(parents=True, exist_ok=True)
    store.mkdir(parents=True, exist_ok=True)
    index_path = store / "vectors.faiss"
    meta_path = store / "metadata.json"

    files = {p.name: digest(p) for p in sorted(uploads.iterdir())
             if p.is_file() and p.suffix.lower() == ".pdf"}
    pipeline = [digest(Path(__file__).with_name(name)) for name in
                ("document_loader.py", "chunking.py", "embeddings.py")]

    previous = {}
    rows = {}
    if index_path.exists() and meta_path.exists():
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        if data["pipeline"] == pipeline and data["checksum"] == digest(index_path):
            old = faiss.read_index(str(index_path))
            if old.ntotal == len(data["passages"]):
                previous = data["files"]
                if previous == files:
                    print("Loaded saved index.")
                    return old, data["passages"]
                for i, passage in enumerate(data["passages"]):
                    name = passage["metadata"]["source"]
                    rows.setdefault(name, []).append((i, passage))

    index = faiss.IndexFlatIP(384)
    passages = []
    for name, fingerprint in files.items():
        if previous.get(name) == fingerprint:
            for i, passage in rows.get(name, []):
                index.add(old.reconstruct(i).reshape(1, -1))
                passages.append(passage)
            continue

        print("Indexing", name)
        pages = load_pdf(uploads / name)
        parts = prepare_chunks(split_documents(pages))
        if not parts:
            print("No readable text in", name)
            continue
        vectors = encode([p["text"] for p in parts])
        index.add(np.ascontiguousarray(vectors, dtype="float32"))
        passages.extend(parts)

    temp = store / "vectors.tmp"
    faiss.write_index(index, str(temp))
    data = dict(files=files, pipeline=pipeline, passages=passages,
                checksum=digest(temp))
    meta_temp = store / "metadata.tmp"
    meta_temp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    temp.replace(index_path)
    meta_temp.replace(meta_path)
    return index, passages


def search_index(question, index, passages, top_k=3):
    question = question.strip()
    if index.ntotal == 0 or top_k <= 0:
        return []
    if not question or not fits(question):
        raise ValueError("Enter a short, non-empty question.")

    query = np.ascontiguousarray(encode([question]), dtype="float32")
    scores, ids = index.search(query, min(top_k, index.ntotal))
    return [(passages[i], float(score))
            for i, score in zip(ids[0], scores[0]) if i >= 0]
