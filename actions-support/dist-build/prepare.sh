#!/usr/bin/env bash

set -xeuo pipefail

if [ -n "${IN_DOCKER_EMULATION+x}" ]; then
    apt-get update
    apt-get upgrade -y
fi
# perl provides OSX compatible "shasum"
# zip is required for Windows packaging
# xz-utils for the .tar.xz toolchain archives
# meson, ninja-build and cmake build the Deluge runtimes from source
apt-get install -y \
  cmake \
  curl \
  meson \
  ninja-build \
  perl \
  zip \
  xz-utils \
  python3 \
  python3-pip \
  python3-venv

# 7-Zip extracts the macOS ATfE .dmg. Distro 7-Zip (23.01 on Ubuntu 24.04) is
# too old: it leaves clang's chained symlinks (clang++ -> clang -> clang-23)
# empty. Upstream publishes no checksum files, so the digests are pinned here.
SEVENZIP_VERSION=2606
case "$(uname -m)" in
  x86_64)  sevenzip_arch=x64;   sevenzip_sha256=2b539cf067b2ad48e1baa5093dbaa8818b73542d1222a0ffde9dc5f2922ea62e ;;
  aarch64) sevenzip_arch=arm64; sevenzip_sha256=edcc408aacce77da5223728f2eceb5e9f6dc713b8a9df934ad21e2a7f7560627 ;;
  *) echo "no pinned 7-Zip for $(uname -m)"; exit 1 ;;
esac
sevenzip_tar="7z${SEVENZIP_VERSION}-linux-${sevenzip_arch}.tar.xz"
sevenzip_tmp="$(mktemp -d)"
curl -fsSL -o "${sevenzip_tmp}/${sevenzip_tar}" \
  "https://github.com/ip7z/7zip/releases/download/${SEVENZIP_VERSION:0:2}.${SEVENZIP_VERSION:2}/${sevenzip_tar}"
echo "${sevenzip_sha256}  ${sevenzip_tmp}/${sevenzip_tar}" | sha256sum -c -
tar -xJf "${sevenzip_tmp}/${sevenzip_tar}" -C "${sevenzip_tmp}" 7zz
install -m 0755 "${sevenzip_tmp}/7zz" /usr/local/bin/7zz
rm -rf "${sevenzip_tmp}"
7zz | head -2
