import os
import stat
import subprocess
import tarfile
from pathlib import Path

import pytest

from dbtbuilder import extract
from dbtbuilder.errors import ExtractError
from dbtbuilder.model import BuildTarget, Package, Source
from dbtbuilder.paths import BuildPaths


def test_shift_subdir_up_flattens_single_child(tmp_path):
    inner = tmp_path / "pkg" / "pkg-1.0" / "bin"
    inner.mkdir(parents=True)
    (inner / "tool").write_text("x")

    extract.shift_subdir_up("pkg", tmp_path)

    assert (tmp_path / "pkg" / "bin" / "tool").read_text() == "x"
    assert not (tmp_path / "pkg" / "pkg-1.0").exists()


def test_shift_subdir_up_leaves_a_single_bare_file(tmp_path):
    (tmp_path / "ninja-build").mkdir()
    (tmp_path / "ninja-build" / "ninja").write_text("bin")

    extract.shift_subdir_up("ninja-build", tmp_path)

    assert (tmp_path / "ninja-build" / "ninja").read_text() == "bin"


def test_extract_zip_of_bare_binary_into_install_subdir_keeps_exec_bit(tmp_path):
    import zipfile

    paths = BuildPaths.from_root(tmp_path / "work")
    paths.cache.mkdir(parents=True)
    src = Source(
        name="ninja-linux",
        url="http://example/ninja-linux.zip",
        checksum_type="sha256",
        checksum_url=None,
        ext_map={"default": "zip"},
        install_subdir="bin",
    )
    target = BuildTarget(Package("ninja-build", "linux", {"source": "ninja-linux"}, src), "x86_64")
    info = zipfile.ZipInfo("ninja")
    info.external_attr = (stat.S_IFREG | 0o755) << 16
    with zipfile.ZipFile(paths.cache / target.cache_filename(), "w") as z:
        z.writestr(info, "#!/bin/sh\n")

    extract.extract_target(target, paths)

    staged = paths.staging_dir("linux", "x86_64") / "ninja-build" / "bin" / "ninja"
    assert staged.read_text() == "#!/bin/sh\n"
    assert os.stat(staged).st_mode & stat.S_IXUSR


def test_lift_bundle_subdir_promotes_nested_contents(tmp_path):
    # Post-shift macOS layout: pkg/CMake.app/Contents/{bin,share}/...
    contents = tmp_path / "cmake" / "CMake.app" / "Contents"
    (contents / "bin").mkdir(parents=True)
    (contents / "bin" / "cmake").write_text("bin")
    (contents / "share" / "cmake-4.3").mkdir(parents=True)
    (contents / "share" / "cmake-4.3" / "Modules").write_text("m")

    extract.lift_bundle_subdir(tmp_path / "cmake", "CMake.app/Contents")

    assert (tmp_path / "cmake" / "bin" / "cmake").read_text() == "bin"
    assert (tmp_path / "cmake" / "share" / "cmake-4.3" / "Modules").read_text() == "m"
    assert not (tmp_path / "cmake" / "CMake.app").exists()


def test_extract_raw_binary_stages_and_sets_exec_bit(tmp_path):
    paths = BuildPaths.from_root(tmp_path / "work")
    paths.cache.mkdir(parents=True)

    src = Source(
        name="rust",
        url="http://example/rustup-init",
        checksum_type="sha256",
        checksum_url=None,
        ext_map={"default": ""},
    )
    pkg = Package("rustup-init", "linux", {"source": "rust", "set-executable": True}, src)
    target = BuildTarget(pkg, "x86_64")
    (paths.cache / target.cache_filename()).write_bytes(b"#!/bin/sh\n")
    extract.extract_target(target, paths)

    staged = paths.staging_dir("linux", "x86_64") / "rustup-init" / "rustup-init"
    assert staged.is_file()
    assert os.stat(staged).st_mode & stat.S_IXUSR


