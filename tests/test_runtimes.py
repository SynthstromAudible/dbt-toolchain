import pytest

from dbtbuilder import runtimes
from dbtbuilder.errors import RuntimesError
from dbtbuilder.model import Runtimes, RuntimeSource
from dbtbuilder.paths import BuildPaths

RECIPE = ["runtimes/builtins.cmake", "runtimes/picolibc-options.txt"]


def _runtimes(**overrides) -> Runtimes:
    fields = {
        "sources": {"picolibc": RuntimeSource("http://x/p.tar.gz", "aa", "picolibc-1")},
        "flags": ["--target=armv7a-none-eabihf", "-mthumb"],
        "recipe_files": RECIPE,
    }
    return Runtimes(**{**fields, **overrides})


def _write_recipe(root, text="a"):
    for name in RECIPE:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)


def test_cross_file_fills_compiler_and_flags(tmp_path):
    text = runtimes.cross_file_text(
        "c = ['@CLANG_BIN@/clang', @FLAGS@]\n", tmp_path / "bin", ["-mthumb", "-O2"]
    )
    assert text == f"c = ['{tmp_path / 'bin'}/clang', '-mthumb', '-O2']\n"


def test_meson_options_skip_comments_and_blanks():
    text = "# about\nmultilib=false\n\n  tests=false  # trailing\n"
    assert runtimes.meson_options(text) == ["-Dmultilib=false", "-Dtests=false"]


def test_target_triple_comes_from_the_flags():
    assert runtimes.target_triple(["-mthumb", "--target=armv7a-none-eabihf"]) == (
        "armv7a-none-eabihf"
    )
    with pytest.raises(RuntimesError):
        runtimes.target_triple(["-mthumb"])


def test_cache_key_follows_recipe_flags_and_sources(tmp_path):
    _write_recipe(tmp_path)
    base = runtimes.cache_key(_runtimes(), tmp_path)
    assert runtimes.cache_key(_runtimes(), tmp_path) == base
    assert runtimes.cache_key(_runtimes(flags=["-mthumb"]), tmp_path) != base
    other = {"picolibc": RuntimeSource("http://x/p.tar.gz", "bb", "picolibc-1")}
    assert runtimes.cache_key(_runtimes(sources=other), tmp_path) != base
    (tmp_path / RECIPE[0]).write_text("b")
    assert runtimes.cache_key(_runtimes(), tmp_path) != base


def test_cached_tree_is_reused_without_building(tmp_path, monkeypatch):
    paths = BuildPaths.from_root(tmp_path)
    _write_recipe(tmp_path)
    cached = paths.runtimes_cache / runtimes.cache_key(_runtimes(), tmp_path)
    (cached / "lib").mkdir(parents=True)
    (cached / "lib" / "libc.a").write_text("archive")
    monkeypatch.setattr(runtimes, "_build", lambda *a, **k: pytest.fail("rebuilt"))
    monkeypatch.setattr(runtimes, "_host_can_build", lambda: False)

    out = runtimes.build_runtimes(_runtimes(), paths)

    assert out == paths.runtimes_out
    assert (out / "lib" / "libc.a").read_text() == "archive"


def test_uncached_build_refused_off_linux_x86_64(tmp_path, monkeypatch):
    paths = BuildPaths.from_root(tmp_path)
    _write_recipe(tmp_path)
    monkeypatch.setattr(runtimes, "_host_can_build", lambda: False)
    with pytest.raises(RuntimesError, match="Linux x86_64"):
        runtimes.build_runtimes(_runtimes(), paths)


def test_build_is_cached_under_its_key(tmp_path, monkeypatch):
    paths = BuildPaths.from_root(tmp_path)
    _write_recipe(tmp_path)
    clang = paths.staging_dir("linux", "x86_64") / "atfe" / "bin" / "clang"
    clang.parent.mkdir(parents=True)
    clang.write_text("")

    def fake_build(rt, root, clang_bin, sources, work):
        assert clang_bin == clang.parent
        sysroot = work / "sysroot"
        (sysroot / "lib").mkdir(parents=True)
        (sysroot / "lib" / "libc++.a").write_text("built")
        return sysroot

    monkeypatch.setattr(runtimes, "_host_can_build", lambda: True)
    monkeypatch.setattr(runtimes, "_fetch_sources", lambda rt, p, work: {})
    monkeypatch.setattr(runtimes, "_build", fake_build)

    out = runtimes.build_runtimes(_runtimes(), paths)

    key = runtimes.cache_key(_runtimes(), tmp_path)
    assert (paths.runtimes_cache / key / "lib" / "libc++.a").read_text() == "built"
    assert (out / "lib" / "libc++.a").read_text() == "built"


def test_build_needs_the_staged_linux_clang(tmp_path, monkeypatch):
    paths = BuildPaths.from_root(tmp_path)
    _write_recipe(tmp_path)
    monkeypatch.setattr(runtimes, "_host_can_build", lambda: True)
    with pytest.raises(RuntimesError, match="atfe"):
        runtimes.build_runtimes(_runtimes(), paths)
