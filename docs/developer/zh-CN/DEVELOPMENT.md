# 开发流程

## 环境

项目运行时代码只使用 Python 标准库。Windows 可以进行源码编辑、语法检查和 synthetic tests；
真实 ADS/GEMX 执行只支持已资格验证的 Linux ADS 主机。

服务器首选直接从源码运行。这种方式不需要 pip、联网或第三方运行时依赖：

```bash
export PYTHONPATH="$PWD/src"
python3 -m ads_bridge_lite --help
```

如果开发机或服务器已经具备合适的 pip、setuptools 和 wheel，可以选择在虚拟环境中安装，
仅用于获得较短的 `ads-bridge-lite` 命令：

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e . --no-build-isolation
```

pip 方式不是运行前提，也不能替代直接源码模式的兼容性验证。

## 日常修改顺序

1. 明确修改属于内部重构、公共行为、兼容性还是 backend ABI。
2. 先补充或修改对应测试。
3. 实现最小变化，不提前增加抽象。
4. 运行全部本地测试和 CLI smoke test。
5. 更新对应英文用户文档。
6. 如果涉及架构原因或维护方式，再更新中文开发文档。
7. 检查个人路径、日志和凭据没有进入 Git。

## 文档同步矩阵

| 修改内容 | 必须同步更新 |
|---|---|
| CLI 命令、参数、stdout 或退出码 | `README.md`、`docs/AGENT_USAGE.md`、CLI 测试 |
| AEL 返回协议 | `docs/JOB_CONTRACT.md`、result 测试 |
| Python/OS/ADS 支持范围 | `docs/COMPATIBILITY.md` |
| GEMX backend 或 library hash | compatibility、qualification、backend 测试、架构说明 |
| 仿真生命周期 | agent usage、simulation 测试 |
| 安全边界 | README、technical rationale、开发者架构文档 |
| 仅内部重构 | 测试；模块职责变化时更新 `ARCHITECTURE.md` |

英文用户文档是公共契约的唯一权威来源。中文文档解释实现和原因，不复制完整接口表。

## 新增 CLI 命令

- 命令必须有单一、明确职责。
- 默认不得启动、停止或 kill ADS。
- 所有阻塞外部调用必须有明确 timeout 策略。
- 输出字段必须稳定、英文、便于脚本解析。
- 必须增加 parser 和行为测试。

## 新增 ADS backend

1. 记录精确 ADS release、平台、architecture 和 library SHA-256。
2. 静态确认 symbols、参数形状、message layout 和 ownership。
3. 新建 backend 文件，不修改旧 backend 接受未知 hash。
4. 先做只读 inspect 和 attach qualification。
5. 再执行一个最小完整 AEL job。
6. 保存 raw evidence 和 ADS identity before/after。
7. 通过后更新 `COMPATIBILITY.md` 和 `QUALIFICATION.md`。

## 禁止提交的内容

```text
.env
.venv
.private
scratch
output
logs
.test-work
个人用户名和 home 路径
SSH key、token、密码、license server
真实运行临时 PID/portmapper 报告
未筛选的历史探针和 owner 材料
```
