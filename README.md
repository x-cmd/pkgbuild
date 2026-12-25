# x-cmd/pkgbuild

> x-cmd **打包体系**的控制面：谁造了什么包 → 一份事实(metadata) → 各生态仓照着干活。

## 这个仓是什么

它是**中转层**，但中转的是**事实**，不是二进制。

```
x-cmd-pkgbuild/<pkg>          x-cmd/pkgbuild（本仓）        x-cmd/{rpm,deb,apk,pacman,conda-pkg}
   造包（工厂）                   扫一遍，出事实               签名 + 建索引 + 收录
   release: .deb/.rpm/.apk       metadata/packages.json      各自的仓库与落地页
   artifacts.json ──────────────▶  每天一次
```

二进制**不搬家**：工厂出的包就在工厂的 release 里，生态仓只取自己那一份格式。
本仓中转的是「哪个包、哪个版本、什么格式、什么架构、校验和是多少、在哪」。

## 为什么要有这一层

1. **加新包不用改生态仓的 workflow。** 现在每个生态仓的 workflow 里都硬编码着
   `gh release download … --repo x-cmd-pkgbuild/spinip` —— 加一个包就要改五个仓。
   本仓出事实之后，生态仓的 workflow 变成"按事实循环"，与包的数量无关。
2. **只扫一次。** 上游 release 有十几个资产，谁在哪一版、sha256 是多少，
   只在本仓解析一次；生态仓不再各自去猜。
3. **多一份可读的状态。** `metadata/packages.json` 是机读事实，
   人也能直接看：现在到底有哪些包、哪些版本、哪些格式。

## 边界

| 本仓管 | 本仓不管 |
|---|---|
| 扫描、事实(metadata)、触发协议 | 造包（那是 `x-cmd-pkgbuild/<pkg>`）|
| 各生态仓的 skill 与脚手架模板 | 索引格式（各生态仓自己的事）|
| 什么规矩不能漂（签名分层、幂等）| 私钥（只在有钥匙的生态仓的 CI 里）|

## 从哪里开始读

1. [skills/pkgbuild/SKILL.md](skills/pkgbuild/SKILL.md) —— 这个仓怎么用
2. [skills/pkgbuild/references/pipeline.md](skills/pkgbuild/references/pipeline.md) —— 三步流程与分工
3. [skills/pkgbuild/references/metadata-contract.md](skills/pkgbuild/references/metadata-contract.md) —— 事实的格式
4. [skills/pkgbuild/references/signing-layers.md](skills/pkgbuild/references/signing-layers.md) —— 每个生态验哪一层
5. [templates/eco-repo/](templates/eco-repo/) —— 新开一个生态仓的骨架

## 跑一下

```sh
x repo update x-cmd/pkgbuild
tools/scan.py                 # 扫一遍，写出 metadata/packages.json
tools/scan.py --check         # 只比对，不写（CI 用：事实与实际对不上就红）
```

工厂侧那个「写一份造了什么」的工具在正本处：
`x-cmd-pkg/mneme/tools/make_artifacts.py`（工厂的 build 流程最后一步调用它）。
