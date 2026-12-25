# 签名分层：谁验哪一层

> 全部是**实测**结论（干净容器里用真客户端装的），不是照抄别的生态。

## 我们的标准：两层都签

**索引/metadata 一律签；包也签（格式允许时），签的都是我们那把钥匙。**

**客户端验哪一层是协议定的 —— 我们不靠它兜底。**
"客户端不验包"只是说明"签了包也看不出差别"，**不是"可以不签"**。

| 格式 | 索引/metadata | 包怎么签 | 客户端实际验的 |
|---|---|---|---|
| **deb** | 签（`InRelease` / `Release.gpg`）| 分离签名 `.asc`（apt 不查，但有据可查）| 只验索引 |
| **apk** | 签（v3 索引 `apk adbsign`）| **内嵌**签名段（格式要求 ⇒ 必须有；**要用我们的钥匙**）| 只验索引 |
| **rpm** | 签（`repomd.xml.asc`）| **内嵌**签名（另存 `<base>.x-cmd-signed.rpm`）| **验包** + 验索引 |
| **pacman** | 签（`<db>.sig`）| **分离**签名（`<包名>.sig`，包本身不改名）| **验包** + 验 db |
| **conda** | 不签（协议没有这概念，TTDY）| —— | 只验索引 |

**当前的一个缺口**：apk 的包带的是 abuild 的**临时钥匙**（工厂造的时候没有我们的
钥匙）⇒ 那是白签 ⇒ 要换成我们的正式钥匙。

## 为什么 rpm / pacman 的包签名是硬要求

- **rpm**：`gpgcheck=1` 时，dnf 遇到**没签名**的包会打印
  `skipped OpenPGP checks` 然后**照装不误** —— 看着绿，其实包没验过。
  （生产上曾经就是这样：包没签，warning 一打就过了。）
- **pacman**：`SigLevel = Required` 会去取 `<包名>.sig`；取不到就**直接不装**。
  文档里让人写 `Optional TrustAll` 那是把问题藏起来，不是解决。

## 钥匙在哪

私钥**只在有钥匙的仓的 CI 里**，一把一个仓（不共用）：

| 仓 | 钥匙 | secret 名 |
|---|---|---|
| `x-cmd/deb` | GPG（armored）| `X_CMD_SIGN_KEY` |
| `x-cmd/rpm` | GPG（armored）| `X_CMD_SIGN_KEY` |
| `x-cmd/pacman` | GPG（armored）| `X_CMD_SIGN_KEY` |
| `x-cmd/apk` | 裸 RSA（PEM）| `X_CMD_APK_SIGN_KEY` |

**钥匙搬不动**（GitHub 的 secret 读不出来）⇒ **签名的动作必须发生在有钥匙的仓**。

⇒ 所以：**签好的包放在生态仓自己的 release**，不放回工厂的 release。
（放回去要跨 org 写权限，而且工厂 manifest 里记的 sha256 会与签过后的字节对不上 ——
"唯一真相"就断了。）

## 免签名的三个仓

`brew` / `scoop` / `nix` 不进签名体系：它们的包本来就是下载脚本/配方，
由上游 release 的完整性保证。

## 两条禁令

仓库配置里出现下面任何一个，都当缺陷看 —— 它们让"签名坏了"这件事**测不出来**：

- `trusted=yes`（deb）
- `--allow-untrusted`（apk）
- `gpgcheck=0`（rpm）
- `SigLevel = Never`（pacman）

## 客户端侧该写什么

- deb：`deb [signed-by=/etc/apt/keyrings/x-cmd-archive-keyring.asc] …` + 先装公钥
- rpm：`gpgcheck=1` + `repo_gpgcheck=1` + `gpgkey=file://…` + 先 `rpm --import`
- apk：公钥放 `/etc/apk/keys/`（索引已签名 ⇒ 不需要 `--allow-untrusted`）
- pacman：`SigLevel = Required DatabaseRequired` + `pacman-key --add` + `--lsign-key`

**公钥的稳定地址**：`https://www.x-cmd.com/<eco>/keys/…`（worker 服务）。
