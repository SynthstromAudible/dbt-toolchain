"""Extract downloaded archives (or copy raw binaries) into staging."""

import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import zipfile
from collections.abc import Callable
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath

from tqdm.rich import tqdm

from .errors import ExtractError
from .model import BuildTarget
from .paths import BuildPaths

# 7-Zip 25.01 is the first with -snld20. Earlier builds refuse a symlink that
# points at another symlink (clang++ -> clang -> clang-23) and leave an empty
# file in its place.
_MIN_7ZIP = (25, 1)

Rules = list[tuple[bool, str]]
"""Ordered include rules: (keep, pattern). See ``_load_include_rules``."""


def extract_target(target: BuildTarget, paths: BuildPaths, force_reextract: bool = False) -> None:
    package = target.package
    platform, arch = target.platform, target.arch
    dest_path = paths.staging_dir(platform, arch) / package.name
    filepath = paths.cache / target.cache_filename()

    # Raw binary or bare file: copy it straight into staging.
    if not filepath.suffix or filepath.suffix == ".exe":
        dest_file = dest_path / (package.name + filepath.suffix)
        dest_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(filepath, dest_file)
        # copyfile drops permissions; re-apply the exec bit to the staged (packaged)
        # file when the package asks for it.
        if package.details.get("set-executable", False):
            os.chmod(dest_file, 0o755)
        return

    # Archive: extract (optionally filtered) then flatten the single top dir.
    source = package.source
    ext = source.ext_map.get(platform) or source.ext_map["default"]
    include_file = find_include_file(paths.root / "config", platform, arch, package.name)
    bundle_subdir = target.bundle_subdir()

    extractor = _EXTRACTORS.get(ext, untar_archive)

    if force_reextract and dest_path.exists():
        shutil.rmtree(dest_path)

    if force_reextract or not dest_path.exists():
        extractor(filepath, dest_path, include_file, bundle_subdir)
        if not (bundle_subdir and _bundle_at_root(dest_path, bundle_subdir)):
            shift_subdir_up(package.name, dest_path.parent)
        if bundle_subdir:
            lift_bundle_subdir(dest_path, bundle_subdir)
        if source.install_subdir:
            sink_into_subdir(dest_path, source.install_subdir)

    if stage_into := package.details.get("stage-into"):
        merge_into_package(dest_path, paths.staging_dir(platform, arch) / stage_into)


def find_include_file(config_dir: Path, platform: str, arch: str, name: str) -> Path | None:
    """The most specific include file for a package, or None.

    Looks for ``{platform}-{arch}-{name}.include``, then ``{platform}-{name}``,
    then ``{name}``, so one file can serve every host when the payload's layout
    doesn't vary (e.g. target libraries, which are the same on every host).
    """
    for stem in (f"{platform}-{arch}-{name}", f"{platform}-{name}", name):
        candidate = config_dir / f"{stem}.include"
        if candidate.is_file():
            return candidate
    return None


def _load_include_rules(include_list: Path) -> Rules:
    """Read an include file into ordered (keep, pattern) rules.

    One pattern per line, relative to the package root as it is finally staged
    (after the archive's wrapper dir is dropped and any bundle subdir lifted).
    A leading ``!`` excludes. Patterns are globs (``*`` also crosses ``/``).
    Blank lines and ``#`` comments are skipped: an empty pattern would
    otherwise match the root and keep everything, silently defeating the filter.
    """
    rules: Rules = []
    with open(include_list) as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            keep = not s.startswith("!")
            rules.append((keep, s.lstrip("!").strip("/")))
    return rules


def _matches(name: str, pattern: str) -> bool:
    """True when ``name`` or one of its parent dirs matches ``pattern``.

    Matching a parent lets a directory pattern keep its whole subtree — e.g.
    ``share`` keeps ``share/cmake-4.3/Modules/…`` — without enumerating every
    file, while ``share`` still won't match ``shareX``.
    """
    parts = name.split("/")
    return any(fnmatchcase("/".join(parts[:i]), pattern) for i in range(1, len(parts) + 1))


def _is_included(name: str, rules: Rules) -> bool:
    """Whether ``name`` (relative to the package root) survives ``rules``.

    The last matching rule decides, gitignore-style, so a narrower rule can
    re-include part of an excluded tree. Unmatched names are kept only when the
    file has no keep-rules at all (an exclude-only file trims a full tree).
    """
    keep = not any(k for k, _ in rules)
    for rule_keep, pattern in rules:
        if _matches(name, pattern):
            keep = rule_keep
    return keep


