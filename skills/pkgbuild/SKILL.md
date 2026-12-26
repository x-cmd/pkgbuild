---
name: pkgbuild
description: x-cmd 打包机制的标准 —— 工厂造包（不签名）、中转层出事实、signer 签名并收录；两层签名各是什么、协议路径与 release 资产名的关系、产物两种去处（生态仓 / x-cmd 本体）、加一个新包要改哪儿、造完怎么测。造包、接进生态、排"客户端装的不是最新版"、加新生态仓时加载。
metadata:
  related: "release,org-repo-setup"
---

# 打包机制的标准

**一句话**：工厂造包（不签名）→ 中转层出事实 → signer 签名并收录。
**加一个包，生态仓一个字都不用改。**

## 三层

| 层 | 仓 | 做什么 | 不做什么 |
|---|---|---|---|
| **工厂** | `x-cmd-pkgbuild/<pkg>` | 造产物 + **写清单** + **自测** | 不签名、不建索引 |
| **中转** | `x-cmd/pkgbuild`（本仓）| 扫一遍 ⇒ **事实**（谁造了什么、什么格式、什么架构、sha256、在哪）| 不造包、不签名、不建索引 |
| **生态 / 消费方** | `x-cmd/{rpm,deb,apk,pacman,conda-pkg}`（OS 生态）<br>`x-cmd/x-cmd`（本体，xpkg 能力包）| 取 → **签** → 建索引/metadata → 收录 | 不造包 |

**产物有两种去处**（同一套工厂形状，落点不同）：

- **CLI 生态包**（deb/rpm/apk/conda/pacman）→ 进 OS 生态仓，客户端用 apt/dnf/apk/pacman/pixi 装；
- **xpkg 能力包**（每个 target 一份，宿主进程内加载）→ 进 x-cmd 本体的树，宿主按名加载。

## 签名：两层都做

**标准：索引/metadata 一律签；包也签（格式允许时），签的都是我们那把钥匙。**

客户端验哪一层是**协议**定的，我们不靠它兜底：

| 格式 | 索引/metadata | 包怎么签 | 客户端实际验的 |
|---|---|---|---|
| deb | 签（`InRelease` clearsign）| 分离签名 `.asc`（apt 不查，但有据可查）| 只验索引 |
| rpm | 签（`repomd.xml.asc`）| **内嵌**签名（另存 `<base>.x-cmd-signed.rpm`）| **验包** + 验索引 |
| apk | 签（v3 索引 `apk adbsign`）| 格式要求必须有签名段（abuild 用临时钥匙生成）；客户端不验它 | 只验索引 |
| pacman | 签（`<db>.sig`）| **分离**签名（`<包名>.sig`，包本身不改名）| **验包** + 验 db |
| conda | 不签（协议没有这概念，TTDY）| —— | 只验索引 |

**私钥搬不动** —— GitHub 的 secret 只写不可读，私钥销毁后取不回来
⇒ **签名只能在有钥匙的仓里做** ⇒ 工厂不签名，signer 签。
⇒ 跨 org 传回（工厂在 `x-cmd-pkgbuild`）要用 **GitHub App**（`PKG_PUBLISH_SIGNER`），
取令牌自己实现（`tools/app-token.sh`，零第三方 action）。

## 路径与资产名：一套名字

**索引里写的路径，最后一段就是 release 里的资产名** ⇒ 一一对应。

```
客户端请求：/rpm/Packages/spinip-0.5.0-1.x86_64.x-cmd-signed.rpm
      ↓ worker 查映射表（packages.json：同名 ⇒ 同一份资产）
实际给它的：…/releases/download/…/spinip-0.5.0-1.x86_64.x-cmd-signed.rpm
```

- 索引**用签好后的文件名**（rpm 带 `.x-cmd-signed` 标记；pacman 是原名 +
  `.sig`；deb/apk/conda 是原名，因为格式没有可用的包签名）；
- 客户端请求的路径**与资产名一字不差** ⇒ 映射表退化成"同名解析"。