def test_untar_archive_applies_include_filter(tmp_path):
    content = tmp_path / "content" / "pkg-1.0" / "bin"
    content.mkdir(parents=True)
    (content / "keep").write_text("keep")
    (content / "drop").write_text("drop")
    tar_path = tmp_path / "archive.tar"
    with tarfile.open(tar_path, "w") as tar:
        tar.add(tmp_path / "content" / "pkg-1.0", arcname="pkg-1.0")

    include = tmp_path / "inc.txt"
    include.write_text("bin/keep\n")
    dest = tmp_path / "out"

    extract.untar_archive(tar_path, dest, include)

    files = {p.name for p in dest.rglob("*") if p.is_file()}
    assert "keep" in files
    assert "drop" not in files


def test_is_included_matches_files_and_subtrees():
    rules = [(True, "bin/cmake"), (True, "share")]
    # Exact file match.
    assert extract._is_included("bin/cmake", rules)
    # Everything under a directory pattern is kept.
    assert extract._is_included("share/cmake-4.3/Modules/Foo.cmake", rules)
    assert extract._is_included("share", rules)
    # A sibling that merely shares a name prefix is not kept (boundary-aware).
    assert not extract._is_included("bin/cmake-gui", rules)
    assert not extract._is_included("shareX/thing", rules)


def test_is_included_last_matching_rule_wins():
    rules = [
        (True, "include/c++"),
        (False, "include/c++/*/arm-none-eabi"),
        (True, "include/c++/*/arm-none-eabi/thumb/v7-a+simd/hard"),
    ]
    assert extract._is_included("include/c++/15.2.1/vector", rules)
    assert not extract._is_included("include/c++/15.2.1/arm-none-eabi/bits/c++config.h", rules)
    assert extract._is_included(
        "include/c++/15.2.1/arm-none-eabi/thumb/v7-a+simd/hard/bits/c++config.h", rules
    )
    assert not extract._is_included("lib/libc.a", rules)


def test_is_included_globs_and_exclude_only_rules():
    # Exclude-only: everything is kept except what is excluded.
    rules = [(False, "bin/clang-check*")]
    assert extract._is_included("bin/clang", rules)
    assert not extract._is_included("bin/clang-check", rules)
    assert not extract._is_included("bin/clang-check.exe", rules)
    assert extract._is_included("lib/libstdc++.a", [(True, "lib/libstdc++*.a")])


def test_load_include_rules_skips_blank_and_comment_lines(tmp_path):
    inc = tmp_path / "f.include"
    inc.write_text("# a comment\n\nbin/cmake\n   \n!share/doc/\n")
    assert extract._load_include_rules(inc) == [(True, "bin/cmake"), (False, "share/doc")]


def test_payload_root_is_path_aware_without_a_wrapper_entry():
    # ATfE's tarball has no entry for its wrapper dir; a string commonprefix
    # would end in "/" and the filter would match nothing.
    names = ["ATfE-1-Linux/bin/clang", "ATfE-1-Linux/bin/clangd", "ATfE-1-Linux/lib/x"]
    assert extract._payload_root(names, None) == "ATfE-1-Linux"
    assert extract._payload_root(names + ["other/y"], None) == ""


def test_payload_root_includes_bundle_subdir():
    names = ["cmake-4/CMake.app", "cmake-4/CMake.app/Contents/bin/cmake"]
    assert extract._payload_root(names, "CMake.app/Contents") == "cmake-4/CMake.app/Contents"


def test_find_include_file_prefers_most_specific(tmp_path):
    assert extract.find_include_file(tmp_path, "darwin", "arm64", "pkg") is None
    (tmp_path / "pkg.include").write_text("bin\n")
    assert extract.find_include_file(tmp_path, "darwin", "arm64", "pkg").name == "pkg.include"
    (tmp_path / "darwin-pkg.include").write_text("bin\n")
    assert extract.find_include_file(tmp_path, "darwin", "arm64", "pkg").name == (
        "darwin-pkg.include"
    )
    (tmp_path / "darwin-arm64-pkg.include").write_text("bin\n")
    assert extract.find_include_file(tmp_path, "darwin", "arm64", "pkg").name == (
        "darwin-arm64-pkg.include"
    )
    assert extract.find_include_file(tmp_path, "linux", "arm64", "pkg").name == "pkg.include"


