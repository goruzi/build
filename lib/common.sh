#!/bin/sh
# goruzi —— **共享构建库**的公共部分：镜像、epoch、缓存卷、矩阵读取。
#
# 用法（项目侧）：
#     . "$GORUZI/lib/common.sh"
#     . "$GORUZI/lib/matrix.sh"
#
# 设计见 goruzi/mneme 的 issue #1（开发要求）、#2（全局镜像）、#5（共享构建库）。

# ——— 全局镜像（**digest 是唯一被引用的东西**；tag 也会变）———
#   升级镜像 ⇒ 改这一处 ⇒ 所有项目一起动。
GORUZI_IMAGE="${GORUZI_IMAGE:-ghcr.io/sumimi-dev/ruzi@sha256:53904915feac964b59b097ebaf8636583a9d09a4c34df3f11507742fa3fabaa0}"

# ——— 产物 mtime 固定（SOURCE_DATE_EPOCH 语义）———
GORUZI_EPOCH="${GORUZI_EPOCH:-1735689600}"   # 2025-01-01T00:00:00Z

# ——— 缓存卷（**跨项目共用** ⇒ 依赖与工具链的缓存只有一份）———
GORUZI_CARGO_VOLUME="${GORUZI_CARGO_VOLUME:-goruzi-cargo}"
GORUZI_ZIG_VOLUME="${GORUZI_ZIG_VOLUME:-goruzi-zig-cache}"

# ——— 宿主机架构 → docker 的 platform ————
goruzi_docker_platform() {
    case "$(uname -m)" in
        arm64|aarch64) printf 'linux/arm64\n' ;;
        *)            printf 'linux/amd64\n' ;;
    esac
}

# ——— 矩阵 ———
#
# 矩阵是**声明出来的**（不是每个项目各写一遍脚本）：
#   每行 = <rust 三元组>|<zig 目标>|<tree 名>|<os>|<arch>|<_build>
#   tree 名 = <os>.<arch>.<_build>，第三位是**构建变体**（默认 0 ⇒ 不写变体名）
#
# 默认矩阵：darwin/linux × arm64/x64 + win x64，_build = 0。
goruzi_default_matrix() {
    cat <<'EOF'
aarch64-apple-darwin|aarch64-macos|darwin.arm64.0|darwin|arm64|0
x86_64-apple-darwin|x86_64-macos|darwin.x64.0|darwin|x64|0
aarch64-unknown-linux-gnu|aarch64-linux-gnu|linux.arm64.0|linux|arm64|0
x86_64-unknown-linux-gnu|x86_64-linux-gnu|linux.x64.0|linux|x64|0
x86_64-pc-windows-gnu|x86_64-windows-gnu|win.x64.0|win|x64|0
EOF
}
