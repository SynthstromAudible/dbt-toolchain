import pytest

from dbtbuilder.config import parse_config
from dbtbuilder.errors import ConfigError

RAW = {
    "version": 25,
    "platforms": {
        "linux": {"arch": ["x86_64", "arm64"]},
        "win32": {"arch": ["x86_64"]},
    },
    "sources": {
        "xpack": {
            "url": "http://x/{name}-{version}-{platform}-{arch}.{ext}",
            "checksum_url": "{url}.sha",
            "ext": {"default": "tar.gz", "win32": "zip"},
            "arch": {"x86_64": "x64"},
        },
        "rust": {"url": "http://r/{name}{ext}", "ext": {"default": "", "win32": ".exe"}},
    },
    "packages": {
        "cmake": {"version": "1.0", "source": "xpack"},
        "special": {
            "default": {"version": "2.0", "source": "rust"},
            "win32": {"version": "2.0", "source": "rust", "set-executable": True},
        },
    },
}


def test_source_defaults_checksum_type_to_sha256():
    cfg = parse_config(RAW)
    assert cfg.sources["xpack"].checksum_type == "sha256"


def test_source_parses_bundle_subdir():
    raw = {
        **RAW,
        "sources": {
            **RAW["sources"],
            "cmake-macos": {
                "url": "http://c/cmake-{version}-macos-universal.{ext}",
                "ext": {"default": "tar.gz"},
                "bundle_subdir": "CMake.app/Contents",
            },
        },
    }
    cfg = parse_config(raw)
    assert cfg.sources["cmake-macos"].bundle_subdir == "CMake.app/Contents"
    # Sources without the key default to None.
    assert cfg.sources["xpack"].bundle_subdir is None


def test_package_with_top_level_source_expands_to_all_platforms():
    cfg = parse_config(RAW)
    cmake = [p for p in cfg.packages if p.name == "cmake"]
    assert {p.platform for p in cmake} == {"linux", "win32"}
    assert all(p.source.name == "xpack" for p in cmake)


def test_default_key_applies_only_to_non_overridden_platforms():
    cfg = parse_config(RAW)
    special = {p.platform: p for p in cfg.packages if p.name == "special"}
    assert set(special) == {"linux", "win32"}
    assert special["linux"].details.get("set-executable") is None
    assert special["win32"].details.get("set-executable") is True
    assert special["linux"].source.name == "rust"


def test_unknown_source_raises_config_error():
    bad = {
        "version": 1,
        "platforms": {"linux": {"arch": ["x86_64"]}},
        "sources": {},
        "packages": {"x": {"version": "1", "source": "nope"}},
    }
    with pytest.raises(ConfigError):
        parse_config(bad)


def test_source_parses_install_subdir():
    raw = {
        **RAW,
        "sources": {
            **RAW["sources"],
            "ninja-mac": {
                "url": "http://n/ninja-mac.zip",
                "ext": {"default": "zip"},
                "install_subdir": "bin",
            },
        },
    }
    cfg = parse_config(raw)
    assert cfg.sources["ninja-mac"].install_subdir == "bin"
    assert cfg.sources["xpack"].install_subdir is None


RUNTIMES = {
    "flags": ["--target=armv7a-none-eabihf", "-mcpu=cortex-a9"],
    "recipe": ["runtimes/builtins.cmake", "src/dbtbuilder/runtimes.py"],
    "sources": {
        "picolibc": {
            "url": "https://github.com/picolibc/picolibc/archive/abc.tar.gz",
            "sha256": "00",
            "strip": "picolibc-abc",
        },
    },
}


def test_runtimes_table_parses():
    cfg = parse_config({**RAW, "runtimes": RUNTIMES})
    r = cfg.runtimes
    assert r.flags == ["--target=armv7a-none-eabihf", "-mcpu=cortex-a9"]
    assert r.recipe_files == ["runtimes/builtins.cmake", "src/dbtbuilder/runtimes.py"]
    assert r.sources["picolibc"].strip == "picolibc-abc"
    assert r.sources["picolibc"].sha256 == "00"


def test_no_runtimes_table_is_none():
    assert parse_config(RAW).runtimes is None


def test_runtime_source_missing_key_names_it():
    bad = {**RUNTIMES, "sources": {"picolibc": {"url": "u", "sha256": "00"}}}
    with pytest.raises(ConfigError, match="picolibc.*strip"):
        parse_config({**RAW, "runtimes": bad})
