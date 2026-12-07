#!/usr/bin/env bash
# Build runtime images locally (Mac/Linux with Docker) and export them as TAR
# files into the archive, with SHA256 and the exact image digests.
#
# Google Colab cannot run a Docker daemon, so this script is meant for your Mac.
#
# Usage: scripts/docker_build_and_export.sh /path/to/AI-Archive [linux/arm64|linux/amd64]
set -euo pipefail

ARCHIVE="${1:?usage: $0 <archive_root> [platform]}"
PLATFORM="${2:-linux/$(uname -m | sed 's/x86_64/amd64/;s/aarch64/arm64/')}"
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ARCHIVE/Docker-Images/$(date +%Y-%m-%d)_${PLATFORM//\//-}"
mkdir -p "$OUT"

command -v docker >/dev/null || { echo "Docker is not installed." >&2; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker daemon is not running." >&2; exit 1; }

build() { # tag context [dockerfile]
  docker build --platform "$PLATFORM" -t "$1" -f "${3:-$2/Dockerfile}" "$2"
}

build ai-models-archive/dashboard:1.0.0 "$REPO_DIR"
build ai-models-archive/llamacpp-server:1.0.0 "$REPO_DIR/docker/llamacpp"
build ai-models-archive/transformers-cpu:1.0.0 "$REPO_DIR/docker/transformers"
docker pull --platform "$PLATFORM" ollama/ollama:latest

{
  echo "# Docker images — exported $(date -u +%FT%TZ) for $PLATFORM"
  echo
  echo "| Image | Image ID | Base digest | TAR | SHA256 |"
  echo "|---|---|---|---|---|"
} > "$OUT/IMAGES.md"

for image in ai-models-archive/dashboard:1.0.0 ai-models-archive/llamacpp-server:1.0.0 \
             ai-models-archive/transformers-cpu:1.0.0 ollama/ollama:latest; do
  tar_name="$(echo "$image" | tr '/:' '__').tar"
  echo "Exporting $image -> $tar_name"
  docker save -o "$OUT/$tar_name" "$image"
  sum="$(shasum -a 256 "$OUT/$tar_name" | cut -d' ' -f1)"
  echo "$sum  $tar_name" >> "$OUT/SHA256.txt"
  id="$(docker image inspect --format '{{.Id}}' "$image")"
  digest="$(docker image inspect --format '{{join .RepoDigests ", "}}' "$image")"
  echo "| \`$image\` | \`${id:7:12}\` | ${digest:-local build} | $tar_name | \`${sum:0:16}…\` |" >> "$OUT/IMAGES.md"
done

cp "$REPO_DIR/docs/DOCKER_RESTORE.md" "$OUT/RESTORE.md"
echo "Done. Exported to $OUT"
