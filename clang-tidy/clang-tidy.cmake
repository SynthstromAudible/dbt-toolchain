# clang-tidy built from ATfE's own arm-toolchain commit, configured as ATfE
# configures its LLVM (arm-software/embedded/CMakeLists.txt) where that shapes
# what the tool reads: the same projects, targets, default triple and no VCS
# revision in the version, so the BMIs ATfE's clang writes (whose metadata
# carries the full repository version and every language option) read back.
# Only the tools are built; everything else is switched off.

set(CMAKE_BUILD_TYPE Release CACHE STRING "")

set(LLVM_ENABLE_PROJECTS clang;clang-tools-extra CACHE STRING "")
set(LLVM_TARGETS_TO_BUILD AArch64;ARM CACHE STRING "")
set(LLVM_DEFAULT_TARGET_TRIPLE aarch64-unknown-linux-gnu CACHE STRING "")
set(LLVM_APPEND_VC_REV OFF CACHE BOOL "")

# zlib as ATfE's clang has it: a clang with zlib (and no zstd) compresses the
# source buffers it embeds in a BMI, and a reader without zlib rejects them as
# malformed. ATfE's Linux and macOS clang link zlib; its Windows clang doesn't,
# so build.py turns it off there. FORCE_ON fails the configure without zlib.
set(LLVM_ENABLE_ZLIB FORCE_ON CACHE STRING "")
set(LLVM_ENABLE_ZSTD OFF CACHE BOOL "")

# Host dependencies ATfE turns off, and the ones a lint tool doesn't need.
set(LLVM_ENABLE_TERMINFO OFF CACHE BOOL "")
set(LLVM_ENABLE_LIBXML2 OFF CACHE BOOL "")
set(LLVM_ENABLE_LIBEDIT OFF CACHE BOOL "")
set(LLVM_ENABLE_LIBPFM OFF CACHE BOOL "")
set(LLVM_ENABLE_BINDINGS OFF CACHE BOOL "")

set(LLVM_INCLUDE_TESTS OFF CACHE BOOL "")
set(LLVM_INCLUDE_BENCHMARKS OFF CACHE BOOL "")
set(LLVM_INCLUDE_EXAMPLES OFF CACHE BOOL "")
set(LLVM_INCLUDE_DOCS OFF CACHE BOOL "")
set(CLANG_INCLUDE_TESTS OFF CACHE BOOL "")
set(CLANG_INCLUDE_DOCS OFF CACHE BOOL "")
set(CLANG_TOOLS_EXTRA_INCLUDE_DOCS OFF CACHE BOOL "")

# Self-contained binaries: libstdc++ linked in on Linux, the static C runtime on
# Windows. zlib stays the system's libz, as ATfE's is.
set(LLVM_STATIC_LINK_CXX_STDLIB ON CACHE BOOL "")
set(CMAKE_MSVC_RUNTIME_LIBRARY MultiThreaded CACHE STRING "")

# ATfE's own clang needs macOS 15 (its LC_BUILD_VERSION minos); match it.
# Built universal, as ATfE is; the workflow thins it per arch.
set(CMAKE_OSX_DEPLOYMENT_TARGET 15.0 CACHE STRING "")
