# The Deluge runtimes

The C and C++ runtimes the Deluge firmware links: picolibc, compiler-rt's builtins, libunwind, libc++abi
and libc++. `dbtbuilder`'s runtimes stage builds them from the source archives `config.toml` pins under
`[runtimes]`: ATfE 23.1.0's own picolibc and arm-toolchain commits, so they match the compiler that builds
against them. The pack's ATfE clang builds them on Linux x86_64. Target code is the same whatever the host,
so every host's pack gets the one result at `llvm-runtimes/`: `include/` (picolibc and libc++ headers),
`lib/` (the archives), `share/libc++/v1/` (the `std` and `std.compat` module sources) and `flags.txt`
(the target flags, one per line, which the firmware checks against its own).

The build runs in three steps: the builtins (`builtins.cmake`), then picolibc (`picolibc-cross.txt`,
`picolibc-options.txt`), then libunwind, libc++abi and libc++ against it (`cxx.cmake`). Each library is
built with the `[runtimes]` flags (the firmware's Cortex-A9, NEON, hard-float Thumb flags). picolibc and
the builtins are built at `-O2` because their string, memory and arithmetic routines sit on hot paths; at
`-Os` picolibc would swap its NEON `memcpy` for a byte loop. libunwind, libc++abi and libc++ run on cold
paths (throwing, unwinding, formatting), so they are built at `-Os`. They are single-threaded, static
only, with exceptions and RTTI on and libc++ hardening off.
