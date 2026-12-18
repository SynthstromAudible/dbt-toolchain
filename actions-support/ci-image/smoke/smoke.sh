#!/usr/bin/env bash
# Toolchain smoke test: compile and link a small C++ program for the Deluge
# (Cortex-A9, NEON, hard-float) the way the firmware links: the bundled ATfE
# clang/lld over GCC's newlib, libgcc and libstdc++ (named by --sysroot and
# --gcc-toolchain, as clang does not select GCC's Arm multilibs itself), with
# exceptions on so libstdc++'s exception runtime and libgcc's unwinder resolve
# too. Then check the ELF's build attributes, and that clang-tidy parses Deluge
# code with the same headers and flags and reads a module BMI ATfE's clang wrote.
#
# usage: smoke.sh <toolchain-dir for one host, e.g. /dbt/toolchain/v26/linux-x86_64>
set -euo pipefail

T=$1
HERE=$(cd "$(dirname "$0")" && pwd)
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT

A=$T/atfe/bin
GCC=$T/arm-none-eabi-gcc
G=$GCC/arm-none-eabi
CXXV=$(ls "$G/include/c++")
GCCLIB=$(ls -d "$GCC"/lib/gcc/arm-none-eabi/*)
MULTILIB="thumb/v7-a+simd/hard"
FLAGS=(
  --target=armv7a-none-eabihf -mcpu=cortex-a9 -mfpu=neon-fp16 -mfloat-abi=hard
  -mthumb -mno-unaligned-access -fno-rtti
  --sysroot="$G" --gcc-toolchain="$GCC" -stdlib=libstdc++
)

for src in smoke runtime; do
  "$A/clang++" "${FLAGS[@]}" -std=c++23 -O2 \
    -isystem "$G/include/c++/$CXXV/arm-none-eabi/$MULTILIB" \
    -c "$HERE/$src.cpp" -o "$W/$src.o"
done

# No board linker script: a flat link at an arbitrary address is enough to
# prove every newlib/libgcc/libstdc++ symbol resolves.
"$A/clang++" "${FLAGS[@]}" -nostartfiles -fuse-ld=lld \
  --rtlib=libgcc --unwindlib=none \
  -L"$G/lib/$MULTILIB" -L"$GCCLIB/$MULTILIB" \
  -Wl,--entry=main -Wl,-Ttext=0x20000000 -Wl,--defsym=end=__heap_start \
  "$W/smoke.o" "$W/runtime.o" -lnosys \
  -o "$W/smoke.elf"

# The link really took the exception runtime, the unwinder and newlib.
syms=$("$A/llvm-nm" "$W/smoke.elf")
for s in __cxa_throw __gxx_personality_v0 _Unwind_RaiseException _impure_ptr __errno _malloc_r; do
  grep -qw "$s" <<<"$syms" || { echo "missing $s"; exit 1; }
done

attrs=$("$A/llvm-readelf" -A "$W/smoke.elf")
grep -q "Value: cortex-a9" <<<"$attrs"
grep -q "Description: NEONv1" <<<"$attrs"
grep -q "Description: AAPCS VFP" <<<"$attrs"

"$A/llvm-size" "$W/smoke.elf"
"$A/clang" --version | head -1
"$A/clang-format" --version

# clang-tidy parses Deluge code with the compiler's builtin headers and the
# firmware's flags, and its checks fire. It exits non-zero on a compile error.
tidy=$("$A/clang-tidy" --checks='-*,modernize-use-nullptr' "$HERE/tidy.cpp" -- \
  "${FLAGS[@]}" -std=c++23 -isystem "$G/include/c++/$CXXV/arm-none-eabi/$MULTILIB" 2>&1) \
  || { echo "$tidy"; exit 1; }
grep -q "\[modernize-use-nullptr\]" <<<"$tidy" || { echo "$tidy"; exit 1; }

# It reads the BMIs ATfE's clang writes: only a clang-tidy from ATfE's own
# sources does (a BMI records its compiler's language options), built with
# zlib as ATfE's clang is. Embedding every file makes the BMI carry source
# buffers, which a clang with zlib compresses.
"$A/clang++" "${FLAGS[@]}" -std=c++23 -Xclang -fmodules-embed-all-files \
  --precompile "$HERE/tidy_mod.cppm" -o "$W/tidy_mod.pcm"
tidy=$("$A/clang-tidy" --checks='-*,modernize-use-nullptr' "$HERE/tidy_use.cpp" -- \
  "${FLAGS[@]}" -std=c++23 -fmodule-file=tidy_mod="$W/tidy_mod.pcm" 2>&1) \
  || { echo "$tidy"; exit 1; }
grep -q "\[modernize-use-nullptr\]" <<<"$tidy" || { echo "$tidy"; exit 1; }
"$A/clang-tidy" --version | grep -i "version"
echo "toolchain smoke test passed"
