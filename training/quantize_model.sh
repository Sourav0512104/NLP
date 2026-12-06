#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 2 ]; then
  echo "Usage: bash training/quantize_model.sh <input_f16_gguf> <output_quantized_gguf> [quant_type] [llama_cpp_dir]"
  exit 1
fi

INPUT_GGUF="$1"
OUTPUT_GGUF="$2"
QUANT_TYPE="${3:-Q4_K_M}"
LLAMA_CPP_DIR="${4:-/content/llama.cpp}"

mkdir -p "$(dirname "$OUTPUT_GGUF")"

if [ ! -d "$LLAMA_CPP_DIR" ]; then
  git clone --depth 1 https://github.com/ggml-org/llama.cpp.git "$LLAMA_CPP_DIR"
fi

QUANTIZE_BIN="$LLAMA_CPP_DIR/build/bin/llama-quantize"
if [ ! -x "$QUANTIZE_BIN" ]; then
  cmake -S "$LLAMA_CPP_DIR" -B "$LLAMA_CPP_DIR/build" -DGGML_CUDA=OFF
  cmake --build "$LLAMA_CPP_DIR/build" --target llama-quantize -j"$(nproc)"
fi

"$QUANTIZE_BIN" "$INPUT_GGUF" "$OUTPUT_GGUF" "$QUANT_TYPE"
echo "Quantized model saved to $OUTPUT_GGUF"
