---
name: pkgbuild
description: 把一个项目包成 xpkg（跨宿主原生能力包）的完整流程 —— 能力描述、core、宿主入口、容器构建、逐宿主测试、清单、发版，以及我们踩过的坑。开始包一个新能力时加载。
metadata:
  related: "x-cmd-pkgbuild/resvg, x-cmd-pkgbuild/xpkg, goruzi/build"
---
> ⚠️ **这份 skill 描述的是旧模型**（core + vtable + 生成胶水）。
> 新模型见 **[xpkg-cap](../xpkg-cap/SKILL.md)**（导出函数即契约 · 每个 target 一份文件）。
> 本页里「宿主怎么按名加载」「各平台的坑」仍然有效。


# Skill: 把一个项目包成 xpkg

**版本**: 1.0
**创建日期**: 2026-12-23
**来源**: resvg（第一个试点）+ zhhz（第二个）两轮打磨

---

## 目的

一个 **xpkg** = 一个能力，让 **bash / zsh / sqlite / duckdb / python / node / lua**
在**各自进程里**按名调它（不 spawn 子进程、不管道）。

判据只有一条：**下载就能力** —— 装上以后，每个宿主按自己的规矩一喊就该成；
消费者**不改名、不拼装**。

---

## 第零步：这个项目**能包**吗

| 问题 | 不行就别包 |
|---|---|
| 上游给 **C ABI** 吗？| 没有就**加一层**（自己项目 ⇒ 直接加；第三方 ⇒ 我们写薄壳，不改它）|
| 能力是**纯计算**吗？| 有网络/写文件/改系统 ⇒ 不适合当「按名调用的能力」（如写 `/etc/hosts`）|
| 输出**确定**吗？| 不确定 ⇒ 测试没法断言 |

**能力本体是 Rust/Zig 的** ⇒ 那份库就是「上游那份库」（`lib/`），core 是 C 薄壳。

---

## 仓的形状

```
<包仓>/
├── 1.0.0-dev/                ← **版本目录**（一个版本一个目录）
│   ├── capability.json       能力描述（名字 / 槽位 / 形状 / 参数）
│   ├── core/c/src/core.c     能力实现（**C**，薄壳）
│   ├── sourcecode/           上游源码（vendored，**零改动**）
│   ├── test/                 载荷 + 断言（**这个包自己的**）
│   └── RELEASE.md
├── build.sh                  编一个平台（容器里）
├── matrix.sh                 编矩阵 + 打包 + 清单
└── deps/                     上游的头（sqlite3ext.h / duckdb.h …）
```

**与版本无关的代码放仓根** ⇒ 新版本不用重写一套构建代码。

两个外部依赖（都**公开**，CI 能直接 clone）：

```sh
XPKG="$HOME/.x-repo/github.com/x-cmd-pkgbuild/xpkg"   # ABI 头 / runtime / 宿主模板 / 生成器 / 测试
GORUZI="$HOME/.x-repo/github.com/goruzi/build"          # 镜像 digest / epoch / 矩阵 / 确定性打包 / 清单
```

---

## 1. 能力描述（`capability.json`）

```json
{
  "name": "resvg",
  "version": "1.0.0-dev",
  "abi": 1,
  "core": { "name": "x_resvg", "abi": 1 },
  "upstream": { "name": "resvg", "version": "0.51.0", "url": "…" },
  "primary": "render_svg",
  "slots": [
    { "name": "render_svg", "in": "text", "out": "bytes" },
    { "name": "convert", "in": "text", "out": "text",
      "params": [ { "name": "config", "shape": "text" } ] }
  ]
}
```

- **槽位名 = 宿主里函数的名字**（`resvg.render_svg(...)`、`select convert(...)`）。
- **形状**：`text` / `bytes` ⇒ 宿主按它选呈现方式（node 给 Buffer、sqlite 给 blob、
  python 给 bytes / str）。**core 不需要知道宿主**。
- **参数**（abi 2）：**载荷在前、参数在后**；参数的**名字**给 python 的关键字用法与文档用，
  别的宿主按位置传。

## 2. core（C，薄壳）

**规矩**：core 不带运行时（用 **C**，2.5 KB(xz) 的地板）⇒ 比被包的东西还小就失败了。

```c
/* ① 找到上游那份库（按路径 dlopen，不猜名字） */
/* ② 调它的 C API */
/* ③ 载荷进出：内存由 core 分配与释放（宿主不碰） */
```

- 上游那份库**不改名**（社区习惯）；core 用**绝对路径** dlopen 它。
- core 名字要**全局唯一**：`libx_<能力>.<ext>` ⇒ 跨包不抢错。

## 3. 宿主入口：**一个字都不用写**

`tools/gen_glue.py`（在 `x-cmd-pkgbuild/xpkg`）按 `capability.json` 生成各宿主的入口
⇒ **换能力时，宿主模板一个字都不用改**。

