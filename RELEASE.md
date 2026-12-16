# Changes from v25

- Add Arm Toolchain for Embedded 23.1.0 (`atfe/`) as the primary toolchain: clang, lld, llvm binutils and clang-format, with the compiler-rt/picolibc runtimes for the Deluge's Cortex-A9 hard-float multilibs
- `arm-none-eabi-gcc/` is now libstdc++ only (headers and libraries for `thumb/v7-a+simd/hard`), from Arm GNU Toolchain 16.2.rel1 (GCC 16.2) instead of xpack 15.2.1; the GCC compiler, binutils, newlib and libgcc are gone
- Add clice 1.2.0 (`clice/`), a clang 23-based C++ language server; `clangd` 23 ships in `atfe/bin/`
- Remove the standalone clang-format 19; use `atfe/bin/clang-format` (23.1.0), which may format some code differently
- CMake 4.3.3 → 4.5.1
- OpenOCD (xpack) 0.12.0-4 → 0.12.0-7
- ninja 1.13.1 (xpack) → 1.13.2 (upstream)
- rustup-init 1.28.2 → 1.29.3
- Python 3.12.8 → 3.12.16 (held on 3.12 for python-rtmidi); bundled setuptools 75.8.0 → 84.2.1
