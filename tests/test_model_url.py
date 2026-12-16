from dbtbuilder.model import BuildTarget, Config, Package, Source


def _xpack_source():
    return Source(
        name="xpack",
        url="https://h/{name}-{version}-{platform}-{arch}.{ext}",
        checksum_type="sha256",
        checksum_url="{url}.sha",
        arch_map={"x86_64": "x64"},
        ext_map={"default": "tar.gz", "win32": "zip"},
    )


def test_format_url_applies_arch_ext_and_details():
    src = _xpack_source()
    pkg = Package("cmake", "linux", {"version": "3.31.9-1", "source": "xpack"}, src)
    target = BuildTarget(pkg, "x86_64")
    assert target.format_url() == "https://h/cmake-3.31.9-1-linux-x64.tar.gz"


def test_cache_filename_is_keyed_by_url():
    src = _xpack_source()
    pkg = Package("cmake", "win32", {"version": "1", "source": "xpack"}, src)
    target = BuildTarget(pkg, "x86_64")
    # win32 -> ext 'zip', arch x86_64 -> 'x64'
    assert target.format_url().endswith("cmake-1-win32-x64.zip")
    assert target.cache_filename().endswith("-cmake-1-win32-x64.zip")


def test_cache_filename_shared_by_same_url_distinct_for_same_basename():
    # One host-independent archive serves every target: one download.
    fixed = Source(
        name="fixed",
        url="https://h/lib-{version}.tar.xz",
        checksum_type="sha256",
        checksum_url=None,
        ext_map={"default": "tar.xz"},
    )
    a = BuildTarget(Package("lib", "linux", {"version": "1"}, fixed), "x86_64")
    b = BuildTarget(Package("lib", "darwin", {"version": "1"}, fixed), "arm64")
    assert a.cache_filename() == b.cache_filename()

    # Same basename, different URLs (every rustup-init): distinct entries.
    rust = Source(
        name="rust",
        url="https://h/{arch}-{platform}/rustup-init",
        checksum_type="sha256",
        checksum_url=None,
        ext_map={"default": ""},
    )
    c = BuildTarget(Package("rustup-init", "linux", {}, rust), "x86_64")
    d = BuildTarget(Package("rustup-init", "darwin", {}, rust), "arm64")
    assert c.cache_filename() != d.cache_filename()
    assert c.cache_filename().endswith("-rustup-init")


def test_format_url_allows_empty_arch_mapping():
    src = Source(
        name="ninja-linux",
        url="https://h/ninja-linux{arch}.zip",
        checksum_type="sha256",
        checksum_url=None,
        arch_map={"arm64": "-aarch64", "x86_64": ""},
        ext_map={"default": "zip"},
    )
    pkg = Package("ninja-build", "linux", {"version": "1"}, src)
    assert BuildTarget(pkg, "x86_64").format_url() == "https://h/ninja-linux.zip"
    assert BuildTarget(pkg, "arm64").format_url() == "https://h/ninja-linux-aarch64.zip"


def test_build_targets_pairs_packages_with_matching_platform():
    src = _xpack_source()
    packages = [
        Package("a", "linux", {"source": "xpack", "version": "1"}, src),
        Package("a", "win32", {"source": "xpack", "version": "1"}, src),
    ]
    cfg = Config(
        version=25,
        platforms={"linux": ["x86_64", "arm64"], "win32": ["x86_64"]},
        sources={"xpack": src},
        packages=packages,
    )
    got = {(t.platform, t.arch) for t in cfg.build_targets()}
    assert got == {("linux", "x86_64"), ("linux", "arm64"), ("win32", "x86_64")}


def test_bundle_subdir_is_filled_from_package_details():
    src = Source(
        name="atfe-macos",
        url="https://h/ATfE-{version}-Darwin-universal.{ext}",
        checksum_type="sha256",
        checksum_url=None,
        ext_map={"default": "dmg"},
        bundle_subdir="ATfE-{version}-Darwin-universal",
    )
    pkg = Package("atfe", "darwin", {"version": "23.1.0", "source": "atfe-macos"}, src)
    assert BuildTarget(pkg, "arm64").bundle_subdir() == "ATfE-23.1.0-Darwin-universal"
    no_bundle = Package("x", "linux", {"version": "1"}, _xpack_source())
    assert BuildTarget(no_bundle, "x86_64").bundle_subdir() is None
