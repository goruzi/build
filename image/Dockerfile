# goruzi —— **全局构建镜像**（ruzi 的下一站）
#
# 设计见 goruzi/mneme 的 issue #2。
#
# 原则：
# - **一个镜像，所有项目** ⇒ 升级一次，所有项目一起动（各项目按 digest 引用）
# - 镜像自带**工具链清单**（像 SBOM）⇒ /usr/local/share/goruzi-toolchain.txt
# - **Apple SDK 不进镜像**（licence）⇒ 注入（见 issue #4）
#
# 构建：
#     docker build -t ghcr.io/sumimi-dev/goruzi:v1 image/
#     docker push ghcr.io/sumimi-dev/goruzi:v1
#
# 用法（项目侧）：镜像按 **digest** 引用（tag 会变）：
#     GORUZI_IMAGE=ghcr.io/sumimi-dev/goruzi@sha256:<digest>

FROM ghcr.io/sumimi-dev/ruzi:latest

# ——— 上游的头（现在每个项目自己 vendored ⇒ 该进镜像）———
# sqlite3 的 amalgamation（只要头，源码 8 MB 不进镜像）
RUN apk add --no-cache sqlite-dev sqlite \
 && mkdir -p /usr/local/include/sqlite \
 && cp /usr/include/sqlite3.h /usr/local/include/sqlite/ 2>/dev/null || true
# duckdb 的扩展头
COPY deps/duckdb.h deps/duckdb_extension.h /usr/local/include/

# ——— **Go**（ruzi 里没有 ⇒ 全局镜像补上：rust + zig + go + c 一个镜像）———
#     镜像按 digest 钉死 ⇒ Go 的版本也就跟着钉死
RUN apk add --no-cache go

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
