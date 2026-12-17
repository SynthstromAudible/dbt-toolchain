# syntax=docker/dockerfile:1-labs
# Download and unpack the toolchain on the build host architecture
FROM --platform=$BUILDPLATFORM ubuntu:26.04 AS toolchain-unpacker
ARG BUILDPLATFORM
ARG DBT_VERSION

# Install tools required to unpack the toolchain archive
RUN apt-get update && apt-get install -y curl parallel

# Use the local toolchain files
COPY ./dist/dbt-toolchain-$DBT_VERSION-linux-x86_64.tar.gz /dbt/toolchain/v${DBT_VERSION}/

# Unpack the toolchain in the unpack container
RUN <<LOAD_TOOLCHAIN bash
  set -ex
  mkdir -p /dbt/toolchain/v\${DBT_VERSION}
  cd /dbt/toolchain/v\${DBT_VERSION}
  targets="x86_64"
  for target_arch in \$targets; do
    DBT_TOOLCHAIN_TAR=dbt-toolchain-${DBT_VERSION}-linux-\${target_arch}.tar.gz

    # For local development (see COPY commands above) don't redownload
    # toolchains if they're already present
    if [ ! -e "\${DBT_TOOLCHAIN_TAR}" ]; then
      curl -LO ${TOOLCHAIN_URL}/v${DBT_VERSION}/\${DBT_TOOLCHAIN_TAR}
      sha256sum \${DBT_TOOLCHAIN_TAR} | grep "$DBT_TOOLCHAIN_SHA_\$target_arch"
    fi

    # Untar the toolchain and delete the tar file to reduce layer size
    tar xf \${DBT_TOOLCHAIN_TAR} 2> >(grep -v "tar: Ignoring unknown extended header keyword")
    rm \${DBT_TOOLCHAIN_TAR}
    # Make Python R+W by the build user
    find /dbt/toolchain/v\${DBT_VERSION}/linux-\$target_arch/python \
      -exec chown 1000:1000 {} \+ -exec chmod a+rw {} \+
  done
  # Smoke-check that the Rust bootstrapper shipped and is runnable
  test -x linux-x86_64/rustup-init/rustup-init
  ./linux-x86_64/rustup-init/rustup-init --version
  # kinda stupid hack: move linux-x86_64 to linux-amd64 so we can do a COPY
  # --from below using the Docker TARGETARCH. We then move it back to the right position
  mv /dbt/toolchain/v\${DBT_VERSION}/linux-x86_64/ /dbt/toolchain/v\${DBT_VERSION}/linux-amd64
  ls /dbt/toolchain/v\${DBT_VERSION}
LOAD_TOOLCHAIN

# Configure user
RUN useradd -ms /bin/bash nonroot

# The build container
FROM ubuntu:26.04 AS builder
ARG DBT_VERSION
ARG TARGETARCH

# Copy DBT from the unpack container
COPY --from=toolchain-unpacker /dbt/toolchain/v$DBT_VERSION/linux-$TARGETARCH/ /dbt/toolchain/v$DBT_VERSION/linux-$TARGETARCH/
RUN if [ "$TARGETARCH" = "amd64" ]; then mv /dbt/toolchain/v$DBT_VERSION/linux-amd64 /dbt/toolchain/v$DBT_VERSION/linux-x86_64; fi

# Smoke tests: compile and link C++ for the Deluge with exactly the toolchain we
# just built (ATfE clang/lld), once over GCC's newlib, libgcc and libstdc++ and once
# over the Deluge runtimes in llvm-runtimes/ (picolibc, compiler-rt, libc++).
COPY smoke/ /tmp/smoke/
# The libraries ATfE's clang/lld link against (usually in the base image already).
RUN apt-get update && apt-get install --yes --no-install-recommends libstdc++6 libgcc-s1 zlib1g \
    && rm -rf /var/lib/apt/lists/*
RUN <<SMOKE_TEST bash
  set -ex
  # We only run the compiler on amd64: under emulation it is extremely slow.
  case "$TARGETARCH" in
    amd64)
      /tmp/smoke/smoke.sh /dbt/toolchain/v${DBT_VERSION}/linux-x86_64
      /tmp/smoke/smoke-llvm.sh /dbt/toolchain/v${DBT_VERSION}/linux-x86_64
      ;;
    arm64) /dbt/toolchain/v${DBT_VERSION}/linux-arm64/atfe/bin/clang --version ;;
    *)
      echo "Unsupported TARGETARCH" $TARGETARCH
      exit 1
      ;;
  esac
  rm -rf /tmp/smoke
SMOKE_TEST

#
# Build the final image, based on distroless
#
FROM ubuntu:26.04 AS final
ARG TARGETARCH

# Make sure we have git, as it's needed at runtime
# doxygen required for docs
# ATfE's tools link libstdc++, libgcc_s and zlib; clangd also libedit
RUN apt-get update && apt-get install --yes --no-install-recommends git ca-certificates doxygen curl \
    libstdc++6 libgcc-s1 zlib1g libedit2 && rm -rf /var/lib/apt/lists/*

# Insert the DBT itself
COPY --from=builder /dbt /dbt
RUN useradd -ms /bin/bash nonroot
ENV DBT_TOOLCHAIN_PATH=/dbt
USER nonroot

WORKDIR /src/
ENTRYPOINT ["/src/dbt"]
