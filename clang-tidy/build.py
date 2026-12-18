"""Build clang-tidy from ATfE's own arm-toolchain commit and package it for one host.

Run by .github/workflows/clang-tidy.yml on each host's runner (Linux in a manylinux
container), with only the Python standard library, cmake, ninja and a C++ compiler.
The source pin (url, sha256, wrapper dir) and the ATfE version are read from
config.toml's [runtimes.sources.arm-toolchain] and [packages] atfe: the commit the
runtimes are built from, which is the one ATfE's VERSION.txt names.

A pack is ``clang-tidy-<atfe version>-<platform>-<arch>.<tar.xz|zip>`` holding one
top-level dir with ``bin/`` (clang-tidy, clang-apply-replacements, run-clang-tidy.py,
clang-tidy-diff.py) and the LLVM licence, with a ``.sha256`` beside it. macOS is built
universal, as ATfE is, and thinned to one pack per arch.

usage: build.py --host <linux-x86_64|linux-arm64|darwin|win32-x86_64> --work DIR --out DIR
"""

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import tomllib
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

# The parts of the arm-toolchain archive the build reads.
# LLVM's configure needs libc/ for the headers it shares with llvm/.
SOURCE_DIRS = ("cmake", "llvm", "clang", "clang-tools-extra", "libc", "third-party")
# Tests hold the archive's only symlinks, and nothing here builds them.
SKIP_PARTS = {"test", "unittests"}
TARGETS = ("clang-tidy", "clang-apply-replacements")
SCRIPTS = ("run-clang-tidy.py", "clang-tidy-diff.py")
HOSTS = ("linux-x86_64", "linux-arm64", "darwin", "win32-x86_64")


def pins(config: Path) -> dict[str, str]:
    raw = tomllib.loads(config.read_text())
    src = raw["runtimes"]["sources"]["arm-toolchain"]
    return {
        "version": raw["packages"]["atfe"]["version"],
        "url": src["url"],
        "sha256": src["sha256"],
        "strip": src["strip"],
    }


def sha256(path: Path) -> str:
    with open(path, "rb", buffering=0) as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(url: str, digest: str, dest: Path) -> None:
    if not (dest.is_file() and sha256(dest) == digest):
        print(f"downloading {url}", flush=True)
        with urllib.request.urlopen(url) as r, open(dest, "wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
    actual = sha256(dest)
    if actual != digest:
        sys.exit(f"sha256 mismatch for {url}: expected {digest}, got {actual}")


def extract(archive: Path, strip: str, dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    print(f"extracting {', '.join(SOURCE_DIRS)}", flush=True)
    with tarfile.open(archive) as tar:
        for m in tar:
            parts = m.name.split("/")
            if parts[0] != strip or len(parts) < 2 or parts[1] not in SOURCE_DIRS:
                continue
            if SKIP_PARTS.intersection(parts):
                continue
            m.name = "/".join(parts[1:])
            tar.extract(m, dest, filter="data")


def run(cmd: list[str], **kwargs) -> None:
    print("+ " + " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, **kwargs)


def build(src: Path, build_dir: Path, host: str, commit: str) -> None:
    args = [
        "cmake",
        "-G",
        "Ninja",
        "-S",
        str(src / "llvm"),
        "-B",
        str(build_dir),
        "-C",
        str(HERE / "clang-tidy.cmake"),
        # Printed by --version on the line ATfE's tools print their build ID on.
        f"-DARM_TOOLCHAIN_ID=dbt-toolchain clang-tidy (arm-toolchain {commit[:8]})",
    ]
    if host == "darwin":
        args.append("-DCMAKE_OSX_ARCHITECTURES=arm64;x86_64")
    if host.startswith("win32"):
        # ATfE's Windows clang has no zlib, so its BMIs are never compressed.
        args.append("-DLLVM_ENABLE_ZLIB=OFF")
    run(args)
    run(["cmake", "--build", str(build_dir), "--target", *TARGETS])


def package(src: Path, build_dir: Path, out: Path, name: str, exe: str, thin: str | None) -> None:
    stage = out / name
    if stage.exists():
        shutil.rmtree(stage)
    (stage / "bin").mkdir(parents=True)
    for target in TARGETS:
        dest = stage / "bin" / f"{target}{exe}"
        built = build_dir / "bin" / f"{target}{exe}"
        if thin:
            run(["lipo", str(built), "-thin", thin, "-output", str(dest)])
        else:
            shutil.copy2(built, dest)
        if not exe:
            run(["strip", "-S", "-x", str(dest)] if thin else ["strip", str(dest)])
            dest.chmod(0o755)
    for script in SCRIPTS:
        dest = stage / "bin" / script
        shutil.copy2(src / "clang-tools-extra" / "clang-tidy" / "tool" / script, dest)
        dest.chmod(0o755)
    shutil.copy2(src / "llvm" / "LICENSE.TXT", stage / "LICENSE.TXT")

    if exe:
        archive = out / f"{name}.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(stage.rglob("*")):
                z.write(f, f.relative_to(out).as_posix())
    else:
        archive = out / f"{name}.tar.xz"
        with tarfile.open(archive, "w:xz") as tar:
            tar.add(stage, arcname=name)
    shutil.rmtree(stage)
    (out / f"{archive.name}.sha256").write_text(f"{sha256(archive)}  {archive.name}\n")
    print(f"packed {archive}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", required=True, choices=HOSTS)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=ROOT / "config.toml")
    parser.add_argument("--skip-build", action="store_true", help="package an existing build")
    args = parser.parse_args()

    p = pins(args.config)
    commit = p["strip"].rsplit("-", 1)[-1]
    work, out = args.work.resolve(), args.out.resolve()
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    src, build_dir = work / "src", work / "build"

    if not args.skip_build:
        archive = work / f"arm-toolchain-{commit}.tar.gz"
        fetch(p["url"], p["sha256"], archive)
        extract(archive, p["strip"], src)
        build(src, build_dir, args.host, commit)

    stem = f"clang-tidy-{p['version']}"
    if args.host == "darwin":
        for arch, lipo_arch in (("arm64", "arm64"), ("x86_64", "x86_64")):
            package(src, build_dir, out, f"{stem}-darwin-{arch}", "", lipo_arch)
    else:
        exe = ".exe" if args.host.startswith("win32") else ""
        package(src, build_dir, out, f"{stem}-{args.host}", exe, None)


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    main()
