"""From repo root in the Babeling environment: python scripts/annotation_demo/server.py"""
import json
import logging
import os
import sys
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic_core import from_json

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "services/api/src"), str(ROOT / "packages/babeling-nlp/src")]
os.environ.setdefault("BABELING_PROMPTS_DIR", str(ROOT / "services/api/prompts"))
os.environ.setdefault("DEFINITIONS_DB_PATH", str(ROOT / "data/definitions_v2.sqlite"))

from api.services.annotation import _instructions
from babeling_nlp.define import get_definition_candidates
from babeling_nlp.luna_annotation import client, decode_card, request_body

app = FastAPI(docs_url=None, redoc_url=None)
# Fixed, hand-marked examples keep the experiment independent of translation and alignment calls.
SAMPLES = [
    ("ai", "Dans mes jeunes années, plus vulnérables, mon père me donna un conseil auquel je <PARTNER>n’</PARTNER><TARGET>ai</TARGET> cessé de repenser depuis.",
     "In my younger and more vulnerable years my father gave me some advice that <SOURCE>I’ve</SOURCE> been turning over in my mind ever since."),
    ("avocat", "Son <TARGET>avocat</TARGET> a préparé sa défense.", "His <SOURCE>lawyer</SOURCE> prepared his defense."),
    ("avocat", "Elle coupe un <TARGET>avocat</TARGET> en deux.", "She cuts an <SOURCE>avocado</SOURCE> in half."),
    ("conseil", "Mon père me donna un <TARGET>conseil</TARGET>.", "My father gave me some <SOURCE>advice</SOURCE>."),
]


@app.get("/")
def index():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/samples")
def samples():
    return SAMPLES


def previews(text, sent):
    """Emit only closed JSON strings, never unfinished words or escape sequences."""
    try:
        fields = from_json(text, allow_partial=True)
    except ValueError:
        return
    if not isinstance(fields, dict):
        return
    if "definition" not in sent and fields.get("gloss"):
        sent.add("definition")
        yield {"definition": {k: fields.get(k, "") for k in ("lemma", "pos_form", "gloss")}}
    if "usage" not in sent and fields.get("explanation"):
        sent.add("usage")
        yield {"usage": fields["explanation"]}
    for i, pair in enumerate(fields.get("examples", [])):
        if i not in sent and pair.get("fr") and pair.get("en"):
            sent.add(i)
            yield {"example": pair}


def events(sample):
    word, french, english = sample
    entries = get_definition_candidates(word, "fr")
    body = request_body(_instructions("en", "fr", "en", "fr"), "en", "fr", entries, english, french)
    text, sent = "", set()
    with client().with_options(max_retries=0).responses.create(**body, stream=True) as stream:
        for event in stream:
            if event.type == "response.output_text.delta":
                if not text:
                    yield {"started": True}
                text += event.delta
                yield from previews(text, sent)
            elif event.type == "response.completed":
                card = decode_card(event.response, "en", "fr", word, "fr", entries)
                usage = event.response.usage
                yield {"complete": card, "tokens": [usage.input_tokens, usage.output_tokens] if usage else None}
                return
    raise ValueError("Missing completed response")


@app.post("/run/{index}")
def run(index: int, request: Request):
    if request.headers.get("origin") != "http://127.0.0.1:8787" or request.headers.get("x-demo") != "luna":
        raise HTTPException(403)
    if not 0 <= index < len(SAMPLES):
        raise HTTPException(404)

    def lines():
        try:
            for event in events(SAMPLES[index]):
                yield json.dumps(event) + "\n"
        except Exception as error:
            logging.exception("Demo stream failed")
            yield json.dumps({"error": f"{type(error).__name__} — incomplete card. Check the server log."}) + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store"})


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8787)
