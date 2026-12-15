#!/bin/bash
set -euo pipefail

SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
cd ${SCRIPT_DIR}/../source

CUDA_ARCHS="${CUDA_ARCHS:-120}"

echo "Building ere-server-zisk with CUDA (archs: ${CUDA_ARCHS})"

docker build \
  --build-arg CUDA=1 \
  --build-arg CUDA_ARCHS="${CUDA_ARCHS}" \
  --build-arg BASE_IMAGE=nvidia/cuda:12.9.1-devel-ubuntu24.04 \
  --build-arg RUNTIME_IMAGE=nvidia/cuda:12.9.1-runtime-ubuntu24.04 \
  -f docker/zisk/Dockerfile.server \
  -t "${target_repository}:${target_tag}" \
  -t "${target_repository}:${target_tag}-${source_git_commit_hash}" \
  .

docker push "${target_repository}:${target_tag}"
docker push "${target_repository}:${target_tag}-${source_git_commit_hash}"
