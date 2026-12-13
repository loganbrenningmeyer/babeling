"""Local demo. Run with the Babeling Python environment from the repository root."""
import json
import os
import re
import sqlite3
import sys
from uuid import uuid4
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "packages/babeling-nlp/src"), str(ROOT / "services/api/src")]
DB = ROOT / "work/lexicon-v3-final/definitions.sqlite"
os.environ["DEFINITIONS_DB_PATH"] = str(DB)
os.environ["BABELING_PROMPTS_DIR"] = str(ROOT / "services/api/prompts")
from api.services.annotation import _instructions
from babeling_nlp import define, luna_annotation as luna

VERSION = json.loads(DB.with_name("manifest.json").read_text())["sha256"]
with closing(sqlite3.connect(DB.as_uri() + "?mode=ro", uri=True)) as db:
    assert db.execute("pragma user_version").fetchone()[0] == 3

# Brackets mark aligned spans. Adjacent brackets are joined without spaces.
SAMPLES = [
    ("J’aimerais apprendre [quelque chose] de nouveau.", "I’d like to learn [something] new."),
    ("Elle cherche [quelque chose] à boire.", "She’s looking for [something] to drink."),
    ("Je [ne] comprends [pas] la question.", "I [don’t] understand the question."),
    ("Il [n’]aime [pas] le café.", "He [doesn’t] like coffee."),
    ("[J’][ai] une petite maison.", "[I have] a small house."),
    ("Nous [avons] deux vélos.", "We [have] two bicycles."),
    ("Elle [avait] un vieux piano.", "She [had] an old piano."),
    ("[J’][ai] déjà fini.", "[I’ve] already finished."),
    ("Les oiseaux [volent] au-dessus du lac.", "The birds [fly] over the lake."),
    ("Un inconnu a [volé] mon sac.", "A stranger [stole] my bag."),
    ("Le papillon [volait] entre les fleurs.", "The butterfly [flew] among the flowers."),
    ("Ils [volent] des bijoux.", "They [steal] jewelry."),
    ("Elle [avait besoin de] repos.", "She [needed] rest."),
    ("Nous [avons besoin de] temps.", "We [need] time."),
    ("Je [n’][ai] cessé de penser à vous.", "I[’ve] never stopped thinking about you."),
]


def heading(fr):
    return " … ".join(re.findall(r"\[([^]]+)\]", fr.replace("][", "")))


def annotate(index):
    fr, en = SAMPLES[index]
    form = heading(fr)
    parts = re.findall(r"[^’ …]+", form)
    queries = [form, *(part for part in parts if len(part)>1)]
    if " … " in form:
        queries += ["ne pas", "ne"]
    entries = []
    for word in dict.fromkeys(queries):
        for row in define.get_definition_candidates(word, "fr"):
            if row not in entries:
                entries.append(row)
    candidates = define.model_candidates(entries, "en")
    instructions = _instructions("en", "fr", "en", "fr") + """
Selection override: all TARGET spans together are one selection, possibly discontinuous.
Explain that entire selection. Give its actual pronunciation in ipa_form. For a conventional
phrase return its canonical French expression as lemma, even if absent from candidates.
Normalize split negative ne or n’ plus pas to ne … pas (adv). For subject + auxiliary
or verb, use the verb infinitive as lemma and distinguish auxiliary from possession.
For other groups choose the reusable lexical unit in context, including essential
particles. Use a sense ID only for the exact lemma and meaning. Teach the chosen meaning in both examples."""
    body = luna.request_body(instructions, "en", "fr", candidates,
                             en.replace("[", "<SOURCE>").replace("]", "</SOURCE>"),
                             fr.replace("][", "").replace("[", "<TARGET>").replace("]", "</TARGET>"))
    partial = ""
    last = None
    with luna.client().responses.create(**body, stream=True) as stream:
        for event in stream:
            if event.type == "response.output_text.delta":
                partial += event.delta
                if '"' in event.delta:
                    preview = luna._preview(partial, "en", "fr", form)
                    if preview and preview != last:
                        yield preview
                        last = preview
            elif event.type == "response.completed":
                card = luna.decode_card(event.response, "en", "fr", form, "fr", candidates)
                d = card["definition"]
                sid = json.loads(event.response.output_text)["sense_id"]
                matches = [s for c in candidates if c["lemma"] == d["lemma"] and c["pos"] == d["pos_lemma"]
                           for s in c["senses"] if s["id"] == sid]
                if len(parts) > 1:
                    d["ipa_form"] = json.loads(event.response.output_text)["ipa_form"]
                if " … " in form:
                    d["ipa_form"] = "/n … pa/" if form.startswith("n’") else "/nə … pa/"
                yield dict(card, sense=sid if len(matches) == 1 else "", index=index, version=VERSION)
                return
    raise ValueError("Incomplete annotation")


