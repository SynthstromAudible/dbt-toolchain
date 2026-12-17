# compiler-rt builtins for the Deluge: an initial cache for `cmake -C`. dbtbuilder.runtimes passes the
# compilers, target and flags; this file holds only what is built.
# -O2: the integer-division and soft-float helpers here sit on hot paths (the Cortex-A9 has no divide
# instruction).
set(LLVM_ENABLE_RUNTIMES "compiler-rt" CACHE STRING "")
set(CMAKE_BUILD_TYPE Release CACHE STRING "")
set(CMAKE_C_FLAGS_RELEASE "-O2 -DNDEBUG" CACHE STRING "")
set(CMAKE_ASM_FLAGS_RELEASE "-O2 -DNDEBUG" CACHE STRING "")
set(LLVM_ENABLE_PER_TARGET_RUNTIME_DIR ON CACHE BOOL "")

set(COMPILER_RT_BAREMETAL_BUILD ON CACHE BOOL "")
set(COMPILER_RT_DEFAULT_TARGET_ONLY ON CACHE BOOL "")
set(COMPILER_RT_BUILD_BUILTINS ON CACHE BOOL "")
foreach(part CRT CTX_PROFILE LIBFUZZER MEMPROF ORC PROFILE SANITIZERS XRAY)
  set(COMPILER_RT_BUILD_${part} OFF CACHE BOOL "")
endforeach()
# picolibc provides __aeabi_memcpy and friends.
set(COMPILER_RT_EXCLUDE_LIBC_PROVIDED_ARM_AEABI_BUILTINS ON CACHE BOOL "")
# The Cortex-A9 has lock-free atomics (ldrex/strex), so the __atomic_* helpers are built.
set(COMPILER_RT_EXCLUDE_ATOMIC_BUILTIN OFF CACHE BOOL "")
