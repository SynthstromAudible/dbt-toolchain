#!/usr/bin/env bash
# Toolchain smoke test: compile and link a small C++ program for the Deluge
# (Cortex-A9, NEON, hard-float) with the bundled ATfE clang/lld, GCC's
# libstdc++ and ATfE's picolibc/compiler-rt, then check the ELF's build
# attributes. runtime.cpp stands in for the firmware's libstdc++ shims.
#
# usage: smoke.sh <toolchain-dir for one host, e.g. /dbt/toolchain/v26/linux-x86_64>
set -euo pipefail

T=$1
HERE=$(cd "$(dirname "$0")" && pwd)
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT

A=$T/atfe/bin
G=$T/arm-none-eabi-gcc/arm-none-eabi
CXXV=$(ls "$G/include/c++")
MULTILIB="thumb/v7-a+simd/hard"
FLAGS=(
  --target=armv7a-none-eabihf -mcpu=cortex-a9 -mfpu=neon-fp16 -mfloat-abi=hard
  -mthumb -mno-unaligned-access -fno-exceptions -fno-rtti
)

for src in smoke runtime; do
  "$A/clang++" "${FLAGS[@]}" -std=c++23 -O2 -nostdinc++ \
    -isystem "$G/include/c++/$CXXV" \
    -isystem "$G/include/c++/$CXXV/arm-none-eabi/$MULTILIB" \
    -c "$HERE/$src.cpp" -o "$W/$src.o"
done

# No board linker script: a flat link at an arbitrary address is enough to
# prove every libstdc++/picolibc/compiler-rt symbol resolves.
"$A/clang++" "${FLAGS[@]}" -nostdlib++ -nostartfiles \
  -Wl,--entry=main -Wl,-Ttext=0x20000000 -Wl,--defsym=__heap_end=__heap_start+0x10000 \
  "$W/smoke.o" "$W/runtime.o" -L"$G/lib/$MULTILIB" -lstdc++ -lsupc++ -lsemihost \
  -o "$W/smoke.elf"

attrs=$("$A/llvm-readelf" -A "$W/smoke.elf")
grep -q "Value: cortex-a9" <<<"$attrs"
grep -q "Description: NEONv1" <<<"$attrs"
grep -q "Description: AAPCS VFP" <<<"$attrs"

"$A/llvm-size" "$W/smoke.elf"
"$A/clang" --version | head -1
"$A/clang-format" --version
echo "toolchain smoke test passed"
