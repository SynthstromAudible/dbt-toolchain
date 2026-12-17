# Changes from v28

- Add clang-tidy 23 (LLVM 23.1.7, from PyPI's clang-tidy wheels) in `atfe/bin/`, with `clang-apply-replacements`, `run-clang-tidy.py` and `clang-tidy-diff.py`. It uses ATfE's builtin headers (`atfe/lib/clang/23`), the same ones the compiler uses; the C and C++ library headers come from the compile flags in `compile_commands.json`
- The CI image's `smoke.sh` runs clang-tidy over a file that uses `<arm_neon.h>` and libstdc++ with the firmware's flags
