---
name: pkgbuild
description: 打包体系中转层 pkgbuild —— 工厂造包、事实中转、生态仓签名收录的三步分工；metadata 的格式与契约、每个生态验哪一层、加新包/改流程/查某个包在哪时加载。给 x-cmd 生态加包、写或改 metadata、加新生态仓、排查"客户端装到的版本不对"时加载。
metadata:
  related: "release,org-repo-setup"
---

# pkgbuild —— 打包体系中转层

**一句话**：工厂造包 → 本层出事实 → 生态仓签名并收录。

## 三层与分工

| 层 | 仓 | 产出 | 不产出 |
|---|---|---|---|
| 工厂 | `x-cmd-pkgbuild/<pkg>` | 各格式的包（deb/rpm/apk/conda/pacman）+ `artifacts.json`（造了什么）| 索引、签名 |
| 中转（本仓）| `x-cmd/pkgbuild` | `metadata/packages.json`（有什么）| 包、索引 |
| 生态 | `x-cmd/{rpm,deb,apk,pacman,conda-pkg}` | 索引、签名、映射表、落地页 | 造包 |

**二进制不搬家**。工厂的 release 是包的唯一出处；生态仓取自己那一份格式，
签名后放自己的 release（私钥只在有钥匙的仓里 —— 钥匙搬不动，就在那儿签）。

## 三条不能破的规矩

1. **事实与推导分开。** 本仓只出**事实**（哪个文件、什么格式、什么架构、
   校验和、在哪）。协议路径（`pool/main/x/…`、`Packages/…`）是**推导**，
   由各生态仓按自己的 skill 生成 —— 事实一处，推导各处。
2. **生成物必须进仓。** 写完 `metadata/`、`packages.json`、索引，都要 commit。
   少这一步 ⇒ 客户端拿到的还是旧的（曾因此 apk 0.5.0 404）。
3. **幂等。** 同一份事实被重复处理，结果必须一样：签名可重做、上传可覆盖、
   索引可重建、`cp -r` 覆盖前先删。

## 事实长什么样

见 [references/metadata-contract.md](references/metadata-contract.md)。
一句话版：

```json
{ "packages": { "spinip": { "releases": [ { "version": "0.5.0",
    "assets": [ { "file": "spinip_0.5.0_amd64.deb", "format": "deb",
                  "arch": "amd64", "sha256": "…", "size": 1292,
                  "download": "https://…" } ] } ] } } }
```

## 谁验哪一层（实测，别照抄别的生态）

见 [references/signing-layers.md](references/signing-layers.md)。
**deb/apk 只签索引就够；rpm/pacman 必须签包** —— 只签 metadata 时，
dnf 会 "skipped OpenPGP checks" 放过去（等于没验），pacman 直接不装。

## 干活

- **加一个新包**：在 `x-cmd-pkgbuild/<pkg>` 造包 → 造完写 `artifacts.json` →
  本仓 `tools/scan.py` 扫到 → 生态仓按事实收录。生态仓**不用改**。
- **加一个新生态仓**：抄 [templates/eco-repo/](../../templates/eco-repo/)，
  填协议路径与索引工具即可。
- **排查"客户端装的不是最新版"**：先看 `metadata/packages.json` 里有没有那一版
  → 再看那个生态仓的索引里有没有 → 再看它的映射表（**这三处都要对**，
  实测三个缺陷分别就出在这三处）。

## 参考

- [references/pipeline.md](references/pipeline.md) —— 三步流程、触发与幂等
- [references/metadata-contract.md](references/metadata-contract.md) —— 事实格式与 `artifacts.json`
- [references/signing-layers.md](references/signing-layers.md) —— 签名分层与钥匙归属
