import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.database.init_db import ensure_database_compatibility
from api.routes import (
    align,
    annotate,
    auth,
    documents,
    glossary_items,
    library,
    page_translations,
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
app.include_router(align.router)
app.include_router(annotate.router)
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(glossary_items.router)
app.include_router(library.router)
app.include_router(page_translations.router)
app.include_router(pronounce.router)
app.include_router(read_progress.router)
app.include_router(translate.router)
app.include_router(user_preferences.router)
