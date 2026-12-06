"""Read-only release and provider checks, plus the paid worker canary used at launch."""
import asyncio
import hashlib
import inspect
import subprocess
import sys
import time
from pathlib import Path

import modal
from modal._utils.async_utils import synchronizer
import psycopg
from modal.client import _Client
from modal_proto import api_pb2

import build_catalog as build
import repair_catalog
from api.config import PROMPTS_DIR
from api.database.dev_tunnel import database_connection
from api.schemas.align import AlignRequest, ModelAlignment
from api.services.aligner import READER_ALIGNMENT_VERSION, reader_alignment
from repair_catalog import structurally_valid

APP = "babeling-catalog-epub-student-v2"
APP_ID = "ap-90cyVpfYosYTaO82q2ICMn"
FUNCTION_ID = "fu-z7UtZvOGdeN2lScVGZHVjH"
MODEL = "gpt-6-luna"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def live_catalog(rows, release):
    with database_connection() as (url, _):
        require(url.database == "railway", "Expected production Railway database")
        with psycopg.connect(url.set(drivername="postgresql").render_as_string(hide_password=False),
                             options="-c default_transaction_read_only=on", connect_timeout=15) as db:
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            titles = dict(db.execute("SELECT book_id, original_lang FROM catalog_books"))
            directions = set(db.execute("SELECT book_id, reading_lang, reference_lang FROM catalog_language_pairs"))
            editions = set(db.execute("""SELECT e.book_id, e.lang, d.src_text_hash
                FROM catalog_editions e JOIN documents d ON e.document_id=d.id"""))
            counts = set(db.execute("""SELECT e.book_id, t.src_lang, t.tgt_lang, count(*)
                FROM catalog_editions e JOIN document_pages p ON p.document_id=e.document_id
                JOIN page_translations t ON t.document_page_id=p.id GROUP BY 1,2,3"""))
            # Use the release verifier's canonical JSONB and page ordering.
            digests = set(db.execute("""SELECT e.book_id, e.lang, md5(string_agg(md5(jsonb_build_array(
                p.page_number,p.src_text,t.src_lang,t.tgt_lang,t.translated_text,t.alignment_data)::text),
                '' ORDER BY p.page_number,t.src_lang,t.tgt_lang))
                FROM catalog_editions e JOIN document_pages p ON p.document_id=e.document_id
                LEFT JOIN page_translations t ON t.document_page_id=p.id GROUP BY 1,2"""))
            require(digests == set(map(tuple, build.read(release / "production/live-digests.json"))),
                    "Live page text or alignment digest differs from the December release")
    require(titles == {r["id"]: r["source"] for r in rows}, "Live original or title roster differs")
    want_directions, want_editions, want_counts = set(), set(), set()
    for r in rows:
        slug, src = r["id"], r["source"]
        m = build.read(Path(r["bundle"]) / "manifest.json")
        identity = sha((sha((m["signature"] + m["source_file_sha256"]).encode()) + ":" + r["edition_revision"]).encode())
        for lang in m["languages"]:
            want_editions.add((slug, lang, sha(f"catalog-v1:{identity}:{lang}".encode())))
        for tgt in r["existing"]:
            for a, b in ((src, tgt), (tgt, src)):
                want_directions.add((slug, a, b))
                want_counts.add((slug, a, b, r["pages"]))
    for actual, expected, label in [(directions, want_directions, "pairs"), (editions, want_editions, "revisions"),
                                    (counts, want_counts, "page counts")]:
        require(actual == expected, f"Live {label} differ: {sorted(actual ^ expected)[:5]}")
    return dict(titles=len(titles), editions=len(editions), reader_directions=len(directions),
                page_translations=sum(row[3] for row in counts))


@synchronizer.create_blocking
async def deployment():
    client = await _Client.from_env()
    app = await client.stub.AppGetByDeploymentName(api_pb2.AppGetByDeploymentNameRequest(name=APP, environment_name="main"))
    require(app.app_id == APP_ID, "Student app identity changed")
    history = await client.stub.AppDeploymentHistory(api_pb2.AppDeploymentHistoryRequest(app_id=app.app_id))
    require([h.version for h in history.app_deployment_histories] == [1], "Student deployment changed since release")
    layout = (await client.stub.AppGetLayout(api_pb2.AppGetLayoutRequest(app_id=app.app_id))).app_layout
    require(layout.function_ids.get("AlignService.*") == FUNCTION_ID, "Student class function changed")
    fn = next(o for o in layout.objects if o.object_id == FUNCTION_ID)
    require("align" in fn.function_handle_metadata.method_handle_metadata, "Missing student align method")


