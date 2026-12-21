FROM python:3.11-slim

WORKDIR /app

# System dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    ffmpeg \
    curl \
    ca-certificates \
 && rm -rf /var/lib/apt/lists/*

# Copy API code
COPY services/api ./services/api
COPY scripts/build_gutenberg_search.py ./scripts/build_gutenberg_search.py
COPY packages/binaryalign ./packages/binaryalign
COPY packages/babeling-nlp ./packages/babeling-nlp

ENV PYTHONUNBUFFERED=1 \
    GUTENBERG_CATALOG_PATH=/mnt/data/gutenberg.sqlite \
    PIP_NO_CACHE_DIR=1 \
    BABELING_ALIGN_BACKEND=modal

# Install dependencies
RUN pip install --upgrade pip \
 && pip install packages/binaryalign \
 && pip install packages/babeling-nlp \
 && pip install services/api

# Install spaCy models
RUN pip install https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl \
 && pip install https://github.com/explosion/spacy-models/releases/download/fr_core_news_sm-3.8.0/fr_core_news_sm-3.8.0-py3-none-any.whl \
 && pip install https://github.com/explosion/spacy-models/releases/download/it_core_news_sm-3.8.0/it_core_news_sm-3.8.0-py3-none-any.whl \
 && pip install https://github.com/explosion/spacy-models/releases/download/es_core_news_sm-3.8.0/es_core_news_sm-3.8.0-py3-none-any.whl \
 && pip install https://github.com/explosion/spacy-models/releases/download/pt_core_news_sm-3.8.0/pt_core_news_sm-3.8.0-py3-none-any.whl \
 && pip install https://github.com/explosion/spacy-models/releases/download/de_core_news_sm-3.8.0/de_core_news_sm-3.8.0-py3-none-any.whl

# Start command
# The entrypoint restores the pinned V3 dictionary before starting FastAPI.
COPY services/api/scripts/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
CMD ["/entrypoint.sh"]
