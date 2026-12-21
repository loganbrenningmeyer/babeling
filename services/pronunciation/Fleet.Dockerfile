ARG BASE=babeling-pronunciation:0.1.0
FROM ${BASE}
COPY worker.py /opt/babeling/worker.py
ENV HF_HUB_OFFLINE=1 SUITE=fleet MODEL=1.7B