**两条取乱之道（重要）**：

1. **映射不许"灵活"。** 拿 A 的名字去指 B，就是给自己埋一张要人维护的对照表 ——
   改了包名就 404，排查时还看不出是表过期了。
   ⇒ **索引里写的路径，最后一段就是 release 里的资产名**（同名 ⇒ 同物）。
   ⇒ release 里"签过的"与"没签的"两份并存**没问题**（后缀讲清楚了）：
   一份是发布物，一份是构建记录。**乱的是"同一个东西有两个名字"。**
2. **文档要与实际对齐。** 文档里的每条断言，要么实测来的，要么由工具校验的
   （像 CI 里"事实与实际对不上就红"）。凭印象写的最危险 —— 没人会挡它。

（教训在 edwinjhlee/ai#166。）

## 事实 vs 推导

- **事实**（中转层出）：哪个包、哪个版本、什么格式、什么架构、sha256、下载在哪。
- **推导**（各消费方出）：协议路径（`pool/main/x/…`、`Packages/…`、`<arch>/<名>-<版本>.apk`…）、
  索引怎么建、签什么。

混在一起就变成"一处推导、多处抄" ⇒ 协议路径只许在消费方那里算。

## 加一个包要改哪儿

**只改工厂自己**（清单、断言、上游地址）。生态仓一个字都不用改
—— 它们的 workflow **按事实循环**，包名不在 workflow 里。

| 要做的事 | 在哪 |
|---|---|
| 造包 | 新建 `x-cmd-pkgbuild/<pkg>`（`make-factory.py` 或抄 `templates/eco-repo/`）|
| 登记事实 | 中转层扫到就有了（`tools/scan.py`）|
| 收录 | signer 按事实循环 ⇒ 自动 |

## 怎么决定"要签哪些"

**不是每次全签。** 签名带时间戳 ⇒ 同一份内容重签出来**字节不同** ⇒
资产被替换 ⇒ 客户端/CDN 缓存 ⇒ 混乱。所以**能不重签就不重签**。

两处 diff：

| 比什么 | 在哪 | 干什么 |
|---|---|---|
| 事实 vs **上一版事实** | 中转层（`metadata/` 进仓 ⇒ git 有历史）| 标出哪些资产的 sha256 变了（`changed`）|
| 事实 vs **已签记录** | 生态仓的 `signed.json`（包 → 版本 → 指纹）| **指纹相同 ⇒ 跳过**，不重签、不重传 |

**指纹** = 该版本全部资产 sha256 排序后的哈希（内容寻址 ⇒ 同样内容必同样指纹）。
签名器只处理"没签过"或"指纹变了"的版本；跳过的版本，映射表仍指向**已签好的那个资产**
（URL 记在 `signed.json` 里）。

⇒ 加一个新包 / 发一个新版本 ⇒ 只有它被签；其余原封不动。

## 造完怎么测（工厂自测）

**闸门：不过就不算造好。**

```sh
tools/build-all.sh              # 造 + 自测 + 写 artifacts.json
tools/e2e/packages.sh --pkg <名> --version <版本> \\
    --out cli/out --spec cli/test-spec.txt      # 只跑自测
```

自测 = **五个生态各一个干净容器**：本地建索引 → 一次性测试钥匙签名 → 起本地 http →
**真客户端**装 → 跑断言 → **逐字对上输出**。

断言文件（`cli/test-spec.txt`）每行 `命令<TAB>期望输出`
（`re:` 开头 = 正则；`{{VERSION}}`/`{{PKG}}` 由测试台替换）。

三层测试别混：**工厂自测**（造完立刻测）· **生态 e2e**（从公网装、验签、跑对）。

## 参考

- [references/pipeline.md](references/pipeline.md) —— 三层流程、触发与幂等、试点踩的坑
- [references/metadata-contract.md](references/metadata-contract.md) —— 事实的格式与 `artifacts.json`
- [references/signing-layers.md](references/signing-layers.md) —— 签名分层与钥匙归属