def test_untar_archive_filters_relative_to_bundle_subdir(tmp_path):
    # Like Kitware's macOS tarball: no entry for the wrapper dir itself.
    tar_path = tmp_path / "archive.tar"
    with tarfile.open(tar_path, "w") as tar:
        for rel in ("App/Contents/bin/tool", "App/Contents/bin/gui", "App/Contents/share/x"):
            f = tmp_path / "src" / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(rel)
            tar.add(f, arcname=f"wrap-1.0/{rel}")

    include = tmp_path / "inc.txt"
    include.write_text("bin/tool\nshare\n")
    dest = tmp_path / "out"

    extract.untar_archive(tar_path, dest, include, "App/Contents")

    files = sorted(str(p.relative_to(dest)) for p in dest.rglob("*") if p.is_file())
    assert files == ["wrap-1.0/App/Contents/bin/tool", "wrap-1.0/App/Contents/share/x"]


def test_list_7z_files_skips_folders(monkeypatch):
    listing = (
        "Path = vol/pkg\nFolder = +\n\n"
        "Path = vol/pkg/bin/clang\nFolder = -\nMode = lrwxr-xr-x\n\n"
        "Path = vol/pkg/bin/clang-23\nFolder = -\nSize = 9\n"
    )

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout=listing)

    monkeypatch.setattr(extract.subprocess, "run", fake_run)
    assert extract._list_7z_files("7zz", Path("x.dmg")) == [
        "vol/pkg/bin/clang",
        "vol/pkg/bin/clang-23",
    ]


def test_find_7zip_rejects_old_versions(monkeypatch):
    monkeypatch.setattr(extract.shutil, "which", lambda exe: f"/usr/bin/{exe}")

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout="\n7-Zip 23.01 (x64) : Copyright\n")

    monkeypatch.setattr(extract.subprocess, "run", fake_run)
    with pytest.raises(ExtractError, match="7-Zip 25.01"):
        extract.find_7zip()


def test_check_links_stay_inside(tmp_path):
    pkg = tmp_path / "pkg"
    (pkg / "bin").mkdir(parents=True)
    (pkg / "bin" / "clang-23").write_text("x")
    (pkg / "bin" / "clang").symlink_to("clang-23")
    (pkg / "bin" / "clang++").symlink_to("clang")
    extract._check_links_stay_inside(pkg)

    (pkg / "bin" / "evil").symlink_to("../../outside")
    with pytest.raises(ExtractError, match="escapes"):
        extract._check_links_stay_inside(pkg)


def test_untar_archive_include_keeps_whole_subtree(tmp_path):
    base = tmp_path / "content" / "pkg-1.0" / "share" / "data"
    base.mkdir(parents=True)
    (base / "a").write_text("a")
    (base / "b").write_text("b")
    (tmp_path / "content" / "pkg-1.0" / "drop.txt").write_text("x")
    tar_path = tmp_path / "archive.tar"
    with tarfile.open(tar_path, "w") as tar:
        tar.add(tmp_path / "content" / "pkg-1.0", arcname="pkg-1.0")

    include = tmp_path / "inc.txt"
    include.write_text("share\n")  # a directory: keep the whole subtree
    dest = tmp_path / "out"

    extract.untar_archive(tar_path, dest, include)

    files = {p.name for p in dest.rglob("*") if p.is_file()}
    assert files == {"a", "b"}


def test_untar_archive_raises_on_corrupt_file(tmp_path):
    bad = tmp_path / "bad.tar"
    bad.write_text("not a tar at all")
    with pytest.raises(ExtractError):
        extract.untar_archive(bad, tmp_path / "out", tmp_path / "missing.include")


