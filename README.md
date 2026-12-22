# goruzi/build —— 共享构建库

> 全局构建镜像（ruzi 的下一站）**加**一套共享的构建库。
> 设计 HQ 在 `goruzi/mneme`（issue #1 开发要求 · #2 镜像 · #3 可复现 · #4 macOS · #5 共享库）。
> 第一个用户：`x-cmd-pkgbuild/resvg`。

## 为什么有它

每个项目都在重写同一批东西：矩阵定义、确定性打包、清单生成、逐宿主验证、缓存卷。
⇒ **镜像解决「工具一样」，共享库解决「做法一样」**。

更要紧的是：所有项目用**同一个 digest** 的镜像 ⇒ 跨项目的 Rust 版本一致 ⇒
一个项目的能力包（core）能被另一个项目的 runtime 加载 ⇒ 这是「多 runtime 可加载」的前提。

## 里面有什么

```
lib/common.sh          镜像 digest（单一出处）、SOURCE_DATE_EPOCH、缓存卷、默认矩阵
lib/package.sh         确定性打包（容器里的 GNU tar）+ 逐文件 sha256
tools/gen_manifest.py  清单生成（meta.tt.json + version.tt.json）
image/Dockerfile       全局镜像（ruzi 的下一站）
```

## 怎么用（项目侧）

```sh
GORUZI="${GORUZI:-$HOME/.x-repo/github.com/goruzi/build}"
[ -d "$GORUZI" ] || { echo "缺 goruzi/build：$GORUZI"; exit 1; }
. "$GORUZI/lib/common.sh"
. "$GORUZI/lib/package.sh"

# 矩阵（每行 = <rust 三元组>|<zig 目标>|<tree>|<os>|<arch>|<_build>）
goruzi_default_matrix | while IFS='|' read -r RT ZT TREE OS ARCH BUILD; do ... done

# 确定性打包
goruzi_package "$VDIR/dist" "$TREE"

# 清单
python3 "$GORUZI/tools/gen_manifest.py" --spec "$VDIR/capability.json" \
    --dist-root "$VDIR/dist" --platform "$TREE:$OS:$ARCH:$BUILD" \
    --out-meta "$VDIR/meta.tt.json" --out-version "$VDIR/version.tt.json"
```

环境变量（都能覆盖）：

| 变量 | 默认 | 是什么 |
|---|---|---|
| `GORUZI_IMAGE` | `ghcr.io/sumimi-dev/ruzi@sha256:5390…` | **构建镜像（按 digest）** |
| `GORUZI_EPOCH` | `1735689600` | 产物 mtime 固定（SOURCE_DATE_EPOCH 语义） |
| `GORUZI_CARGO_VOLUME` | `goruzi-cargo` | cargo registry 缓存卷（跨项目共用） |
| `GORUZI_ZIG_VOLUME` | `goruzi-zig-cache` | zig 缓存卷 |

## 第一个用户：resvg（已经切过来了 ✓）

`x-cmd-pkgbuild/resvg` 的 `build.sh` / `matrix.sh` / `test/repro.sh` 现在都从这里取：

- 镜像 digest、epoch、缓存卷、矩阵 ⇒ `lib/common.sh`
- 确定性 tar ⇒ `lib/package.sh`
- 清单 ⇒ `tools/gen_manifest.py`

⇒ **重构后五个平台的 sha256 一个字节没变**（可复现的实证）✓ 逐宿主验过 9/9 × 2 平台。

## 「固定复原」的两层

| 层 | 状态 |
|---|---|
| **产物可复原**（同输入 ⇒ 同 sha256）| ✓ 已证：resvg 切换到共享库后五个平台的 sha256 一个字节没变 |
| **工具链可复原**（镜像没了也能重建出同一个 digest）| ✗ 还差：`apk add` 取的是「当时的包」⇒ 重跑会拿到新版本 |

要第二层也得成立，**镜像的输入都得钉死**：

- base 镜像按 digest ✓（已有）
- **装进镜像的每个包按确切版本 + 校验和** ⇒ 最好把 `.apk` 文件 vendored 进仓（git 的 sha 兜着）⇒ 镜像能从仓里重建
- 层的时间戳 ⇒ buildkit 的 `rewrite-timestamp` / `SOURCE_DATE_EPOCH`
- 构建器版本（docker / buildx）也要钉

⇒ 所以 goruzi 的仓要多一样东西：**镜像的输入清单**（base digest + 每个包的版本/sha256 +
Dockerfile 的 sha256 + 构建器版本）—— 它既是给人看的 SBOM，也是**复原的依据**。

（不过「固定复原」的底线更简单：**镜像的 digest 不删**（registry 里长期留着）⇒ 只要 digest 在，
产物就永远能复现；真正要「能重建」的是灾难恢复场景。）

## 还没做的

- [ ] 矩阵的自定义（现在只有默认矩阵；项目要加变体得能覆盖）
- [ ] 缓存卷对**可复现**的影响没验（依赖已由 lock 钉住，理论上不影响，但没测过）
- [ ] 镜像还没构建/推送（Dockerfile 写好了；`ghcr.io/sumimi-dev/goruzi` 要建）
- [ ] node 头的 sha256 钉死（现在只钉版本）
- [ ] Apple SDK 的注入（issue #4）

## 相关

- `goruzi/mneme` —— 设计 HQ（决策、待定、故事）
- `x-cmd-pkgbuild/resvg` —— 第一个用户
- `x-cmd-pkgbuild/mneme` —— pkg org 的规范与发版规则
