# Changes from v27

- Add the Deluge runtimes at `llvm-runtimes/`: picolibc, compiler-rt's builtins, libunwind, libc++abi and libc++ (with the `std` and `std.compat` module sources), built from ATfE 23.1.0's own picolibc and arm-toolchain sources by the pack's ATfE clang, for the Deluge's Cortex-A9 (NEON, hard float, Thumb). Single-threaded, static, exceptions and RTTI on, libc++ hardening off; picolibc and the builtins at `-O2`, the C++ libraries at `-Os`. `llvm-runtimes/flags.txt` lists the target flags they were built with
- `arm-none-eabi-gcc/` (newlib, libgcc, libstdc++) still ships, so the firmware can build with either set while it moves over; v29 drops it
- The CI image smoke-tests both: `smoke.sh` over GCC's runtimes and `smoke-llvm.sh` over the new ones
- Building the toolchain now also needs `meson`, `ninja` and `cmake` (Linux x86_64)
