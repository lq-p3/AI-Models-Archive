#!/usr/bin/env bash
# Verify and load exported image TARs (works fully offline).
# Usage: scripts/docker_restore.sh /path/to/AI-Archive/Docker-Images/<export-folder>
set -euo pipefail
DIR="${1:?usage: $0 <export-folder>}"
cd "$DIR"
echo "Verifying checksums..."
shasum -a 256 -c SHA256.txt
for tar in *.tar; do
  echo "Loading $tar"
  docker load -i "$tar"
done
docker image ls | grep -E "ai-models-archive|ollama" || true
