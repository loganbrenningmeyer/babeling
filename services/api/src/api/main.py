import os
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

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
    read_progress,
    translate,
    user_preferences,
)

# -------------------------
# Initialize FastAPI / CORS Middleware
# -------------------------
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
app.include_router(catalog.router)
app.include_router(gutenberg_search.router)
app.include_router(align.router)
app.include_router(annotate.router)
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
