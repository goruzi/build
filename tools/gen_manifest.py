#!/usr/bin/env python3
"""生成**清单** —— 两份（**共享的**：每个项目都用这一份，别各写一遍）：

- `meta.tt.json`：**包级**（x-cmd pkg 那套格式 + xpkg 的字段）
- `version.tt.json`：**版本级**（每个 tree 的 tar.xz 校验和）

**清单说的是「有哪些文件、给谁用、什么校验和」**；它不管「怎么加载」
（加载是宿主自己的事）。

格式：`zilu-sh/mneme` `wiki/02-架构设计/xpkg-manifest.md`（第一版，允许后面大改）。
x-cmd pkg 那部分沿用它自己的字段名（`path` / `tree` / `rule` / `url` …）。

用法：
    tools/gen_manifest.py --spec capability.json --dist-root dist \
        --platform darwin.arm64.0:darwin:arm64:0 \
        --out-meta meta.tt.json --out-version version.tt.json

设计见 goruzi/mneme 的 issue #5（共享构建库）。
"""

import argparse
import hashlib
import json
import pathlib
import struct
import sys

# 宿主 → (ABI 档, 入口符号, 可选的第二个符号)
#   **入口规则是「宿主规则」，不是「能力事实」** —— 各宿主不各写一份
HOST_ENTRY = {
    "shell": ("bash+zsh", "%{name}_struct + setup_/features_/enables_/boot_/cleanup_/finish_", None),
    "sqlite": ("sqlite", "sqlite3_extension_init", None),
    "duckdb": ("capi", "%{filebase}_init_c_api", None),
    "python": ("abi3", "PyInit_%{name}", None),
    "node": ("napi", "napi_register_module_v1", None),
    "lua": ("lua", "luaopen_%{name}", None),
}

# 包里的目录 → 挂到哪个 path key（= 消费者的哪个目录）
PATH_KEYS = {
    "bin": "bin",
    "lib": "lib",
    "include": "include",
    "lib.shell": "lib.shell",
    "lib.sqlite": "lib.sqlite",
    "lib.duckdb": "lib.duckdb",
    "lib.python": "lib.python",
    "lib.node": "lib.node",
    "lib.lua": "lib.lua",
}


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# —— libc 下限：ELF 的 verneed 里写着「这个文件要 glibc 多新」——
#
# **自己解析，不调 objdump**：清单常常在 macOS 上生成（那边没有 objdump），
# 而 glibc 的版本要求只在 linux 的产物上出现 ⇒ 只需要认 ELF。
#
# 取法：SHT_GNU_verneed 段里每个 vernaux 的名字就是版本名（`GLIBC_2.14`），
# 取其中最大的那个。
SHT_GNU_VERNEED = 0x6FFFFFFE


def _elf_verneed_names(data):
    """ELF 文件需要的版本名集合（非 ELF 或没有 ⇒ 空集）。"""
    if len(data) < 64 or data[:4] != b"\x7fELF":
        return set()
    is64 = data[4] == 2
    end = "<" if data[5] == 1 else ">"
    if is64:
        e_shoff = struct.unpack_from(end + "Q", data, 0x28)[0]
        e_shentsize = struct.unpack_from(end + "H", data, 0x3A)[0]
        e_shnum = struct.unpack_from(end + "H", data, 0x3C)[0]
    else:
        e_shoff = struct.unpack_from(end + "I", data, 0x20)[0]
        e_shentsize = struct.unpack_from(end + "H", data, 0x2E)[0]
        e_shnum = struct.unpack_from(end + "H", data, 0x30)[0]
    if not e_shoff or not e_shnum:
        return set()

    def shdr(i):
        off = e_shoff + i * e_shentsize
        if off + e_shentsize > len(data):
            return None
        if is64:
            return (struct.unpack_from(end + "I", data, off + 4)[0],
                    struct.unpack_from(end + "I", data, off + 0x28)[0],   # sh_link
                    struct.unpack_from(end + "Q", data, off + 0x18)[0],   # sh_offset
                    struct.unpack_from(end + "Q", data, off + 0x20)[0])   # sh_size
        return (struct.unpack_from(end + "I", data, off + 4)[0],
                struct.unpack_from(end + "I", data, off + 0x18)[0],
                struct.unpack_from(end + "I", data, off + 0x10)[0],
                struct.unpack_from(end + "I", data, off + 0x14)[0])

    names = set()
    for i in range(e_shnum):
        h = shdr(i)
        if not h:
            break
        sh_type, sh_link, sh_offset, sh_size = h
        if sh_type != SHT_GNU_VERNEED or not sh_size:
            continue
        # 版本名在**链接的那个字符串表**里（sh_link ⇒ .dynstr），不在本段内
        strh = shdr(sh_link) if sh_link < e_shnum else None
        if not strh:
            continue
        str_base = strh[2]

        # verneed: vn_version(2) vn_cnt(2) vn_file(4) vn_aux(4) vn_next(4)
        pos = sh_offset
        while pos and pos + 16 <= len(data):
            _vn_version, _vn_cnt, _vn_file, vn_aux, vn_next = struct.unpack_from(
                end + "HHIII", data, pos)
            aux = pos + vn_aux
            while aux and aux + 16 <= len(data):
                _hash, _flags, _other, vna_name, vna_next = struct.unpack_from(
                    end + "IHHII", data, aux)
                str_off = str_base + vna_name
                if 0 <= str_off < len(data):
                    end_idx = data.find(b"\0", str_off)
                    name = data[str_off:end_idx].decode("ascii", "replace") if end_idx > 0 else ""
                    if name.startswith("GLIBC_") and not name.startswith("GLIBC_PRIVATE"):
                        names.add(name)
                aux = aux + vna_next if vna_next else 0
            pos = pos + vn_next if vn_next else 0
    return names