def providers(release):
    root = build.ROOT
    paths = {name: str(Path(inspect.getfile(fn)).resolve()) for name, fn in (
        ("request_body", build.luna_translation.request_body), ("load_prompt", build.load_prompt),
        ("translation_batch", build.translation_batch), ("collect_batch", build.collect_batch),
        ("retranslate", repair_catalog.retranslate), ("acceptance_errors", build.acceptance_errors),
        ("reader_alignment", reader_alignment))}
    require(all(Path(path).is_relative_to(root) for path in paths.values()), "Imported stale catalog code")
    prompt = (PROMPTS_DIR / "translate_keyed.txt").resolve()
    require(prompt == root / "services/api/prompts/translate_keyed.txt", "Wrong prompt directory")
    require(build.luna_translation.MODEL == MODEL, "Wrong translation model")
    api = build.luna_translation.client()
    require(str(api.base_url).rstrip("/") == "https://api.openai.com/v1", "Unexpected OpenAI endpoint")
    require(api.models.retrieve(MODEL).id == MODEL, "Luna model unavailable")
    api.batches.list(limit=1)  # Auth and Batch API read access only.
    student = build.read(release / "student-confirmed.json")
    require(student["app"] == APP, "Release worker mismatch")
    deployment()
    worker = modal.Cls.from_name(APP, "AlignService", environment_name="main")()
    worker.align.hydrate()
    identity = dict(app=APP, environment="main", method="AlignService.align", version=1,
                    app_id=APP_ID, function_id=FUNCTION_ID, sha256=student["sha256"])
    evidence = dict(python=sys.executable, imports=paths, prompt=str(prompt), prompt_sha256=sha(prompt.read_bytes()),
                    model=MODEL, provider=str(api.base_url), batch_endpoint="/v1/responses",
                    release_container=student["container"], worker=identity)
    return api, worker, evidence


def score_with(worker, req):
    return reader_alignment(req, ModelAlignment.model_validate(worker.align.remote(req.model_dump())))


def worker_files(identity):
    expected = {"/model/align.ckpt": identity["sha256"]}
    for path in ("services/api/src/api/modal_align.py", "packages/babeling-nlp/src/babeling_nlp/align.py"):
        expected[f"/app/{path}"] = sha((build.ROOT / path).read_bytes())
    return expected


@synchronizer.create_blocking
async def active_canary_task():
    client = await _Client.from_env()
    async def poll():
        while True:
            rows = await client.stub.TaskList(api_pb2.TaskListRequest(environment_name="main"))
            tasks = [r.task_id for r in rows.tasks if r.app_id == APP_ID]
            require(len(tasks) <= 1, f"Multiple student tasks available for verification: {tasks}")
            if tasks:
                return tasks[0]
            await asyncio.sleep(1)
    return await asyncio.wait_for(poll(), timeout=120)


@synchronizer.create_blocking
async def logged_canary_task(call_id):
    async def poll():
        while True:
            task = await _logged_canary_task(call_id)
            if task:
                return task
            await asyncio.sleep(1)
    return await asyncio.wait_for(poll(), timeout=120)


async def _logged_canary_task(call_id):
    """Modal can omit task_id from the graph even after a successful call."""
    client = await _Client.from_env()
    request = api_pb2.AppGetLogsRequest(app_id=APP_ID, function_call_id=call_id, timeout=5)
    async for batch in client.stub.AppGetLogs.unary_stream(request):
        if (batch.function_id == FUNCTION_ID and batch.task_id
                and any(item.function_call_id == call_id for item in batch.items)):
            return batch.task_id
    return None


def paid_canary(worker, identity):
    """Score one sentence, then hash the checkpoint in the exact task that served it."""
    req = AlignRequest(src_lang="en", tgt_lang="fr", paragraphs=[dict(par_id=0, sentences=[
        dict(sent_id=0, source="The door is open.", target="La porte est ouverte.")])])
    call = worker.align.spawn(req.model_dump())
    print(f"Started student check {call.object_id}; locating live worker", flush=True)
    task = active_canary_task()
    expected = worker_files(identity)
    # Capture the files while the cold worker is loading. Call logs can arrive
    # after Modal has already reclaimed the container.
    print(f"Hashing student files in {task}", flush=True)
    deadline = time.monotonic() + 90
    while True:
        result = subprocess.run([str(Path(sys.executable).with_name("modal")), "container", "exec", task,
                                 "--", "sha256sum", *expected], capture_output=True, text=True, timeout=120)
        hashes = {parts[1]: parts[0] for line in result.stdout.splitlines() if len(parts := line.split()) == 2}
        if any(path in hashes for path in expected):
            break
        require(time.monotonic() < deadline, f"Could not read student files in {task}")
        time.sleep(1)
    require(result.returncode == 0 and hashes == expected, f"Student checkpoint or loader mismatch in {task}: {hashes}")
    model = ModelAlignment.model_validate(call.get(timeout=600))
    graph = call.get_call_graph()
    tasks = {i.task_id for i in graph if i.function_call_id == call.object_id and i.task_id}
    if not tasks:
        print(f"Waiting for Modal to attribute call {call.object_id}", flush=True)
        tasks = {logged_canary_task(call.object_id)}
    require(tasks == {task}, f"Scoring task {tasks} differs from verified task {task}")
    alignment = reader_alignment(req, model)
    require(alignment.reader_alignment_version == READER_ALIGNMENT_VERSION and structurally_valid(alignment, req)
            and any(alignment.align.src_to_tgt.values()), "Student canary failed reader validation")
    return dict(task=task, call_id=call.object_id, worker=identity, files=hashes, reader_version=alignment.reader_alignment_version)
