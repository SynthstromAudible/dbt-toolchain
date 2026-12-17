"""Typed, immutable domain model parsed from config.toml."""

import hashlib
import os
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    checksum_type: str
    checksum_url: str | None
    arch_map: dict[str, str] = field(default_factory=dict)
    ext_map: dict[str, str] = field(default_factory=dict)
    platform_map: dict[str, str] = field(default_factory=dict)
    # Nested subdir whose contents are promoted to the package root after
    # extraction — e.g. "CMake.app/Contents" for Kitware's macOS app bundle.
    # A template: package details fill it, as they do the URL.
    bundle_subdir: str | None = None
    # Subdir of the package dir to stage the payload into — e.g. "bin" for an
    # archive holding a bare executable that tools expect at <pkg>/bin/.
    install_subdir: str | None = None


@dataclass(frozen=True)
class Package:
    name: str
    platform: str
    details: dict[str, Any]
    source: Source


@dataclass(frozen=True)
class BuildTarget:
    package: Package
    arch: str

    @property
    def platform(self) -> str:
        return self.package.platform

    def format_url(self) -> str:
        source = self.package.source
        ext = source.ext_map.get(self.platform) or source.ext_map["default"]
        # .get(k, k), not `or`: a mapping may be "" (ninja's x86_64 Linux asset
        # has no arch suffix).
        platform = source.platform_map.get(self.platform, self.platform)
        return source.url.format(
            platform=platform,
            arch=source.arch_map.get(self.arch, self.arch),
            name=self.package.name,
            ext=ext,
            **self.package.details,
        )

    def bundle_subdir(self) -> str | None:
        template = self.package.source.bundle_subdir
        return template.format(**self.package.details) if template else None

    def cache_filename(self) -> str:
        """Cache name, keyed by URL: targets fetching the same URL share one download.

        The basename alone can collide (every rustup-init is "rustup-init"), so
        it is prefixed with a short digest of the full URL.
        """
        url = self.format_url()
        digest = hashlib.sha256(url.encode()).hexdigest()[:12]
        return f"{digest}-{os.path.basename(url)}"


@dataclass(frozen=True)
class RuntimeSource:
    """A source archive the Deluge runtimes are built from, pinned by digest."""

    url: str
    sha256: str
    # The archive's top-level directory, stripped on extraction.
    strip: str


@dataclass(frozen=True)
class Runtimes:
    """The Deluge's C and C++ runtimes, built from source with the pack's own clang."""

    sources: dict[str, RuntimeSource]
    # Target flags every runtime is compiled with: the firmware's ARCH_FLAGS plus section flags.
    flags: list[str]
    # Files, relative to the repo root, whose bytes key the build cache.
    recipe_files: list[str]


@dataclass(frozen=True)
class Config:
    version: int
    platforms: dict[str, list[str]]
    sources: dict[str, Source]
    packages: list[Package]
    runtimes: Runtimes | None = None

    def platform_arch_pairs(self) -> list[tuple[str, str]]:
        return [(p, a) for p, arches in self.platforms.items() for a in arches]

    def build_targets(self) -> list["BuildTarget"]:
        pairs = self.platform_arch_pairs()
        return [
            BuildTarget(pkg, arch)
            for pkg in self.packages
            for platform, arch in pairs
            if pkg.platform == platform
        ]
