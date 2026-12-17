"""Build the Deluge's C and C++ runtimes from source with the pack's own clang.

Three steps, as ATfE builds its own runtimes: compiler-rt's builtins, then picolibc against them, then
libunwind, libc++abi and libc++ against picolibc. The result is one install tree (``include/``, ``lib/``,
``share/libc++/v1/``, ``flags.txt``) that every host's pack ships at ``llvm-runtimes/``: target code is
the same whatever the host. Builds are cached under a key made from the pinned sources, the flags and
the bytes of the recipe files, so CI rebuilds only when one of them changes.
"""

import hashlib
import platform
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from rich import print as rich_print

from . import checksum, http
from .errors import ChecksumMismatch, RuntimesError
from .model import Runtimes
from .paths import BuildPaths

# The parts of the arm-toolchain (llvm-project) archive the runtimes build reads; the rest
# (clang, mlir, flang, …) is most of its size.
_LLVM_DIRS = (
    "cmake",
    "compiler-rt",
    "libc",
    "libcxx",
    "libcxxabi",
    "libunwind",
    "llvm",
    "runtimes",
    "third-party",
)

_RECIPE_DIR = "runtimes"


def cache_key(runtimes: Runtimes, root: Path) -> str:
    """A short digest of everything that shapes the build."""
    h = hashlib.sha256()
    for name in sorted(runtimes.sources):
        h.update(f"source {name} {runtimes.sources[name].sha256}\n".encode())
    h.update(("flags " + " ".join(runtimes.flags) + "\n").encode())
    for name in runtimes.recipe_files:
        h.update(f"file {name}\n".encode())
        h.update((root / name).read_bytes())
    return h.hexdigest()[:16]


def cross_file_text(template: str, clang_bin: Path, flags: list[str]) -> str:
    """Fill picolibc's meson cross-file template."""
    items = ", ".join(f"'{f}'" for f in flags)
    return template.replace("@CLANG_BIN@", str(clang_bin)).replace("@FLAGS@", items)


def meson_options(text: str) -> list[str]:
    """``-D`` arguments from an options file: one option per line, ``#`` starts a comment."""
    lines = (line.split("#", 1)[0].strip() for line in text.splitlines())
    return [f"-D{line}" for line in lines if line]


def target_triple(flags: list[str]) -> str:
    for flag in flags:
        if flag.startswith("--target="):
            return flag.removeprefix("--target=")
    raise RuntimesError("[runtimes] flags name no --target=")


def build_runtimes(runtimes: Runtimes, paths: BuildPaths) -> Path:
    """Build (or reuse) the runtimes and stage them at ``paths.runtimes_out``."""
    key = cache_key(runtimes, paths.root)
    cached = paths.runtimes_cache / key
    if not (cached / "lib").is_dir():
        if not _host_can_build():
            raise RuntimesError(
                "the Deluge runtimes are built on Linux x86_64 (CI builds them); "
                f"no cached build for key {key}"
            )
        clang_bin = paths.staging_dir("linux", "x86_64") / "atfe" / "bin"
        if not (clang_bin / "clang").is_file():
            raise RuntimesError(
                f"the runtimes are built with the staged ATfE clang, not found at {clang_bin}: "
                "run the extract stage for linux x86_64 first"
            )
        work = paths.cache / "runtimes-work"
        _fresh(work)
        sources = _fetch_sources(runtimes, paths, work)
        sysroot = _build(runtimes, paths.root, clang_bin, sources, work)
        staged = paths.runtimes_cache / f"{key}.partial"
        _fresh(staged)
        shutil.copytree(sysroot, staged, symlinks=True, dirs_exist_ok=True)
        staged.rename(cached)
        shutil.rmtree(work)
    rich_print(f"Deluge runtimes: {key}")
    _fresh(paths.runtimes_out)
    shutil.copytree(cached, paths.runtimes_out, symlinks=True, dirs_exist_ok=True)
    return paths.runtimes_out


def _host_can_build() -> bool:
    return sys.platform == "linux" and platform.machine() == "x86_64"


def _fresh(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)


def _fetch_sources(runtimes: Runtimes, paths: BuildPaths, work: Path) -> dict[str, Path]:
    """Download (or reuse) each source archive, verify it, and extract it under ``work/src``."""
    result: dict[str, Path] = {}
    for name, source in runtimes.sources.items():
        archive = paths.runtimes_cache / "src" / f"{name}-{source.sha256[:16]}.tar.gz"
        if archive.is_file():
            try:
                checksum.verify_digest(archive, "sha256", source.sha256)
            except ChecksumMismatch:
                archive.unlink()
        if not archive.is_file():
            http.download_file(source.url, archive)
            checksum.verify_digest(archive, "sha256", source.sha256)
        dest = work / "src" / name
        dest.mkdir(parents=True)
        members = [f"{source.strip}/{d}" for d in _LLVM_DIRS] if name == "arm-toolchain" else []
        _run(["tar", "-xzf", str(archive), "-C", str(dest), "--strip-components=1", *members])
        result[name] = dest
    return result


