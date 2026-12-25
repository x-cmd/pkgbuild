# 生态仓的 agent 手册

> 新来的 agent / 人 从这里开始。

## 先读这三份

1. `skills/<eco>/SKILL.md` —— 这个生态的规矩（验签、协议路径、收录流程）
2. [x-cmd/pkgbuild 的 skill](https://github.com/x-cmd/pkgbuild/blob/main/skills/pkgbuild/SKILL.md) —— 体系全景
3. `README.md` —— 这个仓的目录与状态

## 四条硬规矩

1. **不造包。** 包由 `x-cmd-pkgbuild/<pkg>` 造；本仓只取、只签、只索引。
2. **workflow 里不写包名。** 包名来自 `x-cmd/pkgbuild` 的事实。
3. **生成物必须进仓。** 索引、映射表写完就 commit —— 少这一步客户端拿到旧的。
4. **覆盖目录前先删。** `cp -r 源 目标` 在目标已存在时会把源放进目标里。

## 私钥

只在 CI（仓库级 secret）里。本机不落盘。若在 `~/keys/…` 看到私钥文件 —— 那是警报。

## 交收清单（改了之后）

- [ ] 干净容器里装一次，跑一次，断言输出
- [ ] 索引、映射表都 commit 了
- [ ] `git diff` 干净，只提交自己的文件
