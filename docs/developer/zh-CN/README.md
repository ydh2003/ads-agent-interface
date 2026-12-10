# ADS Bridge Lite 开发者文档

本目录面向维护源码、扩展 backend、修改 CLI 或执行真实 ADS 资格验证的开发者。

用户接口的权威定义使用英文，位于：

- [`../../../README.md`](../../../README.md)
- [`../../AGENT_USAGE.md`](../../AGENT_USAGE.md)
- [`../../JOB_CONTRACT.md`](../../JOB_CONTRACT.md)
- [`../../COMPATIBILITY.md`](../../COMPATIBILITY.md)
- [`../../QUALIFICATION.md`](../../QUALIFICATION.md)

中文开发文档解释内部设计和维护方法，但不重新定义 CLI 参数、退出码和结果协议。

## 阅读顺序

1. [`DESIGN_RATIONALE.md`](DESIGN_RATIONALE.md)：为什么需要 Bridge，以及为何采用短生命周期 CLI。
2. [`ARCHITECTURE.md`](ARCHITECTURE.md)：模块职责、数据流和冻结边界。
3. [`DEVELOPMENT.md`](DEVELOPMENT.md)：日常开发、修改分类和文档同步规则。
4. [`TESTING_AND_QUALIFICATION.md`](TESTING_AND_QUALIFICATION.md)：本地测试与真实 ADS 资格验证。
5. [`RELEASE_PROCESS.md`](RELEASE_PROCESS.md)：源码发布、Git commit 和 tag 流程。

## 开发原则

- ADS 必须由用户预先启动；Bridge 不隐式启动或关闭 ADS。
- transport 只负责一条完整 raw AEL job，不解释 schematic 语义。
- 未知 ADS/GEMX binary 必须 fail closed。
- DONE 只是 transport 证据，不能替代 nonce/STATUS/END。
- 每个 job 前后必须复核 ADS identity。
- 不为了“通用性”提前增加常驻服务、并发、RPC、DSL 或自动 ABI 猜测。
- 任何公共行为修改必须同步测试和英文用户文档。