| 宿主 | 入口文件 | 怎么找到 | 怎么调 |
|---|---|---|---|
| bash | `lib.shell/<能力>.so` | 全路径 | `enable -f <路径> <能力>`，载荷走 stdin |
| zsh | `lib.shell/<能力>.so` | shell 内设 `module_path` | `zmodload <能力>` |
| python | `lib.python/<能力>.abi3.so` | `PYTHONPATH` | `import <能力>` |
| node | `lib.node/<能力>.node` | `NODE_PATH` | `require('<能力>')` |
| lua | `lib.lua/<能力>.so` | `package.cpath` | `require('<能力>')` |
| duckdb | `lib.duckdb/<能力>.duckdb_extension` | 消费者的扩展目录 | `LOAD <能力>`（要 `-unsigned`）|
| sqlite | `lib.sqlite/x-<能力>.<ext>` | loader 路径 | `.load x-<能力>` |

**两条命名规矩**（我们踩过）：

1. **入口的基名 = 能力名**（宿主按名找，靠它）；
2. **入口的 basename 不得等于上游那份库的 basename** ⇒ 撞了就加前缀（`x-`）。

## 4. 构建（容器里）

- 镜像按 **digest** 钉死（`goruzi/build` 的 `lib/common.sh`）；
- 依赖按 **lock/版本**；下载物按 **URL + sha256**；
- Rust 加 `--remap-path-prefix`（二进制里不留绝对路径）；
- `SOURCE_DATE_EPOCH` 固定 mtime；
- 打包用容器里的 **GNU tar**（`--sort=name --mtime=@epoch --owner=0 --group=0
  --numeric-owner --format=gnu`）+ **单线程 xz**；
- 只编某几个平台：`XPKG_TREES="linux.x64.0 win.x64.0" sh matrix.sh`。

## 5. 测试：**加载（共享）+ 断言（每包）**

```
$XPKG/test/hosts.sh <dist 目录> <capability.json> <包测试目录>
```

包测试目录里三个文件：

| 文件 | 是什么 |
|---|---|
| `payload` | 载荷（文件）|
| `params` | 参数（每行一个；**可省**）|
| `assert.sh` | 断言：`$1` = 输出文件（**原始字节**）⇒ 退出 0 = 过 |

**为什么拆开**：加载那半所有能力都一样 ⇒ 住共享仓；断言那半是能力的事 ⇒ 归包。

三态：**✓ 过 · ✗ 不过 · – 跳过**（宿主没装不是失败 ⇒ CI 上按机器现状说话）。

## 6. 清单与发版

- 清单：`goruzi/build/tools/gen_manifest.py` ⇒ `meta.tt.json` + `version.tt.json`
  （逐文件的 sha256 / 大小 / 角色 / 宿主 / ABI / **glibc 下限**）。
- 发版：`tag = v<版本>`，资产 = `<tree>.tar.xz`（五个平台），`.gitattributes` 把历史版本目录
  标 `export-ignore`。
- **仓里不放二进制**；工具链是「URL + sha256」现场下。

---

## 踩过的坑（照着查）

| 现象 | 根因 | 怎么办 |
|---|---|---|
| 某宿主「找不到 core」 | node 用 **`\\?\` 扩展路径**加载 `.node` ⇒ 路径里混 `/` 就废了 | Windows 拼路径一律 `\`、剥掉 `\\?\` 前缀 |
| zsh 说「没有那个文件」 | zsh 找模块的后缀是**编译期**定的（`DL_EXT`）：系统的要 `.so`、brew 的要 `.bundle` | 两个名字都放（**硬链** ⇒ 磁盘一份、tar 一份）|
| 输出比预期短一半 | 输出走了 **shell 变量** ⇒ **NUL 被吞掉** | 输出**直接落文件**，别过变量 |
| duckdb 的输出是乱码 | 它的 COPY 是 **CSV** ⇒ 二进制被转义 | `to_base64()` 再解回来 |
| sqlite 的输出多了字节 | 输出是 blob ⇒ 要 `cast(... as blob)` | 按形状 cast |
| 宿主整个进程死了 | 上游 Rust 的 **panic=abort** 穿过 FFI | cdylib 用 **panic=unwind** 编 + 边界 `catch_unwind` |
| 装了却跑不起来 | glibc 太老 | 清单里记 `glibc_required`；「上游支持什么我们就支持什么」|
| 两份文件互相覆盖 | 汇聚层**按 basename 拍平** | 入口的 basename 不得与上游那份库相同 |

---

## 相关

- `x-cmd-pkgbuild/mneme` —— 规范与决策（**先读它**）
- `x-cmd-pkgbuild/xpkg` —— ABI 头 / runtime / 宿主模板 / 生成器 / 测试
- `goruzi/build` —— 镜像 / 确定性打包 / 清单
- `x-cmd-pkgbuild/resvg` —— 第一个试点（照着抄）