def _payload_root(names: list[str], bundle_subdir: str | None) -> str:
    """The archive path that include patterns are relative to.

    That is the single top-level dir every member shares (the wrapper that
    ``shift_subdir_up`` later drops), plus the bundle subdir when the source
    has one. Computed on whole path components: a plain string prefix breaks
    when the archive has no entry for the wrapper dir itself.
    """
    tops = {PurePosixPath(n).parts[0] for n in names if PurePosixPath(n).parts}
    root = tops.pop() if len(tops) == 1 else ""
    if bundle_subdir:
        root = f"{root}/{bundle_subdir}" if root else bundle_subdir
    return root


def _selector(
    names: list[str], include_list: Path | None, bundle_subdir: str | None
) -> Callable[[str], bool]:
    """A predicate over archive member names, applying the include file if any."""
    if include_list is None or not include_list.is_file():
        return lambda _name: True
    rules = _load_include_rules(include_list)
    root = _payload_root(names, bundle_subdir)

    def selected(name: str) -> bool:
        name = name.rstrip("/")
        if root:
            if not name.startswith(root + "/"):
                return False
            name = name[len(root) + 1 :]
        return _is_included(name, rules)

    return selected


def _bundle_at_root(dest_path: Path, subdir: str) -> bool:
    """Whether ``subdir`` sits at the extracted archive's root, with no wrapper above it.

    A wheel's ``clang_tidy/data`` does (beside its dist-info, which the include
    file drops, leaving ``clang_tidy`` looking like a wrapper). A wrapper that
    holds the subdir wins: ATfE's macOS volume and its payload dir share a name.
    """
    children = list(dest_path.iterdir())
    if len(children) == 1 and children[0].is_dir() and (children[0] / subdir).is_dir():
        return False
    return (dest_path / subdir).is_dir()


def lift_bundle_subdir(dest_path: Path, subdir: str) -> None:
    """Promote a nested subdir's contents up to the package root.

    Kitware's macOS cmake ships as an app bundle, so after the usual wrapper
    shift the payload sits under ``CMake.app/Contents`` rather than directly in
    the package dir. Moving every child of that subdir up together keeps
    siblings like ``bin`` and ``share`` adjacent, so cmake's ``../share`` module
    lookups still resolve. The now-empty wrapper is removed.
    """
    nested = dest_path / subdir
    for child in nested.iterdir():
        child.rename(dest_path / child.name)
    shutil.rmtree(dest_path / Path(subdir).parts[0])


def sink_into_subdir(dest_path: Path, subdir: str) -> None:
    """Move the package's contents down into ``subdir`` (e.g. a bare ``ninja`` to ``bin/``)."""
    children = list(dest_path.iterdir())
    target = dest_path / subdir
    target.mkdir(parents=True, exist_ok=True)
    for child in children:
        child.rename(target / child.name)


