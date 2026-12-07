# CPU runtime for safetensors models with PyTorch + Transformers.
# Versions pinned to what PyPI served on 2026-12-07. Re-pin deliberately.
# Works on linux/arm64 (Apple Silicon via Docker Desktop — CPU only, no Metal
# inside containers) and linux/amd64.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1

RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.15.0 \
 && pip install --no-cache-dir transformers==5.26.0 accelerate==1.16.0 safetensors==0.8.0 sentencepiece==0.2.3

RUN useradd --create-home --uid 1000 runner
USER runner
WORKDIR /work

# Models are mounted read-only at /models; HF_HUB_OFFLINE keeps it network-free.
# Example:
#   docker run --rm -v /path/AI-Archive:/models:ro archive/transformers-cpu:1.0.0 \
#     python -c "from transformers import pipeline; p=pipeline('text-generation', model='/models/<dir>'); print(p('Hello')[0])"
CMD ["python", "-c", "import torch, transformers; print('torch', torch.__version__, 'transformers', transformers.__version__)"]
