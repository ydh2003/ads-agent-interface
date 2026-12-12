# ADS Agent Interface

**让 Agent 修改 Keysight ADS 原理图、重新仿真，再用结果数据说明电路发生了什么变化。** 通过 SSH 操作 Linux 上的 ADS。处理已保存的设计和网表时，无需先打开 GUI。

[English](README.md) · 简体中文　|　[快速开始](#快速开始) · [技能入口](skills/ads/SKILL.md) · [实机验证](docs/ADS_AGENT_WORKFLOW_VALIDATION.md) · [MIT](LICENSE)

![两端口参考阻抗均为 50 Ω。串联电阻从 50 Ω 增至 75 Ω 后，三个频点的 S21 幅值都从 0.667 降至 0.571。](docs/images/two-port.svg)

## 电阻改了，传输到底变了多少？

> `$ads` 在 TwoPort 副本上操作。先确认 Rseries 为 50 Ω，再改成 75 Ω。保存重开，在 1、1.5、2 GHz 比较修改前后的 S21。

在 ADS 2025 build 610 上，Agent 保存并重新打开了原理图，分别生成网表、求解并读取原生 `.ds`。三个频点的 **S21 都从 2/3 降至 4/7**。这个例子还可以手算核对：两个 50 Ω 端口之间串联 R Ω 电阻，`S21 = 100 / (100 + R)`。

| 自动化容易踩的坑 | 工具如何处理 |
|---|---|
| 复制了工作区，却仍指向原库 | 写入前核对物理库，外部库必须按实际路径显式授权。 |
| 执行前有人改了参数 | 成组修改前先核对全部旧值，执行后再读回。 |
| 把昨天的结果当成本次新解 | 新建求解目录，拒绝已有数据集，记录输入与输出摘要。 |
| 两条曲线看起来相似，频率点却不一致 | 核对坐标轴和已有端口信息，逐点比较复数，不静默插值。 |

## 快速开始

**使用 Agent：** 将整个 [skills/ads](skills/ads) 放入客户端技能目录，提供 SSH 别名、[私有 ADS 配置](skills/ads/references/profiles.md)和工作副本。原生流程无需安装旧版 GUI 桥接服务。

**使用命令行：** 在有授权的 Linux ADS 服务器上，从仓库根目录运行[两端口示例](skills/ads/assets/two-port.net)，无需 PDK。先替换配置路径；最后一条命令需要匹配的 ADS 2025 配套 Python。

```bash
source /path/to/ads-profile.sh
h="$PWD/skills/ads/scripts"
lab=$(mktemp -d)
python3 "$h/solve_netlist.py" doctor
python3 "$h/solve_netlist.py" --source "$PWD/skills/ads/assets" \
  --run-dir "$lab/base" --netlist two-port.net --expect-dataset two-port.net.ds
python3 "$h/solve_netlist.py" collect --run-dir "$lab/base"
"$ADS_PYTHON" "$h/dataset.py" "$lab/base/two-port.net.ds" \
  --block SP1.SP --vector 'S[2,1]'
```

预期读到 3 个实部约 **0.6667**、虚部为零的值。`doctor` 只探测工具，不检查许可。`--expect-dataset` 是对实际文件名的断言，不是输出重命名。只运行可信网表。

## 按任务选择入口

| 任务 | 使用方法 |
|---|---|
| 已有网表求解，或断线后检查记录 | [原生批处理与 dsdump](skills/ads/references/batch.md) · 已验证 2017.01、2020 Update 2、2025 |
| 无界面修改原理图、比较数据 | [官方 Python](skills/ads/references/python.md#run-without-an-x11-server) · [预览、写入与比较](skills/ads/references/operations.md) |
| 操作指定的 GUI 实例 | [2025 插件](skills/ads/references/python.md) · [2017 Relay](skills/ads/references/ads2017-workspace.md) · [2020 直接 AEL](skills/ads/references/legacy-ael.md) |
| 准备电磁网络 | 配套 [HFSS Agent Skill](https://github.com/ydh2003/hfss-agent-skill) 可定向求解并核验 Touchstone 文件 |

**ADS Bridge Lite 1.0.0a2** · GUI 路线依赖具体构建与额外安装。旧版需保留整个仓库，参阅[桥接指南](docs/AGENT_USAGE.md)。观察到 GUI 任务结束不代表求解成功。版本检查默认关闭。

[兼容性](docs/COMPATIBILITY.md) · [验证边界](docs/QUALIFICATION.md) · [任务约定](docs/JOB_CONTRACT.md) · [中文开发文档](docs/developer/zh-CN/README.md)

离线测试：`PYTHONPATH=src python3 -B -m unittest discover -s tests`。

## 本地候选：旧版回归与多维数据

在 2017.01 `470.update0.2` 重验了串联电阻和四端口工作区，两者改变的参数不同。[操作说明](skills/ads/references/operations.md)包含两套独立数值检查、物理库写路径保护和 `dsdump` 摘要绑定。ADS 2025 build 610 使用 `dataset.py --grid` 保留多维坐标。此版本为源码候选，未发布新包。复制完整 Skill 并保留旧目录以便回退。
