# 事实的格式（metadata contract）

## 两份契约

| 文件 | 谁写 | 内容 |
|---|---|---|
| `x-cmd-pkgbuild/<pkg>` 的 `artifacts.json` | **工厂的 build 流程** | 这一版造了什么 |
| `x-cmd/pkgbuild/metadata/packages.json` | **本仓的扫描器** | 所有包的所有版本，汇总 |

工厂那份是**一手**，本仓那份是**汇总**。生态仓只消费汇总那份。

## artifacts.json（工厂写）

```json
{
  "name": "spinip",
  "version": "0.5.0",
  "generated_at": "2026-12-25T03:09:39Z",
  "assets": [
    {
      "file": "spinip_0.5.0_amd64.deb",
      "format": "deb",
      "arch": "amd64",
      "tree": "linux.x64.any",
      "sha256": "…",
      "size": 1292,
      "download": "https://github.com/x-cmd-pkgbuild/spinip/releases/download/spinip-0.5.0/spinip_0.5.0_amd64.deb"
    },
    { "file": "spinip-0.5.0-1.x86_64.rpm", "format": "rpm", "arch": "x86_64", "…": "…" }
  ]
}
```

字段说明：

| 字段 | 必填 | 意思 |
|---|---|---|
| `file` | ✅ | release 里的资产名（**协议无关**）|
| `format` | ✅ | `deb` / `rpm` / `apk` / `conda` / `pacman` |
| `arch` | ✅ | 该生态的架构名（`amd64` / `x86_64` / `aarch64` / `all` / `noarch`）|
| `tree` | | x-cmd 的平台标识（`linux.x64.any`）—— 工厂内部用，生态仓一般用不上 |
| `sha256` | ✅ | 资产的校验和 |
| `size` | | 字节数 |
| `download` | ✅ | 完整下载地址 |

**`format` 与 `arch` 必须是生态自己的叫法** —— `deb` 说 `amd64`，`rpm` 与 `apk`
说 `x86_64`/`aarch64`，`conda` 用 subdir（`linux-64`）。同一份产物在不同生态里
叫法不同，这就是"事实与推导分开"的由来。

## metadata/packages.json（本仓写）

```json
{
  "schema": 1,
  "generated_at": "2026-12-25T12:00:00Z",
  "packages": {
    "spinip": {
      "build_repo": "x-cmd-pkgbuild/spinip",
      "description": "…",
      "releases": [
        {
          "version": "0.5.0",
          "tag": "spinip-0.5.0",
          "published_at": "2026-12-25T03:09:39Z",
          "assets": [ { "…": "同上，但 download 指向 release 资产" } ]
        }
      ]
    }
  }
}
```

## 消费方怎么用

生态仓的 workflow 大致是：

```sh
# 1. 取事实
curl -fsSL https://raw.githubusercontent.com/x-cmd/pkgbuild/main/metadata/packages.json -o /tmp/facts.json

# 2. 挑出属于自己格式的条目（jq / python 都行）
#    例：jq '.packages[].releases[].assets[] | select(.format=="rpm")'

# 3. 逐条：取包 → 核 sha256 → 签 → 建索引 → 收录 → commit
```

**要点**：workflow 里**不许出现具体的包名**。包名由事实决定 ——
这样加一个包，生态仓一行都不用改。

## 演进

- `schema` 字段随不兼容的改动加一。
- 字段只增不改语义；要改语义就加新字段 + 保留旧字段一个版本。
- 事实里**不放**协议路径、签名信息、索引内容 —— 那些是各生态仓的推导，
  放进来就变成"一处推导、多处抄"。
