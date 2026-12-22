# goruzi —— **全局构建镜像**（ruzi 的下一站）
#
# 设计见 goruzi/mneme 的 issue #2。
#
# 原则：
# - **一个镜像，所有项目** ⇒ 升级一次，所有项目一起动（各项目按 digest 引用）
# - 镜像自带**工具链清单**（像 SBOM）⇒ /usr/local/share/goruzi-toolchain.txt
# - **Apple SDK 不进镜像**（licence）⇒ 注入（见 issue #4）
#
# **多架构**：每个架构构建一份，同一个 tag（manifest list）⇒ 开发机拉自己架构那份
#     docker buildx build --platform linux/amd64,linux/arm64 \
#         -t ghcr.io/sumimi-dev/goruzi:v1 image/
#     docker push ghcr.io/sumimi-dev/goruzi:v1
#
# 用法（项目侧）：镜像按 **digest** 引用（tag 会变；multi-arch 的 digest 是 manifest list 的）：
#     GORUZI_IMAGE=ghcr.io/sumimi-dev/goruzi@sha256:<manifest-list digest>
#
# **别在 Apple Silicon 上拿 amd64 那份编**：qemu 模拟下 rustc 会崩/极慢（我们踩过）。
#   ⇒ Apple Silicon 用 arm64 那份（原生），Intel 用 amd64 那份。

FROM ghcr.io/sumimi-dev/ruzi@sha256:53904915feac964b59b097ebaf8636583a9d09a4c34df3f11507742fa3fabaa0

# ——— 上游的头（现在每个项目自己 vendored ⇒ 该进镜像）———
# sqlite3 的 amalgamation（只要头，源码 8 MB 不进镜像）
RUN apk add --no-cache sqlite-dev sqlite \
 && mkdir -p /usr/local/include/sqlite \
 && cp /usr/include/sqlite3.h /usr/local/include/sqlite/ 2>/dev/null || true
# duckdb 的扩展头
COPY deps/duckdb.h deps/duckdb_extension.h /usr/local/include/

# ——— 工具链：**按 URL + sha256 装**（不是 apk add —— apk 拿到的是「当时的包」）
#     版本与校验和见 checksums.txt（那份清单就是复原镜像的依据）
ARG ZIG_VERSION=0.17.1
ARG GO_VERSION=1.27.5
ARG RUST_VERSION=1.100.1
ARG TARGETARCH=amd64

RUN apk add --no-cache curl xz tar coreutils \
 && set -eux; cd /tmp \
 && case "$TARGETARCH" in \
      amd64) Z=zig-x86_64-linux-${ZIG_VERSION}.tar.xz; ZSUM=3581863e3cbcfd0fce0efc682ce7e9e93da96668a977791d356a26d2a7e9b17a \
              G=go${GO_VERSION}.linux-amd64.tar.gz;       GSUM=174b28eaedab04ef98bf14ee72d24122d14f66fcde618c76028b61d9f88fff91 ;; \
      arm64) Z=zig-aarch64-linux-${ZIG_VERSION}.tar.xz; ZSUM=a1546d5646eb184437918d6635ca6b762a0e889eac09cef720ee7a1ed3fe7795 \
              G=go${GO_VERSION}.linux-arm64.tar.gz;      GSUM=6646f0fca41f88090aef3ebbfc2b93a80b33c329f16f8a140302809eea0ebbdb ;; \
    esac \
 && curl -fsSLO "https://ziglang.org/download/${ZIG_VERSION}/$Z" \
 && curl -fsSLO "https://go.dev/dl/$G" \
 && echo "$ZSUM  $Z" | sha256sum -c - \
 && echo "$GSUM  $G" | sha256sum -c - \
 && tar xf "$Z" && mv zig-*/ /usr/local/zig && ln -sf /usr/local/zig/zig /usr/local/bin/zig \
 && rm -rf /usr/local/go && tar xf "$G" && mv go /usr/local/go \
 && ln -sf /usr/local/go/bin/go /usr/local/bin/go \
 && rm -f "$Z" "$G"

# rust：按版本装（rustup 自带 dist 的 sha256 校验）
RUN curl -fsSLo /tmp/rustup-init https://static.rust-lang.org/rustup/dist/x86_64-unknown-linux-gnu/rustup-init \
 && chmod +x /tmp/rustup-init && /tmp/rustup-init -y --no-modify-path --default-toolchain "${RUST_VERSION}" \
 && rm -f /tmp/rustup-init

# ——— 确定性打包要用的（bsdtar 不行 ⇒ GNU tar）———
RUN apk add --no-cache tar coreutils xz

# ——— musl 与 glibc 两套 toolchain ——
#     x-cmd-build 的老规矩是 musl-static；现在多是 glibc-dynamic ⇒ 两套都要有
#     （tree 的第三位 _build 写 glibc / musl）
RUN apk add --no-cache musl-dev

# ——— 工具链清单（像 SBOM）———
RUN { \
      echo "rustc=$(rustc --version)"; \
      echo "cargo=$(cargo --version)"; \
      echo "zig=$(zig version)"; \
      echo "go=$(go version 2>/dev/null | head -1)"; \
      echo "tar=$(tar --version | head -1)"; \
      echo "sqlite=$(sqlite3 --version 2>/dev/null || echo '(头)')"; \
    } > /usr/local/share/goruzi-toolchain.txt

WORKDIR /src
