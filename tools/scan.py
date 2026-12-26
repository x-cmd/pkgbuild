#!/usr/bin/env python3
"""扫描 x-cmd-pkgbuild org 下的每个包仓，汇总成一份事实。

产出：metadata/packages.json（谁造了什么包、什么格式、什么架构、校验和、在哪）

用法：
    tools/scan.py              # 扫一遍，写出 metadata/packages.json
    tools/scan.py --check      # 只比对，不写（CI 用：事实与实际对不上就红）
    tools/scan.py --org x-cmd-pkgbuild

事实优先取工厂自己写的 `artifacts.json`（工厂最清楚自己造了什么）；
没有就按资产名反推，并在条目上标 `"inferred": true` ——
反推猜错一次就是一次 404，所以标出来，让人知道哪些条目不可信。
"""

import argparse
import json
import os
import pathlib
import re
import subprocess
import sys

SCHEMA = 1

# 按资产名反推格式与架构（只在工厂没给 artifacts.json 时用）
SUFFIX_FORMAT = [
    (".deb", "deb"),
    (".rpm", "rpm"),
    (".apk", "apk"),
    (".conda", "conda"),
    (".pkg.tar.zst", "pacman"),
]

ARCH_PATTERNS = [
    (re.compile(r"_([a-z0-9_]+)\.deb$"), None),
    (re.compile(r"[.-]([a-z0-9_]+)\.rpm$"), None),
    (re.compile(r"-r0-([a-z0-9_]+)\.apk$"), None),
    (re.compile(r"-([a-z0-9_]+)\.pkg\.tar\.zst$"), None),
]

CONDA_SUBDIRS = ("linux-64", "linux-aarch64", "osx-64", "osx-arm64", "win-64", "win-arm64", "noarch")


def gh(args):
    """跑 gh 并拿 stdout。"""
    out = subprocess.run(["gh"] + args, capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip() or "gh 失败")
    return out.stdout


def guess(fn):
    """从文件名猜 (format, arch)。猜不到就是 (None, None)。"""
    fmt = None
    for suffix, f in SUFFIX_FORMAT:
        if fn.endswith(suffix):
            fmt = f
            break
    if fmt is None:
        return None, None
    if fmt == "conda":
        sub = next((s for s in CONDA_SUBDIRS if fn.startswith(s + "-")), None)
        return fmt, sub
    for pat, _ in ARCH_PATTERNS:
        m = pat.search(fn)
        if m:
            return fmt, m.group(1)
    return fmt, None


def scan_repo(repo, org):
    """扫一个包仓：release + 资产。返回 {name: {...}} 或 None。"""
    try:
        releases = json.loads(gh(["api", f"repos/{org}/{repo}/releases?per_page=50"]))
    except RuntimeError as e:
        print(f"  ! {repo}: {e}", file=sys.stderr)
        return None
    if not releases:
        return None

    name = repo
    out = {"build_repo": f"{org}/{repo}", "releases": []}

    for rel in releases:
        if rel.get("draft"):
            continue
        tag = rel.get("tag_name", "")
        version = tag.split("-")[-1] if "-" in tag else tag
        assets = []
        artifacts_json = []
        for a in rel.get("assets", []):
            fn = a["name"]
            if fn == "artifacts.json":
                artifacts_json.append({"url": a["url"]})
                continue
            # 签好的那份（<base>.x-cmd-signed.<ext>）是**推导出来的**产物，
            # 不是工厂造的 ⇒ 不进事实（否则会被再签一遍）
            if ".x-cmd-signed" in fn:
                continue
            fmt, arch = guess(fn)
            # 认不出来的**也留着**（xpkg 的 .so / .node / .duckdb_extension 认不出）
            # ⇒ 格式与架构由工厂自己的 artifacts.json 说（merge 那一步补上）
            assets.append({
                "file": fn,
                "format": fmt,
                "arch": arch,
                "sha256": None,          # 工厂的 artifacts.json 有真值；这里没有就留空
                "size": a.get("size"),
                "download": a["browser_download_url"],
                "inferred": True,
            })
        if not assets:
            continue
        out["releases"].append({
            "version": version,
            "tag": tag,
            "published_at": rel.get("published_at"),
            "assets": assets,
            "_assets_json": artifacts_json,
        })

    if not out["releases"]:
        return None
    out["releases"].sort(key=lambda r: r["published_at"] or "", reverse=True)
    return {name: out}


