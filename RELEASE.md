# Changes from v26

- Ship newlib and libgcc again: `arm-none-eabi-gcc/` keeps newlib's headers, `libc`, `libc_nano`, `libg`, `libg_nano`, `libm` and `libnosys`, and libgcc for `thumb/v7-a+simd/hard`, beside libstdc++. v26 shipped libstdc++ without them, so C++ that uses exceptions or the C library would not link against it (libstdc++ needs newlib's `__errno`, `_impure_ptr` and `_ctype_`, and libgcc's unwinder)
- Stop shipping ATfE's `lib/clang-runtimes` (picolibc, compiler-rt, libc++); nothing links them
- The CI image's smoke test links the way the firmware does (`--sysroot`, `--gcc-toolchain`, `--rtlib=libgcc`, `-lnosys`), throws and catches an exception, and checks the runtime symbols are present

v26 is not usable for C++ with exceptions; coming from v25, read v26's changes too:

## v26: changes from v25

- Add Arm Toolchain for Embedded 23.1.0 (`atfe/`) as the primary toolchain: clang, lld, llvm binutils and clang-format. Its picolibc/compiler-rt/libc++ runtimes are not shipped
- `arm-none-eabi-gcc/` is now the target runtimes only (newlib, libgcc and libstdc++, headers and libraries for `thumb/v7-a+simd/hard`), from Arm GNU Toolchain 16.2.rel1 (GCC 16.2) instead of xpack 15.2.1; the GCC compiler and binutils are gone
- Add clice 1.2.0 (`clice/`), a clang 23-based C++ language server; `clangd` 23 ships in `atfe/bin/`
- Remove the standalone clang-format 19; use `atfe/bin/clang-format` (23.1.0), which may format some code differently
- CMake 4.3.3 → 4.5.1
- OpenOCD (xpack) 0.12.0-4 → 0.12.0-7
- ninja 1.13.1 (xpack) → 1.13.2 (upstream)
- rustup-init 1.28.2 → 1.29.3
- Python 3.12.8 → 3.12.16 (held on 3.12 for python-rtmidi); bundled setuptools 75.8.0 → 84.2.1