def _run(cmd: list[str], **kwargs) -> None:
    rich_print(f"[dim]$ {shlex.join(cmd)}[/dim]")
    try:
        subprocess.run(cmd, check=True, **kwargs)
    except (OSError, subprocess.CalledProcessError) as e:
        raise RuntimesError(f"runtimes build step failed: {shlex.join(cmd)}: {e}") from e


def _tool(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise RuntimesError(f"the runtimes build needs {name} on PATH (see dist-build/prepare.sh)")
    return found


def _build(
    runtimes: Runtimes, root: Path, clang_bin: Path, sources: dict[str, Path], work: Path
) -> Path:
    """Run the three build steps; return the install tree."""
    recipe = root / _RECIPE_DIR
    sysroot = work / "sysroot"
    (sysroot / "lib").mkdir(parents=True)
    triple = target_triple(runtimes.flags)
    # Path maps keep the build directory out of the archives (debug info, __FILE__).
    flags = [*runtimes.flags, f"-ffile-prefix-map={work}/="]
    llvm = sources["arm-toolchain"] / "runtimes"

    def cmake(name: str, cache: str, flag_text: str, prefix: Path) -> None:
        build = work / name
        _run([
            _tool("cmake"), "-G", "Ninja", "-S", str(llvm), "-B", str(build),
            "-C", str(recipe / cache),
            f"-DCMAKE_MAKE_PROGRAM={_tool('ninja')}",
            "-DCMAKE_SYSTEM_NAME=Generic",
            "-DCMAKE_SYSTEM_PROCESSOR=arm",
            "-DCMAKE_TRY_COMPILE_TARGET_TYPE=STATIC_LIBRARY",
            f"-DCMAKE_C_COMPILER={clang_bin / 'clang'}",
            f"-DCMAKE_CXX_COMPILER={clang_bin / 'clang++'}",
            f"-DCMAKE_ASM_COMPILER={clang_bin / 'clang'}",
            f"-DCMAKE_C_COMPILER_TARGET={triple}",
            f"-DCMAKE_CXX_COMPILER_TARGET={triple}",
            f"-DCMAKE_ASM_COMPILER_TARGET={triple}",
            f"-DCMAKE_AR={clang_bin / 'llvm-ar'}",
            f"-DCMAKE_RANLIB={clang_bin / 'llvm-ranlib'}",
            f"-DCMAKE_NM={clang_bin / 'llvm-nm'}",
            f"-DCMAKE_C_FLAGS={flag_text}",
            f"-DCMAKE_CXX_FLAGS={flag_text}",
            f"-DCMAKE_ASM_FLAGS={flag_text}",
            f"-DCMAKE_INSTALL_PREFIX={prefix}",
        ])  # fmt: skip
        _run([_tool("cmake"), "--build", str(build)])
        _run([_tool("cmake"), "--install", str(build)])

    # 1. compiler-rt builtins, installed per target; lifted into the flat lib/.
    builtins_prefix = work / "builtins-install"
    cmake("builtins", "builtins.cmake", " ".join(flags), builtins_prefix)
    found = sorted(builtins_prefix.glob("lib/*/libclang_rt.builtins.a"))
    if len(found) != 1:
        raise RuntimesError(f"expected one libclang_rt.builtins.a, found {found}")
    shutil.copy2(found[0], sysroot / "lib" / "libclang_rt.builtins.a")

    # 2. picolibc.
    cross = work / "picolibc-cross.txt"
    template = (recipe / "picolibc-cross.txt").read_text()
    cross.write_text(cross_file_text(template, clang_bin, flags))
    options = meson_options((recipe / "picolibc-options.txt").read_text())
    pico_build = work / "picolibc"
    meson = _tool("meson")
    _run([
        meson, "setup", str(pico_build), str(sources["picolibc"]),
        "--cross-file", str(cross), "--prefix", str(sysroot), *options,
    ])  # fmt: skip
    _run([meson, "compile", "-C", str(pico_build)])
    _run([meson, "install", "-C", str(pico_build), "--quiet"])

    # 3. libunwind, libc++abi, libc++ against picolibc.
    cmake("cxx", "cxx.cmake", " ".join([*flags, f"--sysroot={sysroot}"]), sysroot)

    (sysroot / "flags.txt").write_text("".join(f"{f}\n" for f in runtimes.flags))
    return sysroot
