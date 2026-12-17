# Deluge Build Tool (DBT) Toolchain

Scripted tooling for fetching toolchain components from multiple sources to build each zip/tarball.

As of right now, Linux and Mac (darwin) are supported on either of arm64/aarch64 or x86_64 architectures. Windows is supported on x86_64 only.

These toolchains are installed and used by DBT in-place as "portable" or "standalone" style packages. The appropriate toolchain is installed based on which platform the scripts are run from so you should (once DBT is working) not have to download these independently.

The docker workflow smoke-tests the toolchain on amd64/x86_64 only.

## Rules for making version changes (new downloadables are only pushed on a version change)

The workflow is run on every push. If you don't want it run on your push, cancel it manually in Github Actions.

The workflow will *only* place/replace the Released files available for download on a new version tag creation (or deletion and recreation of the tag... see the next section if this is needed for some reason). At present, the logic is not very robust so please follow these instructions:

* Only use whole numbers as versions (eg: 9, 10, etc.). *No semantic versioning or decimals*
* Increment the version in ```./config.toml``` *before* pushing tags to Github
* Edit ```./RELEASE.md``` to describe the changes between the current and previous version
* Commit your changes and push them to remote (ensure the build workflow passes before moving on!)
* Using the same version you incremented to in ```./config.toml```, add a tag to an already-pushed commit, prefixed with 'v' (eg: v9, v10). Push tags (with the ```git push --tags``` command)

**Do not use tags for anything else in this repo!**

## Rules for replacing downloadables at the same version

This is not advisable as there's no mechanism for ensuring clients download the new version. That said, there can be good reasons for doing this (like if a newly released toolchain has a problem that's found *before* the version is incremented in the community firmware repo). Follow these steps:

* make sure the version in the ```./config.toml``` file is the same as the one you want to replace
* manually go to github and on the Release page for the version you wish to replace, delete the Release (trash icon in the upper right)
* ```git tag -d v##``` where ## is the same version number
* ```git push --delete origin v##``` where ## is the same version number
* make sure your code changes are already committed and pushed to github (and pass the build workflow!)
* ```git tag v##``` on your local using the same version number in place of ##
* ```git push --tags``` to update remote tags

## Toolchain inclusions
See config.toml for list of packages and their relevant versions

