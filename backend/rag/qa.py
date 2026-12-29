"""Ground each generated claim in a retrieved passage."""
import json
from pydantic import BaseModel, ConfigDict, Field, ValidationError

NO_EVIDENCE = "I couldn't find enough evidence in the retrieved PDF passages."
BAD_RESPONSE = "I couldn't validate the answer. Try a more specific question."


class Claim(BaseModel):
    model_config = ConfigDict(strict=True)
    statement: str
    passage_id: int
    quote: str


class Reply(BaseModel):
    claims: list[Claim] = Field(max_length=6)


def make_context(results, threshold=0.25):
    # Passage IDs belong to this question only. Keep file paths local.
    selected = [p for p, score in results if score >= threshold]
    return {i: p for i, p in enumerate(selected, start=1)}


def answer(question, results, generate):
    context = make_context(results)
    if not context:
        return NO_EVIDENCE

    payload = {
        "question": question,
        "passages": [
            {"id": i, "text": p["text"]} for i, p in context.items()
        ]
    }
    raw = generate(json.dumps(payload, ensure_ascii=False))
    try:
        reply = Reply.model_validate_json(raw)
    except ValidationError:
        return BAD_RESPONSE
    if not reply.claims:
        return NO_EVIDENCE

    lines = []
    for claim in reply.claims:
        passage = context.get(claim.passage_id)
        quote = " ".join(claim.quote.split())
        if not passage or not quote or not claim.statement.strip():
            return BAD_RESPONSE
        if quote not in " ".join(passage["text"].split()):
            return BAD_RESPONSE
        meta = passage["metadata"]
        lines.append(
            f"{claim.statement.strip()}\n"
            f"  {meta['source']} · Page {meta['page']} · “{quote}”"
        )
    return "\n\n".join(lines)