def glibc_required(path):
    """这个文件最低要 glibc 多新（不是 ELF / 不需要 glibc ⇒ None）。"""
    with open(path, "rb") as f:
        data = f.read()
    best = None
    for name in _elf_verneed_names(data):
        parts = name[len("GLIBC_"):].split(".")
        try:
            ver = tuple(int(p) for p in parts)
        except ValueError:
            continue
        if best is None or ver > best:
            best = ver
    return ".".join(str(x) for x in best) if best else None


def classify(rel, spec):
    """按**包内的位置**判角色 —— 布局本身就是约定。"""
    parts = rel.split("/")
    top = parts[0]
    base = parts[-1]
    if top == "bin":
        return "cli", "*", "*"
    if top == "include":
        return "header", "*", "*"
    if base == "README.md":
        return "doc", "*", "*"
    if top == "lib":
        # core 的文件名：unix 带 lib 前缀，Windows 不带（cargo 的规矩）
        stem = base.rsplit(".", 1)[0]
        if stem in (spec["core"]["name"], "lib" + spec["core"]["name"]):
            return "core", "*", "*"
        return "upstream-lib", "*", "*"
    if top == "lib.shell":
        # 这一份是 bash + zsh 合出来的（Windows 上只有 bash 段）
        return "host-shim", "shell", "bash+zsh"
    if top.startswith("lib."):
        host = top[len("lib.") :]
        abi = HOST_ENTRY.get(host, ("*", None, None))[0]
        return "host-shim", host, abi
    return "other", "*", "*"


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--dist-root", required=True)
    ap.add_argument("--platform", action="append", default=[],
                    help="<目录名>:<os>:<arch>:<build>")
    ap.add_argument("--toolchain", help="构建时记下的工具链版本（out/toolchain.txt）")
    ap.add_argument("--out-meta", required=True)
    ap.add_argument("--out-version", required=True)
    args = ap.parse_args(argv[1:])

    spec = json.loads(pathlib.Path(args.spec).read_text())
    dist_root = pathlib.Path(args.dist_root)

    artifacts = []
    trees = {}
    libc_max = {}          # os → 这套产物需要的最高 glibc
    for p in args.platform:
        dirname, os_, arch, build = p.split(":")
        root = dist_root / dirname
        if not root.is_dir():
            print(f"跳过：{root} 不在")
            continue
        tree = f"{os_}.{arch}.{build}"
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            rel = str(path.relative_to(root))
            role, host, abi = classify(rel, spec)
            entry = {
                "role": role,
                "host": host,
                "abi": abi,
                "os": os_,
                "arch": arch,
                "build": build,
                "path": rel,
                "sha256": sha256_of(path),
                "size": path.stat().st_size,
            }
            # libc 下限（**信息**：消费者据此判断「我的机器跑不跑得了」）
            need = glibc_required(path)
            if need:
                entry["glibc_required"] = need
                old = libc_max.get(os_)
                if old is None or tuple(map(int, need.split("."))) > tuple(map(int, old.split("."))):
                    libc_max[os_] = need
            artifacts.append(entry)

        tarball = dist_root / f"{dirname}.tar.xz"
        if tarball.is_file():
            trees[f"{os_}/{arch}"] = {
                "sha256": sha256_of(tarball),
                "size": tarball.stat().st_size,
                "tree": tree,
            }

    toolchain = {}
    if args.toolchain and pathlib.Path(args.toolchain).is_file():
        for line in pathlib.Path(args.toolchain).read_text().splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                toolchain[k] = v

    meta = {
        # —— x-cmd pkg 那部分（字段名沿用它）——
        "name": spec["name"],
        "version": spec["version"],
        "homepage": spec.get("upstream", {}).get("url", ""),
        "license": "Apache-2.0 OR MIT",
        "source": {
            "repack-official": [
                "https://github.com/x-cmd-pkgbuild/resvg/releases",
            ],
        },
        "gh_url": "https://github.com/x-cmd-pkgbuild/resvg/releases/download/v%{semantic_version}",
        "download_file_ext": "tar.xz",
        "zipname": "%{tree}.%{download_file_ext}",
        "unpack": "folder",
        "url": {
            "internet": "%{gh_url}/%{zipname}",
            "cn": "%{gh_url}/%{zipname}",
        },
        "path": PATH_KEYS,
        "_build": "0",
        "tree": "%{os}.%{arch}.%{_build}",
        "rule": {
            "/*": {"version": spec["version"]},
            "*/win/x64": {"bin_suffix": ".exe"},
        },

        # —— xpkg 那部分 ——
        "abi": spec["abi"],
        "core": spec["core"],
        "upstream": spec.get("upstream", {}),
        "slots": spec["slots"],
        "entry": {
            host: ({"symbol": sym} | ({"optional": opt} if opt else {}))
            for host, (_abi, sym, opt) in HOST_ENTRY.items()
        },
        "artifacts": artifacts,
        "toolchain": toolchain,
        # —— libc 下限（包级）：linux 这套要 glibc 多新 ——
        #     消费者查表 ⇒ 装之前就知道跑不跑得了
        "libc": {os_: {"system": "glibc", "required": v} for os_, v in libc_max.items()},
    }

    pathlib.Path(args.out_meta).write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    pathlib.Path(args.out_version).write_text(
        json.dumps({spec["version"]: trees}, indent=2, ensure_ascii=False) + "\n")
    print(f"{args.out_meta}: {len(artifacts)} 个 artifact · "
          f"{args.out_version}: {len(trees)} 个 tree")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
