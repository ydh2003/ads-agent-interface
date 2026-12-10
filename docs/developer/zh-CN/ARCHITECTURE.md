# 架构与模块职责

## 顶层数据流

```text
Caller
  -> 生成完整 raw AEL job
  -> 上传固定 runtime 目录并核对 SHA-256
  -> ads-bridge-lite run-job
       -> Session Guard
       -> Loader Re-exec
       -> ADS-version Backend
       -> GEMX DONE
       -> Result Contract
       -> Session Revalidation
  -> Caller 解释业务结果
```

## 模块

### `cli.py`

负责参数解析、命令入口、stdout/stderr 和退出码，并在 `run-job` 前根据目标 ADS 的 loader path
重新执行短生命周期 Python 进程。

公共命令及退出码以英文 [`../../AGENT_USAGE.md`](../../AGENT_USAGE.md) 为准。

### `session.py`

从 procfs 发现指定用户唯一 `hpeesofde`，冻结：

```text
PID
start ticks
cwd
portmapper
mapped GEMX library
library SHA-256
loader path
```

`stable_tuple()` 是 job 前后 identity 比较的冻结边界。修改字段时必须增加 identity-change 测试。

### `backends/gemx_ads2020.py`

保存 ADS 2020 Update 2 的版本专属 ABI：library hash、symbols、message layout、offset 和 Route A
发送流程。未知 binary 必须拒绝。

公共代码不得从这里复制 ABI 常量到其他模块。支持新版本时新增 backend。

### `job.py`

负责 enable gate、runtime containment、job SHA-256、非阻塞串行锁、旧结果清空、transport 调用、
结果等待和前后 identity 验证。

它不解析 schematic 操作，也不建立动作 allowlist。

### `result.py`

只验证最小结果契约：current nonce、一个 `STATUS=OK|ERROR` 和 matching `END`，并保留原始字段。

权威协议见 [`../../JOB_CONTRACT.md`](../../JOB_CONTRACT.md)。

### `simulation.py`

负责 simulator baseline、exact PID/start ticks、fresh stable dataset、可选日志 marker、官方
`dsdump` 和 release 后 exact-exit verification。

它只观察进程，不向 ADS 或 simulator 发送 signal。

## 冻结公共边界

以下内容属于外部调用契约：

- CLI 命令名和参数位置；
- 退出码 0、10、2；
- stdout key-value 字段；
- raw result block；
- AEL nonce/STATUS/END；
- fixed runtime containment；
- fail-closed library hash；
- ADS identity 前后验证。

修改这些内容属于兼容性变化，必须同步英文文档、测试和版本号。

## 非公共实现细节

内部函数、类组织和测试 fixture 可以重构，只要冻结公共边界和安全行为保持不变。