def merge_into_package(src: Path, dest: Path) -> None:
    """Move a staged package's files into another package's dir, then drop its own.

    For tools that must sit beside another package's, as clang-tidy does in
    ``atfe/bin/`` to find ATfE's builtin headers at ``../lib/clang/<major>``.
    Files already in ``dest`` are replaced. The other package must be staged
    first: config.toml lists packages in staging order.
    """
    if not dest.is_dir():
        raise ExtractError(f"cannot stage {src.name} into {dest.name}: {dest} is not staged")
    for path in sorted(p for p in src.rglob("*") if not p.is_dir()):
        target = dest / path.relative_to(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        path.replace(target)
    shutil.rmtree(src)


def shift_subdir_up(parent_dir: str, dest_path: Path) -> None:
    """Drop an archive's single wrapper dir; an archive of one bare file is left as is."""
    subdir_path = dest_path / parent_dir
    children = list(subdir_path.iterdir())

    if len(children) == 1 and children[0].is_dir() and not children[0].is_symlink():
        subdir = children[0].name
        wrong_subdir_path = subdir_path.rename(dest_path / f"{parent_dir}.wrong")
        (wrong_subdir_path / subdir).rename(subdir_path)
        wrong_subdir_path.rmdir()


def _fresh_dir(dest_dir: Path) -> None:
    if dest_dir.exists():
        shutil.rmtree(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)


def untar_archive(
    tar_file: Path, dest_dir: Path, include_list: Path | None, bundle_subdir: str | None = None
) -> None:
    _fresh_dir(dest_dir)

    try:
        with tarfile.open(tar_file, "r") as tar:
            members = tar.getmembers()
            selected = _selector([m.name for m in members], include_list, bundle_subdir)
            members = [m for m in members if selected(m.name)]

            with tqdm(total=len(members), desc=tar_file.name, unit="files") as pbar:
                for member in members:
                    tar.extract(member, path=dest_dir, filter="data")
                    pbar.update(1)
                    pbar.refresh()
                pbar.refresh()
    except (tarfile.TarError, OSError) as e:
        raise ExtractError(f"failed to extract {tar_file.name}: {e}") from e


def unzip_archive(
    zip_file: Path, dest_dir: Path, include_list: Path | None, bundle_subdir: str | None = None
) -> None:
    _fresh_dir(dest_dir)

    try:
        with zipfile.ZipFile(zip_file, "r") as zip_ref:
            infos = zip_ref.infolist()
            selected = _selector([i.filename for i in infos], include_list, bundle_subdir)
            members = [info for info in infos if selected(info.filename)]
            with tqdm(total=len(members), desc=zip_file.name, unit="files") as pbar:
                for info in members:
                    extracted = zip_ref.extract(info, dest_dir)
                    # zipfile drops permissions; restore the stored unix mode
                    # (zips built on unix record it, e.g. ninja's exec bit).
                    mode = (info.external_attr >> 16) & 0o777
                    if mode and not info.is_dir():
                        os.chmod(extracted, mode)
                    pbar.update(1)
                    pbar.refresh()
                pbar.refresh()
    except (zipfile.BadZipFile, OSError) as e:
        raise ExtractError(f"failed to extract {zip_file.name}: {e}") from e


def find_7zip() -> str:
    """Path to a 7-Zip new enough to extract a DMG's symlink chains intact."""
    for exe in ("7zz", "7z"):
        path = shutil.which(exe)
        if path is None:
            continue
        banner = subprocess.run([path], check=False, capture_output=True, text=True).stdout
        m = re.search(r"7-Zip(?: \(\w+\))? (\d+)\.(\d+)", banner)
        if m and (int(m[1]), int(m[2])) >= _MIN_7ZIP:
            return path
    major, minor = _MIN_7ZIP
    raise ExtractError(
        f"extracting a .dmg needs 7-Zip {major}.{minor:02d} or newer (7zz or 7z) on PATH"
    )


def _list_7z_files(sevenzip: str, archive: Path) -> list[str]:
    """Every non-directory entry (files and symlinks) in ``archive``."""
    out = subprocess.run(
        [sevenzip, "l", "-slt", "-ba", str(archive)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    files: list[str] = []
    for block in out.split("\n\n"):
        fields = dict(line.split(" = ", 1) for line in block.splitlines() if " = " in line)
        if "Path" in fields and fields.get("Folder") != "+":
            files.append(fields["Path"])
    return files


def _check_links_stay_inside(dest_dir: Path) -> None:
    """Refuse a symlink resolving outside ``dest_dir``.

    -snld20 switches off 7-Zip's own link checks (which also reject harmless
    link-to-link chains), so the escape check it would have done happens here.
    """
    root = dest_dir.resolve()
    for path in dest_dir.rglob("*"):
        if path.is_symlink() and not path.resolve().is_relative_to(root):
            raise ExtractError(f"symlink escapes the package: {path} -> {os.readlink(path)}")


def extract_dmg(
    dmg_file: Path, dest_dir: Path, include_list: Path | None, bundle_subdir: str | None = None
) -> None:
    """Extract a macOS disk image with 7-Zip (Python has no DMG/HFS+ reader).

    Only files are named on the 7-Zip command line: naming a directory would
    pull in its whole subtree past the include filter. Parent dirs are created
    as the files land.
    """
    _fresh_dir(dest_dir)
    sevenzip = find_7zip()
    try:
        names = _list_7z_files(sevenzip, dmg_file)
        selected = _selector(names, include_list, bundle_subdir)
        wanted = [n for n in names if selected(n)]
        with tempfile.NamedTemporaryFile("w", suffix=".lst", delete=False) as listfile:
            listfile.write("\n".join(wanted) + "\n")
        try:
            subprocess.run(
                [
                    sevenzip,
                    "x",
                    "-y",
                    "-snl",
                    "-snld20",
                    "-bso0",
                    "-bsp0",
                    f"-o{dest_dir}",
                    str(dmg_file),
                    f"@{listfile.name}",
                ],
                capture_output=True,
                text=True,
                check=True,
            )
        finally:
            os.unlink(listfile.name)
    except subprocess.CalledProcessError as e:
        raise ExtractError(f"failed to extract {dmg_file.name}: {e.stderr.strip()}") from e
    _check_links_stay_inside(dest_dir)


# A wheel is a zip.
_EXTRACTORS = {"zip": unzip_archive, "whl": unzip_archive, "dmg": extract_dmg}
