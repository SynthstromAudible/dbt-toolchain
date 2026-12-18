# clang-tidy from ATfE's sources

ATfE ships no clang-tidy, and no other build can stand in for one: a BMI records the full repository
version and every language option of the clang that wrote it, and ATfE's clang has a downstream
language option (`SignReturnAddressHardening`, arm-toolchain change #977) that stock clang doesn't.
A clang-tidy built from any other sources, upstream LLVM 23.1.0 included, misreads the language
options of the BMIs ATfE's clang writes and fails or crashes on every file that imports a module.

So clang-tidy is built here from the arm-toolchain commit ATfE names in its `VERSION.txt`, the one
`config.toml` pins under `[runtimes.sources.arm-toolchain]` for the runtimes:

- `clang-tidy.cmake` configures LLVM as ATfE does where it matters to the tool (projects, targets,
  default triple, no VCS revision in the version, and zlib: ATfE's Linux and macOS clang compress the
  source buffers in their BMIs, which a reader without zlib rejects), turns everything else off and
  links the C++ runtime statically.
- `build.py` fetches and verifies the source, builds `clang-tidy` and `clang-apply-replacements`, and
  packs them with `run-clang-tidy.py`, `clang-tidy-diff.py` and the licence as
  `clang-tidy-<ATfE version>-<platform>-<arch>.tar.xz` (`.zip` on Windows), each with a `.sha256`.
  macOS is built universal, as ATfE is, and thinned to one pack per arch.
- `.github/workflows/clang-tidy.yml` runs `build.py` on each host (Linux in manylinux_2_34
  containers, ATfE's own glibc floor) and publishes the packs as the release
  `clang-tidy-<ATfE version>`.

The toolchain build downloads that release like any other source and stages it into `atfe/bin/`,
where clang-tidy uses ATfE's builtin headers. After an ATfE bump: re-pin the runtimes' sources,
run the clang-tidy workflow (Actions → clang-tidy → Run workflow; a few hours, Windows the
slowest), then bump the clang-tidy package's version in `config.toml`.
