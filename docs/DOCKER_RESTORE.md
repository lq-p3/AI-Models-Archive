# Restoring and running the archived Docker images offline

## 1. Verify and load

```bash
cd AI-Archive/Docker-Images/<date>_<platform>
shasum -a 256 -c SHA256.txt          # every line must say OK
for t in *.tar; do docker load -i "$t"; done
```

Or simply: `scripts/docker_restore.sh <this folder>`.

## 2. Run without internet

| Image | Command |
|---|---|
| Dashboard | `docker run --rm -p 127.0.0.1:8501:8501 -v /path/AI-Archive:/archive ai-models-archive/dashboard:1.0.0` |
| llama.cpp (model outside image) | `docker run --rm --network none -v /path/AI-Archive:/models:ro -p 127.0.0.1:8080:8080 ai-models-archive/llamacpp-server:1.0.0 -m /models/<path>.gguf --host 0.0.0.0 --port 8080` |
| Transformers CPU | `docker run --rm --network none -v /path/AI-Archive:/models:ro ai-models-archive/transformers-cpu:1.0.0 python -c "..."` |
| Ollama | `docker run -d -v ollama:/root/.ollama -v /path/AI-Archive:/archive:ro -p 127.0.0.1:11434:11434 ollama/ollama:latest` |

> `--network none` blocks all network access. Publishing a port still needs the
> default network, so for the llama.cpp server drop `--network none` and keep
> `127.0.0.1:` in `-p` so it is reachable only from your machine.

## 3. Architecture notes

* **ARM64 (Apple Silicon M1/M2/M3)** — images built on the Mac are `linux/arm64`.
  Docker on macOS has **no Metal GPU access**: containers run on CPU. For the
  fastest local inference on the Mac, run llama.cpp / Ollama natively and keep
  Docker for reproducibility.
* **AMD64 (x86 servers, most cloud VMs)** — rebuild with
  `scripts/docker_build_and_export.sh <archive> linux/amd64`. An arm64 TAR will
  not run natively on amd64 and vice versa.
* **vLLM** — needs a CUDA GPU (or a supported accelerator). It is not compatible
  with the M2 MacBook and is therefore not included; on a GPU server use the
  official `vllm/vllm-openai` image and mount the archive read-only.
