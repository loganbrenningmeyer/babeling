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
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir -c requirements.lock hydra-core==1.3.2 pydub==0.25.1 vocos==0.1.0 torchdiffeq==0.2.5 x-transformers==1.44.8 matplotlib==3.10.8 && pip check
ENV HF_HUB_OFFLINE=1 SUITE=fleet MODEL=silma-v1
COPY silma_tts silma_tts
COPY silma silma
COPY vocosmodel vocosmodel
COPY worker.py arabic_policy.py silma_worker.py ./
USER voice
CMD ["python","/opt/babeling/silma_worker.py"]