def merge_artifacts(facts, org):
    """用工厂自己的 artifacts.json 覆盖反推的结果（sha256 与格式架构以它为准）。"""
    for name, pkg in facts.items():
        for rel in pkg["releases"]:
            doc = None
            # 优先：release 里的 artifacts.json 资产（build 的产物，与版本一起走）
            for a in rel.get("_assets_json", []):
                try:
                    # 资产的内容要 octet-stream 头，否则拿回来的是资产的元信息
                    raw = subprocess.run(
                        ["gh", "api", a["url"], "-H", "Accept: application/octet-stream"],
                        capture_output=True, check=True).stdout
                    doc = json.loads(raw)
                except Exception as e:
                    print(f"  ! {name}: artifacts.json 读不出来（{e}）", file=sys.stderr)
            if doc is None:
                # 兜底：仓根的 artifacts.json
                try:
                    raw = gh(["api", f"repos/{org}/{name}/contents/artifacts.json"])
                    doc = json.loads(__import__("base64").b64decode(raw["content"]))
                except Exception:
                    doc = None
            if doc is None:
                continue
            by_file = {a["file"]: a for a in doc.get("assets", [])}
            for a in rel["assets"]:
                src = by_file.get(a["file"])
                if not src:
                    continue
                # 格式/架构/来源取自 artifacts.json（工厂自己写的）
                # **哈希以 release 里的为准**（客户端核对的就是那个文件）
                # ⇒ artifacts.json 记的是**没签的**构建产物，两者不同（签名改了字节）
                a["format"] = src.get("format", a["format"])
                a["arch"] = src.get("arch", a["arch"])
                a["tree"] = src.get("tree")
                a["inferred"] = False
    return facts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--org", default="x-cmd-pkgbuild")
    ap.add_argument("--out", default=None, help="输出文件（默认 metadata/packages.json）")
    ap.add_argument("--check", action="store_true", help="只比对，不写")
    args = ap.parse_args()

    here = pathlib.Path(__file__).resolve().parent
    root = here.parent
    out = pathlib.Path(args.out) if args.out else root / "metadata" / "packages.json"

    repos = json.loads(gh(["api", f"orgs/{args.org}/repos?per_page=100"]))
    names = sorted(r["name"] for r in repos)
    print(f"扫 {args.org}：{len(names)} 个仓")

    facts = {}
    for name in names:
        scanned = scan_repo(name, args.org)
        if scanned:
            facts.update(scanned)
            print(f"  {name}: {len(scanned[name]['releases'])} 个 release")
    facts = merge_artifacts(facts, args.org)

    # 事实里的 sha256 = **release 里那个文件**的哈希（客户端核对的就是它）
    # ⇒ 下载算一遍（artifacts.json 记的是没签的构建产物，签名改了字节）
    import hashlib
    import urllib.request
    for pkg, p in facts.items():          # facts 就是「包名 → 信息」这一层
        for rel in p.get("releases", []):
            for a in rel.get("assets", []):
                if a.get("sha256"):
                    continue
                url = a.get("download")
                if not url:
                    continue
                try:
                    with urllib.request.urlopen(url, timeout=300) as r:
                        h = hashlib.sha256()
                        for chunk in iter(lambda: r.read(1 << 20), b""):
                            h.update(chunk)
                    a["sha256"] = h.hexdigest()
                except Exception as e:
                    print(f"  ! 算不出 {pkg}/{a['file']} 的哈希：{e}", file=sys.stderr)

    # 与**上一版事实**比（metadata/ 是进仓的 ⇒ git 里有历史）
    # ⇒ 标出哪些资产的 sha256 变了；并给每个版本算一个**指纹**
    #    （指纹 = 该版本全部资产 sha256 排序后的哈希 ⇒ 内容寻址）
    old_doc = {}
    if out.exists():
        try:
            old_doc = json.loads(out.read_text())
        except Exception:
            old_doc = {}
    old_assets = {}
    for p_ in old_doc.get("packages", {}).values():
        for rel_ in p_.get("releases", []):
            for a_ in rel_.get("assets", []):
                old_assets[(rel_.get("version"), a_["file"])] = a_.get("sha256")
    for pkg, p_ in facts.items():
        for rel_ in p_.get("releases", []):
            ver = rel_.get("version")
            for a_ in rel_.get("assets", []):
                was = old_assets.get((ver, a_["file"]))
                a_["changed"] = bool(was and was != a_.get("sha256"))
            fp = hashlib.sha256(
                "\n".join(sorted(f"{a_['file']} {a_['sha256']}" for a_ in rel_["assets"]))
                .encode()).hexdigest()
            rel_["fingerprint"] = fp
            rel_["changed"] = any(a_.get("changed") for a_ in rel_["assets"]) or not old_doc

    # 合并之后**认不出格式的丢掉**（索引文件、.sig、旧 xpkg 的 tarball …）
    # ⇒ 事实里只有"能拿来干活的资产"
    for pkg, p_ in facts.items():
        for rel_ in p_.get("releases", []):
            rel_["assets"] = [a_ for a_ in rel_["assets"] if a_.get("format")]

    doc = {
        "schema": SCHEMA,
        "generated_at": subprocess.run(["date", "-u", "+%Y-%m-%dT%H:%M:%SZ"],
                                       capture_output=True, text=True).stdout.strip(),
        "packages": dict(sorted(facts.items())),
    }
    text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"

    if args.check:
        cur = out.read_text() if out.exists() else ""
        if cur == text:
            print("事实是最新的")
            return 0
        print("事实与实际对不上（重新跑 tools/scan.py）", file=sys.stderr)
        return 1

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    print(f"写出 {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