### Details:
#### Arm Toolchain for Embedded (ATfE) and libstdc++
[ATfE](https://github.com/arm/arm-toolchain) is the primary toolchain: clang, lld, the llvm binutils (objcopy, nm, readelf, size, cxxfilt) and clang-format. It ships at `<toolchain>/atfe/` without its picolibc/compiler-rt/libc++ runtimes: the Deluge links GCC's, or the runtimes built here (below).

From GCC only the target runtimes are used, taken from [Arm GNU Toolchain](https://gitlab.arm.com/tooling/gnu-toolchains-for-arm) 16.2.rel1: `<toolchain>/arm-none-eabi-gcc/` keeps newlib, libgcc and libstdc++ (headers, libraries and the `import std` modules manifest) for the `thumb/v7-a+simd/hard` multilib. They are built against each other: libstdc++ needs newlib's `__errno`, `_impure_ptr` and `_ctype_`, and its exception runtime needs libgcc's unwinder, so none of them can be swapped for ATfE's picolibc alone. clang doesn't select GCC's Arm multilibs, so a link names them with `--sysroot`, `--gcc-toolchain`, `-L` and `--rtlib=libgcc`. Target libraries don't depend on the host, so every toolpack stages the same x86_64-Linux-hosted archive. `actions-support/ci-image/smoke/` is a minimal version of the firmware's link, with exceptions on, run when the CI image is built.

macOS ATfE ships only as a `.dmg`. The builder unpacks it with 7-Zip 25.01 or newer (`7zz` or `7z` on `PATH`); `actions-support/dist-build/prepare.sh` installs a pinned copy.

#### The Deluge runtimes
`<toolchain>/llvm-runtimes/` holds the C and C++ runtimes the firmware is moving to: picolibc, compiler-rt's builtins, libunwind, libc++abi and libc++, with libc++'s `std` and `std.compat` module sources. ATfE's prebuilt runtimes are built for generic Arm targets, so these are built here from source instead, from the picolibc and arm-toolchain commits ATfE 23.1.0 names in its `VERSION.txt` (pinned with digests under `[runtimes]` in `config.toml`), with the pack's own ATfE clang and the firmware's exact target flags (Cortex-A9, NEON, hard float, Thumb). The `runtimes` build stage does it on Linux x86_64 (it needs `meson`, `ninja` and `cmake` on `PATH`) and caches the result under a digest of the pins, flags and recipe; `runtimes/README.md` describes the recipe. Every host's pack ships the same tree. `llvm-runtimes/flags.txt` lists the target flags, one per line, for the firmware to check against its own. `actions-support/ci-image/smoke/smoke-llvm.sh` links the firmware's way against them.

#### Language servers and linters
ATfE's `clangd` (in `atfe/bin/`) and [clice](https://github.com/clice-io/clice) (`clice/bin/`) are both built on clang 23, matching the compiler.

ATfE doesn't include clang-tidy, and no other build can stand in for one: a BMI records the language options of the clang that wrote it, and ATfE's clang has a downstream one, so any clang-tidy built from other sources misreads the firmware's modules. So clang-tidy is built here from ATfE's own arm-toolchain commit, on every host, by the hand-run clang-tidy workflow, and published as this repo's release `clang-tidy-<ATfE version>` (see `clang-tidy/README.md`). The package is staged into `atfe/bin/` beside clang, with `clang-apply-replacements`, `run-clang-tidy.py` and `clang-tidy-diff.py`. clang-tidy finds clang's builtin headers (`stddef.h`, `arm_neon.h`, …) relative to its own binary, so there it uses ATfE's `lib/clang/23`, the ones the compiler uses. The C and C++ library headers (newlib and libstdc++, or the Deluge runtimes) come from each file's flags in `compile_commands.json`, as for the compiler. A package with `stage-into = "<package>"` is merged into that package's directory after extraction; it must be listed after it. After an ATfE bump, run the clang-tidy workflow before the toolchain build.

#### Pinned checksums
Sources that publish no checksum files (clice, ninja) are verified against SHA-256 digests pinned in `config.toml`: a package's `checksums` table, keyed `"{platform}-{arch}"`. Update the digests together with the version.

#### Include files
`config/*.include` trim what is extracted from an archive. The builder uses the most specific of `{platform}-{arch}-{package}.include`, `{platform}-{package}.include` and `{package}.include`. One pattern per line, relative to the package directory as staged (`bin/clang`, `lib/...`); a directory keeps its whole subtree, `*` globs, a leading `!` excludes, and the last matching line wins.

#### xpack OpenOCD
OpenOCD is the only package still taken from xpack: upstream publishes no usable binaries.

In order to enable support for [DelugeProbe](https://github.com/litui/delugeprobe/) and other third-party debuggers, OpenOCD will need to be used.

#### Python
Standalone Python requires `libcrypt.so.1` to be installed in the host Linux distribution. Where it's not included by default look for a `libxcrypt-compat` package or similar in your distribution package manager and install that.

#### Rust (rustup)
The toolchain ships `rustup-init`, the official Rust toolchain bootstrapper, as a single binary at `<toolchain>/rustup-init/rustup-init[.exe]`. The actual Rust nightly toolchain is **not** bundled — it is installed on first build by rustup, driven by DelugeFirmware's `rust-toolchain.toml` (nightly + `rust-src`, `clippy`, `rustfmt`, `llvm-tools-preview`, and the `armv7a-none-eabihf` / `i686-unknown-linux-gnu` targets). This means the first Rust build requires network access.

DBT is responsible for bootstrapping rustup so it stays self-contained inside the portable toolchain tree (not the developer's `~/.rustup` / `~/.cargo`):

* Point rustup/cargo state inside the toolchain tree: `RUSTUP_HOME=<toolchain>/rust/rustup`, `CARGO_HOME=<toolchain>/rust/cargo`
* One-time bootstrap on first build: `rustup-init -y --no-modify-path --profile minimal --default-toolchain none`
* Every build: prepend `$CARGO_HOME/bin` to `PATH`

`--default-toolchain none` makes DelugeFirmware's `rust-toolchain.toml` the single source of truth; the first `cargo`/`rustc` call from the firmware tree auto-installs the pinned toolchain, components, and targets.
