# Changes from v29

- clang-tidy in `atfe/bin/` is now built from ATfE 23.1.0's own arm-toolchain sources, so it reads the module BMIs ATfE's clang writes. v29's clang-tidy (LLVM 23.1.7, from PyPI) misread them: ATfE's clang records a language option stock clang doesn't have. `clang-tidy --version` reports LLVM 23.1.0
- The CI image's `smoke.sh` also runs clang-tidy over a file that imports a module precompiled by ATfE's clang
