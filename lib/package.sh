#!/bin/sh
# goruzi —— **确定性打包**与**可复现自检**。
#
# 用法：
#     . "$GORUZI/lib/package.sh"
#     goruzi_package  <dist 目录> <tree 名>       # 打 <tree>.tar.xz（确定性）
#     goruzi_hash_dir <目录> <输出文件> [排除…]   # 逐文件 sha256（可复现自检用）
#
# 为什么打包要在容器里做：macOS 的 bsdtar 没有 --sort / --mtime ⇒
# 成员顺序与时间戳不可控 ⇒ 同一个产物打出不同的 tar.xz。
# 容器里是 GNU tar，选项齐。

# goruzi_package <dist 目录> <tree 名>
#
# 成员顺序固定（--sort=name）、mtime 固定（--mtime=@epoch）、
# uid/gid 归零、格式固定（--format=gnu）、xz 单线程（多线程切块不同）。
goruzi_package() {
    _dist="$1"; _tree="$2"
    _plat="$(goruzi_docker_platform)"
    docker run --rm --platform "$_plat" -v "$(cd "$_dist" && pwd):/d" "$GORUZI_IMAGE" sh -c \
        "cd /d && tar --sort=name --mtime=@$GORUZI_EPOCH --owner=0 --group=0 \
            --numeric-owner --format=gnu -cJf $_tree.tar.xz $_tree"
}

# goruzi_hash_dir <目录> <输出文件>
#
# 逐文件的 sha256（路径相对 <目录>）⇒ 可复现自检的两遍拿来比。
# 要排除什么，调用方先把它们从目录里清掉（产物目录由构建脚本管）。
goruzi_hash_dir() {
    _dir="$1"; _out="$2"
    ( cd "$_dir" && find . -type f -print0 \
        | xargs -0 -I{} sh -c 'printf "%s  %s\n" "$(sha256sum "{}" | cut -d" " -f1)" "{}"' \
        | LC_ALL=C sort ) > "$_out"
}
