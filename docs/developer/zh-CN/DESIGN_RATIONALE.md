# 设计背景与架构选择

## 项目实际解决的问题

ADS 已经能够在进程内部通过 AEL 完成 workspace、schematic 和仿真操作。Bridge 不负责重新发明这些
能力。它解决的是：外部自动化如何把一条完整、可审计的 AEL 任务送入用户已经运行的正确 ADS
会话，并得到可验证的结果。

英文技术说明见 [`../../TECHNICAL_RATIONALE.md`](../../TECHNICAL_RATIONALE.md)。

## 为什么不能把 ADS 当作普通 CLI

现有 ADS GUI 会话包含当前 workspace、design context、AEL 全局状态、display、license 和打开的
设计数据。另启一个 ADS 进程不能证明它拥有相同状态，还可能产生 license、锁和结果归属问题。

把 AEL 文件写到磁盘也不会自动执行；必须在目标 ADS 进程内部执行 `load(job.ael)`。

## 为什么不使用 GUI 点击作为主通道

GUI 自动化依赖窗口焦点、坐标、分辨率、modal dialog 和菜单版本，难以稳定重放，也难以用日志
证明某条操作真正发生。因此它不适合作为 unattended job transport。

## 旧架构经验

早期版本研究过：

```text
resident server
Helper / Controller
callback
DATA / ERROR return channels
multi-channel protocol
```

这些路线增加了 registration、discoverability、endpoint ownership、loader、cleanup 和兼容性问题。
多个资格轮次证明，send return 或 DONE echo 很容易被扩大解释为业务成功，而 helper callback 的
身份和返回链又难以稳定归属。

这些研究只能得出工程结论：旧实现不适合作为当前生产路线；不能据此声称所有 Helper/GEMX
registration 理论上都不可能。

## v1 的最小闭环

独立 Demo 已证明的最小闭环为：

```text
完整 AEL 文件
  -> SHA-256 验证
  -> 一条 load("job.ael")
  -> GEMX DONE + command echo
  -> result.txt
  -> current nonce + one STATUS + matching END
  -> ADS identity unchanged
```

因此 v1 采用短生命周期、一次一条、串行 CLI。调用者拥有 AEL job 和设计语义；Bridge 只拥有
安全传输、结果协议检查和进程身份保护。

## 何时允许增加复杂度

只有在当前用户可观察验收标准被真实 blocker 阻止，并且没有更简单方案时，才增加组件或抽象。

以下需求不应默认加入 v1：

- 常驻服务；
- 自动重连；
- 并发 job；
- 通用 schematic DSL；
- 动作 allowlist；
- 跨 ADS 版本自动猜测；
- 自动处理未知 GUI modal。

支持新 ADS build 时，应增加独立、已资格验证的 backend，而不是放宽旧 backend 的 hash 和 ABI。
