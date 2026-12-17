"""Drive the download -> extract -> runtimes -> wheels -> package pipeline."""

import shutil

from rich import print as rich_print

from . import download, extract, package, runtimes, wheels
from .model import Config
from .paths import BuildPaths

_WHEEL_LIBS = ("certifi", "ansi", "setuptools==84.2.1")


def run_build(
    config: Config,
    paths: BuildPaths,
    *,
    platforms: list[str] | None = None,
    arches: list[str] | None = None,
    force: bool = False,
    only: str | None = None,
) -> None:
    targets = config.build_targets()
    pairs = config.platform_arch_pairs()
    if platforms:
        targets = [t for t in targets if t.platform in platforms]
        pairs = [(p, a) for p, a in pairs if p in platforms]
    if arches:
        targets = [t for t in targets if t.arch in arches]
        pairs = [(p, a) for p, a in pairs if a in arches]

    paths.staging.mkdir(exist_ok=True)

    if only in (None, "download"):
        rich_print(r"[bold dim]\[1/4][/bold dim] Downloading...")
        for target in targets:
            download.download_target(target, paths)

    if only in (None, "extract"):
        rich_print(r"[bold dim]\[2/4][/bold dim] Extracting...")
        for target in targets:
            extract.extract_target(target, paths, force_reextract=force)

    if only in (None, "runtimes") and config.runtimes is not None:
        rich_print(r"[bold dim]\[3/4][/bold dim] Building the Deluge runtimes...")
        runtimes.build_runtimes(config.runtimes, paths)

    if only in (None, "wheels"):
        for lib in _WHEEL_LIBS:
            wheels.add_python_lib(lib, pairs, paths)

    if only in (None, "package"):
        if paths.dist.exists():
            shutil.rmtree(paths.dist)
        paths.dist.mkdir()
        rich_print(r"[bold dim]\[4/4][/bold dim] Compressing toolpacks...")
        for platform, arch in pairs:
            package.package_dist(config.version, platform, arch, paths)
