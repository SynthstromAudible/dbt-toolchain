#!/usr/bin/env bash
# Toolchain smoke test for the Deluge runtimes: compile and link the same small C++ program as smoke.sh,
# the way the firmware links against llvm-runtimes/ (picolibc, compiler-rt's builtins, libunwind,
# libc++abi, libc++) with the bundled ATfE clang/lld and exceptions on. Then check that the exception
# runtime and unwinder resolved, that nothing needs emulated TLS (the runtimes are single-threaded), that
# the runtimes were built with these target flags, and the ELF's build attributes.
#
# usage: smoke-llvm.sh <toolchain-dir for one host, e.g. /dbt/toolchain/v28/linux-x86_64>
set -euo pipefail

T=$1
HERE=$(cd "$(dirname "$0")" && pwd)
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT

A=$T/atfe/bin
R=$T/llvm-runtimes
ARCH=(
  --target=armv7a-none-eabihf -mcpu=cortex-a9 -mfpu=neon-fp16 -mfloat-abi=hard
  -mthumb -mlittle-endian -mno-unaligned-access
)
FLAGS=("${ARCH[@]}" -fno-rtti --sysroot="$R")

# The runtimes were built for this target.
for f in "${ARCH[@]}"; do
  grep -qxF -- "$f" "$R/flags.txt" || { echo "llvm-runtimes/flags.txt lacks $f"; exit 1; }
done

for src in smoke runtime runtime-llvm; do
  "$A/clang++" "${FLAGS[@]}" -stdlib=libc++ -std=c++23 -O2 -c "$HERE/$src.cpp" -o "$W/$src.o"
done

# No board linker script: a flat link at an arbitrary address is enough to prove every symbol resolves.
"$A/clang++" "${FLAGS[@]}" -nostartfiles -nodefaultlibs -fuse-ld=lld \
  -Wl,--entry=main -Wl,-Ttext=0x20000000 -Wl,--gc-sections \
  -Wl,--defsym=__heap_end=__heap_start+0x10000 \
  "$W/smoke.o" "$W/runtime.o" "$W/runtime-llvm.o" -L"$R/lib" \
  -Wl,--start-group -lc++ -lc++abi -lunwind -lc -lm -lclang_rt.builtins -Wl,--end-group \
  -o "$W/smoke.elf"

syms=$("$A/llvm-nm" "$W/smoke.elf")
for s in __cxa_throw __gxx_personality_v0 _Unwind_RaiseException __cxa_get_globals malloc memcpy; do
  grep -qw "$s" <<<"$syms" || { echo "missing $s"; exit 1; }
done
for s in __emutls_get_address __tls_get_addr; do
  ! grep -qw "$s" <<<"$syms" || { echo "the link needs $s: the runtimes were built with threads"; exit 1; }
done

attrs=$("$A/llvm-readelf" -A "$W/smoke.elf")
grep -q "Value: cortex-a9" <<<"$attrs"
grep -q "Description: NEONv1" <<<"$attrs"
grep -q "Description: AAPCS VFP" <<<"$attrs"

"$A/llvm-size" "$W/smoke.elf"
echo "toolchain LLVM smoke test passed"
