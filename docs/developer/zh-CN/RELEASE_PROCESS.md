# 源码发布流程

项目采用 Git 源码下载方式发布，不要求 wheel、PyPI 或自动发布流水线。

用户典型流程：

```bash
git clone <repository>
cd ads-bridge-lite
git checkout <release-tag>
export PYTHONPATH="$PWD/src"
python3 -m ads_bridge_lite --help
```

这是服务器首选流程，不需要 pip、联网或第三方运行时包。若服务器已有合适的构建工具，
可以选择虚拟环境安装：

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e . --no-build-isolation
```

pip 安装只提供较短的命令入口，不是发布或运行前提。

## 版本号

版本号在 `src/ads_bridge_lite/__init__.py` 定义，打包元数据从该文件读取。
更新提醒识别 `vX.Y.Z` 以及带 `aN`、`bN`、`rcN` 后缀的公开版本标签。

建议阶段：

```text
1.0.0aN  本地实现和早期资格验证
1.0.0bN  真实 ADS 基础资格已通过，继续验证边界
1.0.0    已达到声明的兼容和资格标准
```

## 发布前检查

1. `git status` 干净，或只包含本次计划修改。
2. `python3 -m ads_bridge_lite --version` 和候选标签使用同一版本号。
3. 全部单元测试通过。
4. CLI help 通过。
5. 个人信息和绝对开发路径扫描无匹配。
6. README Quick Start 与当前 CLI 一致。
7. compatibility 与 qualification 真实反映当前证据。
8. 如果 runtime/backend 改变，完成新的真实 ADS qualification。
9. 确认 LICENSE 仍符合发布意图。
10. 在开发 checkout 之外，从精确候选 commit/tag 完成干净目录验收。
11. 真实 ADS 资格验证状态与英文 `docs/QUALIFICATION.md` 的证据一致。

## Commit 和 tag

```bash
git add --all
git diff --cached --check
git commit -m "Release ADS Bridge Lite <version>"
git tag -a v<version> -m "ADS Bridge Lite v<version>"
```

tag 是该版本源码和文档的冻结快照，不需要复制 `versions/v1` 目录。
推送版本标签后，版本检查就能发现它。可在 GitHub Release 中记录修复项和验证范围。

## 修改已发布版本

已发布 tag 不应移动。发现问题后：

1. 在当前分支修复代码、测试和文档；
2. 增加 patch 或 prerelease 版本号；
3. 创建新的 commit 和 tag。

例如：

```text
v1.0.0a1
v1.0.0a2
v1.0.0b1
v1.0.0
v1.0.1
```

## 文档发布原则

- 用户可见文档使用英文。
- 开发者实现说明提供中文版本。
- 公共接口只在英文用户文档中定义一次。
- 每个 tag 自动保存当时对应的文档，不建立版本目录副本。
