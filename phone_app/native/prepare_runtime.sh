#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"
version=b12900
mkdir -p vendor
scratch="$(mktemp -d)"
trap 'rm -rf "$scratch"' EXIT

case "${1:-}" in
  android)
    if [ ! -f vendor/llama.cpp/include/llama.h ]; then
      curl -fLsS "https://codeload.github.com/ggml-org/llama.cpp/tar.gz/refs/tags/$version" -o "$scratch/source.tar.gz"
      tar -xzf "$scratch/source.tar.gz" -C "$scratch"
      mv "$scratch/llama.cpp-$version" vendor/llama.cpp
    fi
    ;;
  ios)
    if [ ! -f vendor/llama.xcframework/Info.plist ]; then
      curl -fLsS "https://github.com/ggml-org/llama.cpp/releases/download/$version/llama-$version-xcframework.zip" -o "$scratch/framework.zip"
      unzip -q "$scratch/framework.zip" -d "$scratch"
      mv "$scratch/build-apple/llama.xcframework" vendor/llama.xcframework
    fi
    python3 stage_assets.py ios/Assets
    (cd ios && xcodegen generate)
    ;;
  *)
    echo "Usage: bash prepare_runtime.sh android|ios" >&2
    exit 2
    ;;
esac
