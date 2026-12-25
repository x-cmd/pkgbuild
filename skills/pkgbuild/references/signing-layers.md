# 签名分层：谁验哪一层

> 全部是**实测**结论（干净容器里用真客户端装的），不是照抄别的生态。

## 结论表

| 生态 | 客户端验的 | 只签 metadata 行不行 | 要签什么 |
|---|---|---|---|
| **deb** | 索引（`InRelease` / `Release.gpg`）| ✅ 行 | 索引。包可以不带签名 |
| **apk** | v3 索引（`apk adbsign`）| ✅ 行 | 索引。包要**有**签名段（格式要求），但不要求是我们的钥匙 |
| **rpm** | **包**（`gpgcheck=1`）| ❌ 不行 | **包 + repomd** |
| **pacman** | **包 + db**（`SigLevel=Required`）| ❌ 不行 | **包（`<名>.sig`）+ db** |
| **conda** | 不验（TTDY 信任模型）| —— | 这个生态没有"真验签" |

## 为什么 rpm / pacman 必须签包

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
