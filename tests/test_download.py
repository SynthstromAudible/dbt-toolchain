import hashlib

import pytest

from dbtbuilder import download
from dbtbuilder.errors import ChecksumMismatch
from dbtbuilder.model import BuildTarget, Package, Source
from dbtbuilder.paths import BuildPaths


def test_download_target_writes_and_verifies(http_server, tmp_path):
    base, served = http_server
    payload = served / "payload.bin"
    payload.write_bytes(b"toolchain-bytes")
    digest = hashlib.sha256(payload.read_bytes()).hexdigest()
    (served / "payload.bin.sha256").write_text(f"{digest}\n")

    src = Source(
        name="t",
        url=f"{base}/payload.bin",
        checksum_type="sha256",
        checksum_url="{url}.sha256",
        ext_map={"default": ""},
    )
    pkg = Package("payload", "linux", {"source": "t"}, src)
    target = BuildTarget(pkg, "x86_64")

    paths = BuildPaths.from_root(tmp_path / "work")
    download.download_target(target, paths)

    cached = paths.cache / target.cache_filename()
    assert cached.is_file()
    assert cached.read_bytes() == b"toolchain-bytes"


def test_download_target_resolves_versioned_combined_checksum(http_server, tmp_path):
    # checksum_url references {version} and points at a combined manifest that
    # lists several assets (Kitware CMake style).
    base, served = http_server
    payload = served / "tool-9.9-linux.bin"
    payload.write_bytes(b"combined-checksum-bytes")
    digest = hashlib.sha256(payload.read_bytes()).hexdigest()
    (served / "tool-9.9-SHA.txt").write_text(
        f"deadbeef  tool-9.9-other.bin\n{digest}  tool-9.9-linux.bin\n"
    )

    src = Source(
        name="t",
        url=f"{base}/tool-{{version}}-linux.bin",
        checksum_type="sha256",
        checksum_url=f"{base}/tool-{{version}}-SHA.txt",
        ext_map={"default": ""},
    )
    pkg = Package("tool", "linux", {"version": "9.9", "source": "t"}, src)
    target = BuildTarget(pkg, "x86_64")

    paths = BuildPaths.from_root(tmp_path / "work")
    download.download_target(target, paths)

    cached = paths.cache / target.cache_filename()
    assert cached.is_file()
    assert cached.read_bytes() == b"combined-checksum-bytes"


def _pinned_target(base, pins):
    src = Source(
        name="t",
        url=f"{base}/pinned.bin",
        checksum_type="sha256",
        checksum_url=None,
        ext_map={"default": ""},
    )
    return BuildTarget(
        Package("pinned", "linux", {"source": "t", "checksums": pins}, src), "x86_64"
    )


def test_download_target_verifies_pinned_checksum(http_server, tmp_path):
    base, served = http_server
    (served / "pinned.bin").write_bytes(b"pinned-bytes")
    digest = hashlib.sha256(b"pinned-bytes").hexdigest()
    paths = BuildPaths.from_root(tmp_path / "work")

    target = _pinned_target(base, {"linux-x86_64": digest})
    download.download_target(target, paths)
    assert (paths.cache / target.cache_filename()).read_bytes() == b"pinned-bytes"


def test_download_target_rejects_pinned_checksum_mismatch(http_server, tmp_path):
    base, served = http_server
    (served / "pinned.bin").write_bytes(b"tampered")
    paths = BuildPaths.from_root(tmp_path / "work")

    with pytest.raises(ChecksumMismatch):
        download.download_target(_pinned_target(base, {"linux-x86_64": "00" * 32}), paths)


def test_download_target_requires_a_pin_for_every_target(http_server, tmp_path):
    base, _ = http_server
    paths = BuildPaths.from_root(tmp_path / "work")
    with pytest.raises(ChecksumMismatch, match="no pinned checksum for linux-x86_64"):
        download.download_target(_pinned_target(base, {"darwin-arm64": "00" * 32}), paths)
