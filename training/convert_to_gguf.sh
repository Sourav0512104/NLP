#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 2 ]; then
  echo "Usage: bash training/convert_to_gguf.sh <merged_hf_dir> <output_gguf_dir> [llama_cpp_dir]"
  exit 1
fi

MERGED_DIR="$1"
OUT_DIR="$2"
LLAMA_CPP_DIR="${3:-/content/llama.cpp}"

mkdir -p "$OUT_DIR"

if [ ! -d "$LLAMA_CPP_DIR" ]; then
  git clone --depth 1 https://github.com/ggml-org/llama.cpp.git "$LLAMA_CPP_DIR"
fi

python3 "$LLAMA_CPP_DIR/convert_hf_to_gguf.py" \
  "$MERGED_DIR" \
  --outfile "$OUT_DIR/robustsql-f16.gguf" \
  --outtype f16

echo "Converted merged model to $OUT_DIR/robustsql-f16.gguf"
