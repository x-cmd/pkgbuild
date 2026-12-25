# 三步流程：造 → 扫 → 签收

## 全貌

```
   ┌ 工厂 ────────────────┐      ┌ 中转 ─────────┐      ┌ 生态 ─────────────┐
   │ x-cmd-pkgbuild/<pkg> │      │ x-cmd/pkgbuild │      │ x-cmd/rpm         │
   │                      │      │               │      │ x-cmd/deb         │
   │ 造五种格式的包        │ ───▶ │ 扫一遍         │ ───▶ │ x-cmd/apk         │
   │ release: 资产         │      │ 出事实         │      │ x-cmd/pacman      │
   │ artifacts.json: 造了什么│      │ metadata/      │      │ x-cmd/conda-pkg   │
   └──────────────────────┘      └───────────────┘      └───────────────────┘
        二进制在这里                  事实在这里              签名、索引、映射在这里
        （唯一出处）                 （只扫一次）              （钥匙在这里）
```

## 第一步：造（工厂）

`x-cmd-pkgbuild/<pkg>` 的 build 流程要产出两样：

1. **包**：deb / rpm / apk / conda / pacman，放进 release（tag `<pkg>-<版本>`）；
2. **`artifacts.json`**：造了什么的清单 —— 每个资产的文件名、格式、架构、
   sha256、大小、下载地址。

`artifacts.json` 必须是 build 流程**自己写的**（它最清楚自己造了什么）。
从资产名反推格式与架构是下策（`spinip_0.5.0_amd64.deb` 里的 `_` 与 `.` 混用，
猜错一次就是一次 404）。

## 第二步：扫（中转）

`tools/scan.py` 扫 `x-cmd-pkgbuild` org 下的每个仓：

- 读它的 release（tag、资产名、下载地址）；
- 读它的 `artifacts.json`（有就用；没有就退回按名字猜，并在结果里标 `"inferred": true`）；
- 汇总成 `metadata/packages.json`。

**产物是事实，不是索引。** 不含协议路径、不含签名、不含任何生态特有的东西。

**每天一次**（cron 或手动）。扫完 → commit `metadata/` → 各生态仓按需消费。

## 第二步半：签好的包传回工厂的 release（跨 org ⇒ GitHub App）

工厂造出来的包**不签名** —— 私钥只在有钥匙的生态仓的 CI 里（GitHub 的 secret
只写不可读，**搬不动**）⇒ 签名只能在 signer 仓里做。

signer 签完，把**签好的那一份**传回它的来源 release：

```
rpm   （签名在包里面）→ 签好的另存 <base>.x-cmd-signed.rpm → 传回工厂 release
pacman（分离签名）      → 包**不改名**，签名是 <包名>.sig → 传回工厂 release
deb / apk / conda       → 不签包（客户端只验索引）
```

跨 org 的传回用 App 令牌（PKG_PUBLISH_SIGNER）；本仓的历史包传回本仓 release
（同 org，GITHUB_TOKEN 就够）。

跨 org 用 GitHub App（`PKG_PUBLISH_SIGNER`）：私钥签 JWT → 换 installation token。
**自己实现，不用第三方 action**（`tools/app-token.sh`）—— 沿用各仓「零 uses」的规矩。

**协议路径一个字不变**：索引里的 `location href` / `%FILENAME%` 仍是**原名**
（`Packages/spinip-0.5.0-1.x86_64.rpm`），但文件内容是签好的那一份
⇒ 客户端照旧按原路径取，哈希与签名都对得上。映射表指向**签好那个资产**的 URL。

四个生态各自签什么（别照抄别的生态）：

| 生态 | 签什么 | 要传回签好的包吗 |
|---|---|---|
| deb | 索引 | 不要（客户端只验索引）|
| apk | v3 索引 | 不要（包的签名段是格式要求，不要求是我们的钥匙）|
| rpm | **包** + repomd | 要 |
| pacman | **包** + db | 要 |
| conda | 不签（TTDY）| 不要 |

## 第三步：签收（生态）

每个生态仓拿事实里**属于自己格式**的那些，做四件事：

1. 取包（按 `download` 与 `sha256` 核对；**大小先对**，截断的下载要重下）；
2. 签（该签包就签包 —— 见 [signing-layers.md](signing-layers.md)）；
3. 建索引（自己的格式：apt 的 Packages / dnf 的 repodata / apk 的 v3 索引 /
   pacman 的 db / conda 的 repodata）+ 签 metadata；
4. 收录：映射表（协议路径 → release 资产 URL）+ 索引进仓 + commit。

## 触发：推 vs 拉

**以"拉"为主，"推"为辅。**

- 生态仓**每天自己跑一次**（schedule），处理"事实里有、我的索引里还没有"的条目。
- 中转层扫完可以顺手 dispatch 一下（让生态仓立刻处理），但**不能只靠这个** ——
  dispatch 会丢（权限、限流、仓库改名），丢了就永远卡在那里。

⇒ 幂等是前提：**状态由生态仓自己的仓决定**（我的索引里有没有这一版），
事实只是工作清单。这样"跑十遍"和"跑一遍"结果一样。

## 三处状态必须同时对

排查"客户端装的不是最新版"时，按顺序看：

| 看哪 | 在哪 | 对不上意味着 |
|---|---|---|
| 事实 | `x-cmd/pkgbuild` 的 `metadata/packages.json` | 工厂的包没被扫到（`artifacts.json` 没写/没 commit）|
| 索引 | 生态仓的索引文件 | 签收那一步没跑或跑挂了 |
| 映射 | 生态仓的 `packages.json` | **协议路径与客户端请求的路径对不上 ⇒ 404** |

实测三个缺陷分别落在后两处：rpm 的索引从没更新过（`cp -r` 进了子目录）、
apk 的映射表写完没 commit、apk 映射表的键带了 `.apk` 后缀。


## 加一个包要改哪儿

**生态仓：一个字都不用改。**

| 要做的事 | 在哪 |
|---|---|
| 造包 | 新建 `x-cmd-pkgbuild/<pkg>`（抄 `templates/eco-repo/` 或用 `make-factory.py`）|
| 登记事实 | 中转层扫到就有了（`tools/scan.py`）|
| 收录 | signer 按事实循环 ⇒ 自动 |

**要改的只有工厂自己**（清单、断言、上游地址）。

## 踩过的坑（试点时抓到的）

| 坑 | 症状 | 解法 |
|---|---|---|
| 产物 600 且属主 root | runner 读不了、改不了权限 | **在容器里 chmod** |
| 表达式里塞命令替换 | workflow 判为非法 | 先算好，写进 `$GITHUB_OUTPUT` |
| 下载被截断 | sha256 对不上 | 先对大小，不对就重下 |
| raw 的 CDN 缓存 | 拿到旧事实 | URL 加时间戳 |
| release 同名资产 | 传不上去 | 先删同名的 |
| 传目录 | "is a directory" | 只传文件 |
| 私钥搬不动 | 签不了包 | 签名在有钥匙的仓；跨 org 用 App |