def classify(card, choices):
    def describe(c):
        d = c["definition"]
        return dict(lemma=d["lemma"], gloss=d["gloss"], sentence=SAMPLES[c["index"]],
                    usage=c["usage"]["explanation"])
    options = {str(k): describe(v) for k, v in choices.items()}
    schema = {"type": "object", "additionalProperties": False, "required": ["match"],
              "properties": {"match": {"type": "string", "enum": [*options, "new", "uncertain"]}}}
    response = luna.client().responses.create(
        model="gpt-6-luna", reasoning={"effort": "low"}, store=False,
        instructions="Match the incoming French sense to an existing vocabulary card. Merge paraphrases of the same meaning. Separate distinct meanings including auxiliary and possession. If none match return new. If ambiguous return uncertain.",
        input=json.dumps(dict(incoming=describe(card), options=options), ensure_ascii=False),
        text={"format": {"type": "json_schema", "name": "choice", "strict": True, "schema": schema}})
    key = json.loads(response.output_text)["match"]
    if key not in options and key not in ("new", "uncertain"):
        raise ValueError("Invalid match")
    return key


STORE = ROOT / "work/vocab-demo.sqlite"
lock = Lock()
completed = {}


def update(action, index, token=None):
    with lock, closing(sqlite3.connect(STORE)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS contexts (sample INTEGER UNIQUE, entry INTEGER, data TEXT)")
        if action == "remove":
            db.execute("DELETE FROM contexts WHERE sample=?", (index,))
        rows = [dict(json.loads(data), entry=e) for e, data in db.execute("SELECT entry,data FROM contexts ORDER BY rowid")]
        if action != "save" or any(c["index"] == index for c in rows):
            return rows
        card = completed[(index, token)].copy()
        def identity(c):
            d = c["definition"]
            return d["lemma"].casefold(), d["pos_lemma"]
        peers = [c for c in rows if identity(c) == identity(card)]
        entry = max((c["entry"] for c in rows), default=0) + 1
        reason = "First meaning"
        exact = {c["entry"] for c in peers if card["sense"] and
                 (c["version"], c["sense"]) == (card["version"], card["sense"])}
        if len(exact) == 1:
            entry = exact.pop()
            reason = "Dictionary match"
        elif peers:
            choice = classify(card, {c["entry"]: c for c in peers})
            if choice.isdigit():
                entry = int(choice)
                reason = "Luna matched an existing meaning"
            else:
                reason = "Luna found a new meaning" if choice == "new" else "Uncertain · kept separate"
        card["reason"] = reason
        db.execute("INSERT INTO contexts VALUES (?,?,?)", (index, entry, json.dumps(card)))
        return rows + [dict(card, entry=entry)]


class Handler(BaseHTTPRequestHandler):
    def headers_for(self, mime):
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()

    def send(self, value):
        self.wfile.write((json.dumps(value) + "\n").encode())
        self.wfile.flush()

    def do_GET(self):
        if self.headers.get("Host") != "127.0.0.1:8767":
            return self.send_error(403)
        if self.path == "/":
            self.headers_for("text/html")
            self.wfile.write((HERE / "index.html").read_bytes())
        elif self.path == "/data":
            self.headers_for("application/json")
            self.send(dict(samples=SAMPLES, saved=update("list", None), version=VERSION[:10]))
        else:
            self.send_error(404)

    def do_POST(self):
        host = self.headers.get("Host")
        match = re.fullmatch(r"/(lookup|save|remove)/([0-9]{1,2})", self.path)
        if host != "127.0.0.1:8767" or self.headers.get("Origin") != "http://" + host:
            return self.send_error(403)
        if not match or int(match[2]) >= len(SAMPLES):
            return self.send_error(404)
        action, index = match[1], int(match[2])
        self.headers_for("application/x-ndjson")
        try:
            if action == "lookup":
                for event in annotate(index):
                    if "definition" in event:
                        event["token"] = uuid4().hex
                        completed[(index, event["token"])] = event
                    self.send(event)
            else:
                self.send(dict(saved=update(action, index, self.headers.get("X-Annotation"))))
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as error:
            self.log_error("%s failed: %s", action, type(error).__name__)
            self.send({"error": type(error).__name__ + " · Please retry."})


if __name__ == "__main__":
    print("http://127.0.0.1:8767", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8767), Handler).serve_forever()
