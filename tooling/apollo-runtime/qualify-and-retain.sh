#!/usr/bin/env bash
# Build and retain one software-only image. No provider calls or default push.
set -euo pipefail
umask 077
if [[ $# != 3 ]]; then
  echo "usage: $0 BUILD_CONTEXT LOCAL_IMAGE_TAG NEW_OUTPUT_DIR" >&2
  exit 64
fi
context=$1
tag=$2
out=$3
[[ -d "$context" && -f "$context/Dockerfile" ]] || exit 64
[[ "$tag" =~ ^[a-z0-9._-]+:[a-zA-Z0-9._-]+$ ]] || exit 64
[[ ! -e "$out" ]] || { echo 'Use a fresh output directory.' >&2; exit 64; }
# Keep the build context explicitly software-only. Job materials are runtime inputs.
for filed in "$context"/* "$context"/.[!.]*; do
  [[ -e "$filed" ]] || continue
  [[ ! -L "$filed" && -f "$filed" ]] || { echo 'Unexpected build context path.' >&2; exit 65; }
  case "${filed##*/}" in
    Dockerfile|launch.sh|worker.py|.dockerignore) ;;
    *) echo 'Unexpected build context filename.' >&2; exit 65 ;;
  esac
done
mkdir -m 700 "$out"
docker build --platform linux/amd64 --tag "$tag" "$context"
id=$(docker image inspect "$tag" --format '{{.Id}}')
[[ "$id" =~ ^sha256:[0-9a-f]{64}$ ]]
arch=$(docker image inspect "$id" --format '{{.Os}}/{{.Architecture}}')
[[ "$arch" == linux/amd64 ]]
# Default image entrypoint, exactly as the provider will invoke it.
# Never replace the entrypoint with Bash when qualifying.
docker run --rm --network none "$id" --preflight >"$out/preflight.log" 2>&1
grep -Fxq APOLLO_IMAGE_HEADLESS_START_PASSED "$out/preflight.log"
# Capture the exact tested artifact, not a rebuild with transient apt dependencies.
docker save "$id" | gzip -1 > "$out/qualified-image.tar.gz"
sha256sum "$out/qualified-image.tar.gz" > "$out/qualified-image.tar.gz.sha256"
printf '%s\n' "$id" > "$out/image-id"
printf '%s\n' "$arch" > "$out/platform"
printf '%s\n' 'CPU entrypoint passed; no registry publish or GPU rental attempted.'
