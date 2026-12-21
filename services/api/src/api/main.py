import os
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from babeling_nlp.preview_ranking import preload_pipelines
from api.database.init_db import ensure_database_compatibility
from api.services.translation_pipeline import TranslationFailedError
from api.routes import (
    align,
    annotate,
    catalog,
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
app = FastAPI()


@app.exception_handler(TranslationFailedError)
async def translation_failed(request: Request, exc: TranslationFailedError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": str(exc)})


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
model_count, model_seconds = preload_pipelines()
print(f"Preloaded {model_count} dictionary spaCy models in {model_seconds:.2f}s", flush=True)
# The dictionary inspector is a local diagnostic, including unpublished rebuilds.
if not os.getenv("RAILWAY_ENVIRONMENT_ID") and os.environ["CORS_ORIGINS"].startswith(("http://localhost:", "http://127.0.0.1:")):
    from api.routes import dictionary
    from babeling_nlp import define

    # A git-ignored symlink lets a local reader test a build across reloads.
    local_dictionary = Path(__file__).resolve().parents[4] / "data/reader-local.sqlite"
    if local_dictionary.is_file():
        define.DB_PATH = local_dictionary.resolve()
    app.include_router(dictionary.router)
    if os.getenv("BABELING_ARABIC_BETA") == "1":
        from api.routes.arabic_demo import router as arabic_demo_router

        app.include_router(arabic_demo_router)

app.include_router(catalog.router)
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
