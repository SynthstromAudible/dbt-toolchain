"""Fetch a single build target into the cache, verifying its checksum."""

import os

from . import checksum, http
from .errors import ChecksumMismatch
from .model import BuildTarget
from .paths import BuildPaths


def download_target(target: BuildTarget, paths: BuildPaths) -> None:
    source = target.package.source
    url = target.format_url()

    checksum_url = None
    if source.checksum_url:
        checksum_url = source.checksum_url.format(
            url=url,
            url_no_ext=os.path.splitext(url)[0],
            **target.package.details,
        )

    filepath = paths.cache / target.cache_filename()
    pinned = _pinned_digest(target)

    def verify() -> None:
        if checksum_url:
            checksum.verify_remote(
                filepath, source.checksum_type, checksum_url, os.path.basename(url)
            )
        if pinned:
            checksum.verify_digest(filepath, source.checksum_type, pinned)

    if filepath.is_file() and (checksum_url or pinned):
        # Cached and verifiable: confirm and skip the re-download.
        verify()
        return

    http.download_file(url, filepath)
    verify()

    if target.package.details.get("set-executable", False):
        os.chmod(filepath, 0o755)


def _pinned_digest(target: BuildTarget) -> str | None:
    """The digest config.toml pins for this target, for sources that publish none.

    A package's ``checksums`` table is keyed ``"{platform}-{arch}"``; once a
    package pins any digest, every target it builds must have one.
    """
    pins = target.package.details.get("checksums")
    if not pins:
        return None
    key = f"{target.platform}-{target.arch}"
    try:
        return pins[key]
    except KeyError as e:
        raise ChecksumMismatch(f"{target.package.name}: no pinned checksum for {key}") from e
