# Feature Specification: 造世界代码构建 MCP

**Created**: 2026-10-15
**Status**: Accepted for implementation
**Input**: 验证既有路线，封装完整结构，让代码可以构建并通过 MCP 操作。

## User Scenarios & Testing

### User Story 1 - 代码构建 (Priority: P1)
用户提供已有场景和结构化配方，得到独立构建产物及校验报告。
**Independent Test**: 在临时目录构建，源场景 hash 不变；产物可回读。
**Acceptance Scenarios**:
1. Given 有效模板和已注册资产，When 构建，Then 输出场景及来源 hash。
2. Given 越界坐标或缺失身份，When 构建，Then 拒绝且不写源文件。

### User Story 2 - MCP 操作 (Priority: P1)
客户端可以发现工具、查询项目、校验资产、构建和预演应用。
**Independent Test**: 真实子进程协议握手及工具调用。
**Acceptance Scenarios**:
1. Given 已安装包，When 客户端连接，Then 工具含输入输出约束。
2. Given 编辑器关闭且来源未变，When 应用，Then 备份后写入；否则拒绝。

### User Story 3 - 编辑器上传适配 (Priority: P2)
在官方登录态中执行注册和上传，并独立查询处理结果。
**Independent Test**: 只读连接真实编辑器；模拟服务验证调用顺序及失败分支。
**Acceptance Scenarios**:
1. Given 打开的项目不匹配，When 上传或导入，Then 在变更前拒绝。
2. Given 上传返回成功，When 返回结果，Then 只标记受理，后续查询核验版本和处理状态。

### Edge Cases
隐藏窗口、场景初始化中、来源并发变化、重复构建、负地形条目 ID、空 manifest、一次性 payload、未知上传结果、损坏 GLB、未知 ZIP 条目。

## Requirements
- **FR-001**: 提供可安装包及客户端配置例子。
- **FR-002**: 构建和应用分离，默认预演；记录来源与产物摘要。
- **FR-003**: 不覆盖未知场景条目和无关节点；应用前备份并拒绝编辑器运行中写入。
- **FR-004**: 使用明确的地形大小、高度比例与角落映射，不复用旧 512m 原点假设。
- **FR-005**: 工具不提供任意 shell 或任意 JavaScript 执行入口。
- **FR-006**: 注册和上传使用官方编辑器服务；不记录凭据和签名 URL。
- **FR-008**: 为官方本地运行提供受限的 start / stop / status 工具，依据真实运行状态判定成功。
- **FR-007**: 报告区分自动化测试、真实连接、真实外部变更及 UI 验证。

### Key Entities
配方、资产身份、构建清单、应用备份、上传版本、验证记录。

## Success Criteria
- **SC-001**: 客户端可发现全部工具并完成一次隔离构建。
- **SC-002**: 无效配方、来源变化与编辑器运行中的写入全部拒绝。
- **SC-003**: 可在新环境安装构建包，无需从仓库导入脚本。
- **SC-004**: 未进行的云端/UI 检查明确标记待验证。

## Assumptions
复用官方项目为模板；不新建世界、不自动提交审核或上线；本轮外部变更先保留为可调用能力，验证使用只读真实连接及隔离副本。

## US4: Kimi 接入与自建脚本验证（2026-10-20）
用户明确本轮核心是 Kimi 跑不通的原因，以及 MCP 是否支持自建脚本。验收：从本项目 Kimi 配置与会话证据定位接入缺口；提供无需 LLM 的安装包内脚本客户端；真实 stdio 执行、引用上步结果、断言与失败即停；真实编辑器只读验证。Kimi 模型自主完成、修改后的场景载入、官方技能调度分别验收，不由协议测试替代。
