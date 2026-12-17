import hashlib
import tarfile
import zipfile

import pytest

from dbtbuilder import package
from dbtbuilder.paths import BuildPaths


def test_package_dist_builds_tar_with_prefixed_members_and_hashes(tmp_path):
    paths = BuildPaths.from_root(tmp_path)
    staging = paths.staging_dir("linux", "x86_64")
    (staging / "bin").mkdir(parents=True)
    (staging / "bin" / "tool").write_text("hi")
    paths.dist.mkdir(parents=True)

    package.package_dist(25, "linux", "x86_64", paths)

    archive = paths.dist / "dbt-toolchain-25-linux-x86_64.tar.gz"
    assert archive.is_file()

    md5_file = paths.dist / "dbt-toolchain-25-linux-x86_64.tar.gz.md5"
    sha_file = paths.dist / "dbt-toolchain-25-linux-x86_64.tar.gz.sha256"
    assert md5_file.read_text() == hashlib.md5(archive.read_bytes()).hexdigest()
    assert sha_file.read_text() == hashlib.sha256(archive.read_bytes()).hexdigest()

    with tarfile.open(archive) as t:
        names = set(t.getnames())
    assert "linux-x86_64/VERSION" in names
    assert "linux-x86_64/bin/tool" in names


def test_package_dist_noop_when_staging_missing(tmp_path):
    paths = BuildPaths.from_root(tmp_path)
    paths.dist.mkdir(parents=True)
    package.package_dist(25, "linux", "arm64", paths)  # no staging dir
    assert list(paths.dist.iterdir()) == []


def _stage(paths, platform, arch):
    staging = paths.staging_dir(platform, arch)
    (staging / "bin").mkdir(parents=True)
    (staging / "bin" / "tool").write_text("hi")


def _members(archive):
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as z:
            return set(z.namelist())
    with tarfile.open(archive) as t:
        return set(t.getnames())


@pytest.mark.parametrize(
    ("platform", "arch", "ext"),
    [("linux", "x86_64", "tar.gz"), ("darwin", "arm64", "tar.gz"), ("win32", "x86_64", "zip")],
)
def test_every_pack_ships_the_runtimes(tmp_path, platform, arch, ext):
    paths = BuildPaths.from_root(tmp_path)
    _stage(paths, platform, arch)
    (paths.runtimes_out / "lib").mkdir(parents=True)
    (paths.runtimes_out / "lib" / "libc.a").write_text("a")
    (paths.runtimes_out / "share" / "libc++" / "v1").mkdir(parents=True)
    (paths.runtimes_out / "share" / "libc++" / "v1" / "std.cppm").write_text("m")
    paths.dist.mkdir()

    package.package_dist(28, platform, arch, paths)

    names = _members(paths.dist / f"dbt-toolchain-28-{platform}-{arch}.{ext}")
    pair = f"{platform}-{arch}"
    assert f"{pair}/llvm-runtimes/lib/libc.a" in names
    assert f"{pair}/llvm-runtimes/share/libc++/v1/std.cppm" in names


def test_no_runtimes_means_no_runtimes_dir(tmp_path):
    paths = BuildPaths.from_root(tmp_path)
    _stage(paths, "linux", "x86_64")
    paths.dist.mkdir()

    package.package_dist(28, "linux", "x86_64", paths)

    names = _members(paths.dist / "dbt-toolchain-28-linux-x86_64.tar.gz")
    assert not any("llvm-runtimes" in n for n in names)
