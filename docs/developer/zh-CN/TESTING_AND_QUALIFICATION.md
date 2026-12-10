# 测试与资格验证

## 三种证据不能混用

```text
Unit Test
  synthetic procfs、fake files、fake transport

Local Smoke Test
  Python syntax、CLI parser、source install

Remote Qualification
  真实 Linux、真实 ADS、真实 GEMX、真实 AEL result
```

本地测试通过不能替代真实 ADS qualification；历史 Demo 通过也不能替代迁移后 commit 的资格验证。

## 本地测试

```bash
export PYTHONPATH="$PWD/src"
python3 -m unittest discover -s tests -v
python3 -m ads_bridge_lite --help
```

测试必须：

- 使用临时目录；
- 不依赖执行顺序；
- 不连接真实 ADS；
- 不修改源码目录；
- 不使用真实用户 PID、路径或 library；
- 在干净 checkout 首次执行即可通过。

## Python 兼容性

语法兼容不等于动态兼容。每个宣称支持的 Python 版本至少运行：

```text
syntax parse
full unit suite
CLI help
source installation or PYTHONPATH mode
```

服务器目标版本还必须完成真实 GEMX qualification。

## 待执行的交付验收计划

英文 [`../../QUALIFICATION.md`](../../QUALIFICATION.md) 保存面向用户的真实状态和验收计划。
当前计划包含两个彼此独立的阶段：

1. 从开发目录之外取得精确候选 commit/tag，优先用 `PYTHONPATH=src` 在干净目录验收文件、
   测试、CLI、链接和隐私扫描；pip 虚拟环境安装只作为可选路径单独验证。
2. 将同一候选版本放到真实 ADS Linux 服务器，先做只读 inspect，再分别完成最小 run-job
   和 simulation lifecycle qualification，并保存原始证据。

这两项当前均为待执行计划。未取得证据前不得把计划内容写成 PASS。

## V1-Q1：最小 run-job 资格验证

真实执行前完成只读预检并冻结本轮 bundle/manifest。行为门：

```text
Q0 exact existing ADS identity
Q1 source bundle and SHA-256 manifest
Q2 loader self re-exec
Q3 one load(job.ael) accepted
Q4 GEMX type-8 DONE and exact echo
Q5 current nonce + one STATUS + matching END
Q6 ADS identity unchanged
Q7 no ADS start/stop/restart/kill
```

Q0–Q7 全部通过后停止。不要在同一轮继续加入仿真，以保持因果归属清晰。

## V1-S1：simulation lifecycle 资格验证

仅在 Q1 通过后执行：

```text
simulator baseline
launch job
one exact new hpeesofsim
fresh stable dataset
required log markers
official dsdump
de_release_simulator() job
exact simulator exit
```

不得用 kill/pkill 代替官方 release。

## 资格结论

- `PASS`：所有行为门和完整性证据直接成立。
- `FAIL`：目标行为明确未成立或安全边界被违反。
- `UNKNOWN`：证据不足，不能把 transport 或摘要扩大解释为成功。

结果写入英文 [`../../QUALIFICATION.md`](../../QUALIFICATION.md)，因为资格状态属于用户可见的
兼容性声明。
