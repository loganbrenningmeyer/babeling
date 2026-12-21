FROM python:3.11-slim-bookworm@sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254
ENV NVIDIA_VISIBLE_DEVICES=all NVIDIA_DRIVER_CAPABILITIES=compute,utility \
    PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HF_HOME=/home/voice/cache \
    OMP_NUM_THREADS=3 TOKENIZERS_PARALLELISM=false HF_HUB_DISABLE_XET=1 \
    HF_HUB_DOWNLOAD_TIMEOUT=120 HF_HUB_DISABLE_PROGRESS_BARS=1
RUN test "$(uname -m)" = x86_64 && apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates libgomp1 libsndfile1 sox && rm -rf /var/lib/apt/lists/* \
    && groupadd -g 10001 babeling-tts && useradd -m -u 10001 -g babeling-tts voice
WORKDIR /opt/babeling
COPY requirements.lock .
RUN pip install --no-cache-dir --only-binary=:all: --no-deps -r requirements.lock && pip check
COPY worker.py .
USER voice
RUN python worker.py --check
ARG PRELOAD=1.7B
RUN if [ "$PRELOAD" != none ]; then MODEL="$PRELOAD" python worker.py --prefetch; fi
CMD ["python","/opt/babeling/worker.py"]
