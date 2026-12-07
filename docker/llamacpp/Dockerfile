# llama.cpp HTTP server (OpenAI-compatible API) for GGUF models.
# Official image from the llama.cpp project: https://github.com/ggml-org/llama.cpp
# Pin it: after the first pull, scripts/docker_build_and_export.sh records the
# exact digest in Docker-Images/IMAGES.md; set LLAMA_CPP_IMAGE to that digest.
#
# Model OUTSIDE the image (default, recommended):
#   docker run -v /path/AI-Archive:/models:ro -p 8080:8080 <img> -m /models/<file>.gguf
# Model INSIDE the image (fully offline, self-contained):
#   docker build --build-arg GGUF=<file relative to build context> -f Dockerfile.embedded .
ARG LLAMA_CPP_IMAGE=ghcr.io/ggml-org/llama.cpp:server
FROM ${LLAMA_CPP_IMAGE}
EXPOSE 8080
