import os
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import http_exception_handler
from starlette.exceptions import HTTPException
from api.config import (
    language_enabled, ARABIC_BETA, KOREAN_BETA, JAPANESE_BETA, LOCAL_HTTPS,
    PORTUGUESE_BETA, PORTUGUESE_DICTIONARY,
)
from api.errors import error_response

from babeling_nlp.preview_ranking import preload_pipelines
from api.database.init_db import ensure_database_compatibility
from api.services.review_choices import review_lifespan
from api.services.translation_pipeline import TranslationFailedError
from api.routes import (
    align,
    annotate,
    catalog,
    catalog_audio,
    guest_dictionary,
    auth,
    documents,
    glossary_items,
    gutenberg_search,
    library,
    page_translations,
    pdf_demo,
    pronounce,
    reader_dictionary,
    read_progress,
    translate,
    user_preferences,
)

# -------------------------
# Initialize FastAPI / CORS Middleware
# -------------------------
# Uvicorn reloads inherit the supervisor's original environment. Refresh the
# local manifest in each new worker, staying inside the opted-in mirror.
mirror = os.getenv("BABELING_CATALOG_MIRROR")
if mirror:
    config = Path.home() / ".config/babeling/catalog-mirror"
    if config.is_file():
        manifest = Path(config.read_text(encoding="utf-8").strip()).expanduser().resolve()
        if manifest.name == "releases.json" and manifest.is_relative_to(Path(mirror).resolve()):
            from api.services.catalog_storage import load_mirror_releases
            load_mirror_releases(Path(mirror).resolve(), manifest)

print("Initializing FastAPI...", flush=False)
app = FastAPI(lifespan=review_lifespan)


@app.exception_handler(TranslationFailedError)
async def translation_failed(request: Request, exc: TranslationFailedError) -> JSONResponse:
    return error_response("translation", exc, 502)


@app.exception_handler(HTTPException)
async def http_failure(request: Request, exc: HTTPException):
    if exc.status_code < 500:
        return await http_exception_handler(request, exc)
    return error_response(request.scope.get("route").name if request.scope.get("route") else "http",
                          exc, exc.status_code)


@app.exception_handler(RequestValidationError)
async def invalid_input(request: Request, exc: RequestValidationError):
    # Validation errors can include the full pasted text or file contents.
    return JSONResponse(status_code=422, content={"detail": "Invalid request", "code": "invalid_input"})


@app.exception_handler(Exception)
async def unexpected_failure(request: Request, exc: Exception):
    return error_response("api", exc)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.environ["CORS_ORIGINS"]],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -------------------------
# Apply legacy schema compatibility / mount API routers
# -------------------------
ensure_database_compatibility()
# Finish before accepting traffic so a reader never races a background load.
model_count, model_seconds = preload_pipelines(enabled=language_enabled)
print(f"Preloaded {model_count} dictionary spaCy models in {model_seconds:.2f}s", flush=True)
# The HTTPS development reader uses production auth but the checkout's dictionary.
origin = os.environ["CORS_ORIGINS"]
loopback = origin.startswith(("http://localhost:", "http://127.0.0.1:"))
local_api = not os.getenv("RAILWAY_ENVIRONMENT_ID")
if local_api and (loopback or LOCAL_HTTPS):
    from babeling_nlp import define

    root = Path(__file__).resolve().parents[4]
    local_dictionary = root / "data/reader-local.sqlite"
    if PORTUGUESE_BETA and PORTUGUESE_DICTIONARY.is_file():
        # This snapshot includes all eight existing languages.
        local_dictionary = PORTUGUESE_DICTIONARY
    elif JAPANESE_BETA:
        local_dictionary = root / "work/japanese-reader/definitions.sqlite"
        if not local_dictionary.is_file():
            raise RuntimeError("Missing local Japanese dictionary")
    elif KOREAN_BETA:
        local_dictionary = Path(os.environ.get("DEFINITIONS_DB_PATH", root / "work/korean-reader/definitions.sqlite"))
    if local_dictionary.is_file():
        define.DB_PATH = local_dictionary.resolve()
        print(f"Using local reader dictionary: {define.DB_PATH}", flush=True)

# Keep the unpublished dictionary inspector restricted to loopback development.
if local_api and loopback:
    from api.routes import dictionary

    app.include_router(dictionary.router)
if local_api and (loopback or LOCAL_HTTPS) and ARABIC_BETA:
    from api.routes.arabic_demo import router as arabic_demo_router

    app.include_router(arabic_demo_router)

app.include_router(catalog.router)
app.include_router(catalog_audio.router)
app.include_router(guest_dictionary.router)
app.include_router(gutenberg_search.router)
app.include_router(align.router)
app.include_router(annotate.router)
app.include_router(reader_dictionary.router)
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(glossary_items.router)
app.include_router(library.router)
app.include_router(page_translations.router)
app.include_router(pdf_demo.router)
app.include_router(pronounce.router)
app.include_router(read_progress.router)
app.include_router(translate.router)
app.include_router(user_preferences.router)
