from functools import lru_cache
import numpy as np
from sentence_transformers import SentenceTransformer


@lru_cache(maxsize=1)
def get_model():
    return SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")


def fits(text):
    model = get_model()
    tokens = model.tokenizer(text, truncation=False, verbose=False)["input_ids"]
    return len(tokens) <= model.max_seq_length


def split_long_text(text):
    if fits(text):
        return [text]
    middle = len(text) // 2
    cut = text.rfind(" ", middle // 2, middle + 1)
    if cut <= 0:
        cut = middle
    return split_long_text(text[:cut]) + split_long_text(text[cut:])


def prepare_chunks(chunks):
    passages = []
    for chunk in chunks:
        for number, part in enumerate(split_long_text(chunk["text"]), start=1):
            if part.strip():
                passages.append({
                    "text": part,
                    "metadata": {**chunk["metadata"], "part": number}
                })
    return passages


def encode(texts):
    return get_model().encode(
        texts, batch_size=16, convert_to_numpy=True, normalize_embeddings=True
    )


def search(question, passages, vectors, top_k=3):
    question = question.strip()
    if not question or not fits(question):
        raise ValueError("Enter a short question.")
    scores = vectors @ encode([question])[0]
    return [(passages[i], float(scores[i])) for i in np.argsort(-scores)[:top_k]]