def _wheel_target(tmp_path, details):
    """A clang-tidy-like wheel target: payload under tidy/data/, beside its dist-info."""
    import zipfile

    paths = BuildPaths.from_root(tmp_path / "work")
    paths.cache.mkdir(parents=True)
    (paths.root / "config").mkdir()
    (paths.root / "config" / "tidy.include").write_text("bin\n")
    src = Source(
        name="tidy-linux",
        url="http://example/tidy-1.0-none-x86_64.whl",
        checksum_type="sha256",
        checksum_url=None,
        ext_map={"default": "whl"},
        bundle_subdir="tidy/data",
    )
    target = BuildTarget(
        Package("tidy", "linux", {"source": "tidy-linux", **details}, src), "x86_64"
    )
    with zipfile.ZipFile(paths.cache / target.cache_filename(), "w") as z:
        tool = zipfile.ZipInfo("tidy/data/bin/clang-tidy")
        tool.external_attr = (stat.S_IFREG | 0o755) << 16
        z.writestr(tool, "elf")
        z.writestr("tidy/__init__.py", "")
        z.writestr("tidy/data/lib/clang/23/include/stddef.h", "")
        z.writestr("tidy-1.0.dist-info/RECORD", "")
    return target, paths


def test_extract_wheel_lifts_its_root_level_bundle_subdir(tmp_path):
    target, paths = _wheel_target(tmp_path, {})

    extract.extract_target(target, paths)

    staged = paths.staging_dir("linux", "x86_64") / "tidy"
    files = sorted(str(p.relative_to(staged)) for p in staged.rglob("*") if p.is_file())
    assert files == ["bin/clang-tidy"]
    assert os.stat(staged / "bin" / "clang-tidy").st_mode & stat.S_IXUSR


def test_extract_stage_into_merges_into_the_other_package(tmp_path):
    target, paths = _wheel_target(tmp_path, {"stage-into": "atfe"})
    atfe_bin = paths.staging_dir("linux", "x86_64") / "atfe" / "bin"
    atfe_bin.mkdir(parents=True)
    (atfe_bin / "clang").write_text("clang")
    (atfe_bin / "clang-tidy").write_text("stale")

    extract.extract_target(target, paths)

    assert (atfe_bin / "clang").read_text() == "clang"
    assert (atfe_bin / "clang-tidy").read_text() == "elf"
    assert os.stat(atfe_bin / "clang-tidy").st_mode & stat.S_IXUSR
    assert not (paths.staging_dir("linux", "x86_64") / "tidy").exists()


def test_extract_stage_into_needs_the_other_package_staged(tmp_path):
    target, paths = _wheel_target(tmp_path, {"stage-into": "atfe"})

    with pytest.raises(ExtractError, match="atfe"):
        extract.extract_target(target, paths)


def test_extract_bundle_subdir_named_like_its_wrapper(tmp_path):
    # Like ATfE's macOS .dmg: the volume and the payload dir inside it share a name.
    import zipfile

    paths = BuildPaths.from_root(tmp_path / "work")
    paths.cache.mkdir(parents=True)
    src = Source(
        name="vol",
        url="http://example/Vol-1.zip",
        checksum_type="sha256",
        checksum_url=None,
        ext_map={"default": "zip"},
        bundle_subdir="Vol-1",
    )
    target = BuildTarget(Package("pkg", "darwin", {"source": "vol"}, src), "arm64")
    with zipfile.ZipFile(paths.cache / target.cache_filename(), "w") as z:
        z.writestr("Vol-1/Vol-1/bin/tool", "x")

    extract.extract_target(target, paths)

    staged = paths.staging_dir("darwin", "arm64") / "pkg"
    files = sorted(str(p.relative_to(staged)) for p in staged.rglob("*") if p.is_file())
    assert files == ["bin/tool"]
