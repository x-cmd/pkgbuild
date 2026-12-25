# <eco> —— <生态名>

> 生态仓的骨架。新开一个生态仓 = 抄这个目录 + 填四处空。

## 四处必须自己填

| # | 要填的 | 在哪 | 填错了会怎样 |
|---|---|---|---|
| 1 | **格式名**（`rpm` / `deb` / …）| workflow 的 `ECO_FORMAT` | 收不到属于自己格式的条目 |
| 2 | **协议路径**（客户端怎么拼 URL）| `tools/make-index.sh` 与映射表生成 | 客户端 404 |
| 3 | **索引工具** | `tools/make-index.sh` | 客户端读不到索引 |
| 4 | **签什么**（包 / 索引 / 两者）| workflow 的签名那一步 | "验签"只是句口号 |

## 抄之前先看

- [skills/pkgbuild/SKILL.md](../../skills/pkgbuild/SKILL.md) —— 中转层怎么用
- [references/signing-layers.md](../../skills/pkgbuild/references/signing-layers.md) —— 各生态验哪一层（实测）

## 目录

```
.github/workflows/sign-index.yml   唯一的 workflow：按事实循环
tools/make-index.sh                建索引（生态特有）
tools/sign.sh                      签名（薄封装，格式统一）
skills/<eco>/SKILL.md              这个生态的规矩（给 agent 看）
packages.json                      映射表：协议路径 → release 资产
keys/                              公钥
```

## 这个仓的 workflow 里不许出现包名

包名由 `x-cmd/pkgbuild` 的事实决定。写死包名 = 加一个包就要改一个仓 ——
这正是要消掉的东西。
