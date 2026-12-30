# Implementation Plan: Gemini三世界接续包

**Branch**: 保留当前分支与已有修改 | **Date**: 2026-11-18 | **Spec**: [spec.md](spec.md)

## Summary
从现有Kimi产物和当前官方CLI重建三个作品的接续上下文，生成可检索接口、上传格式、项目技能与完整提示词，打开三个复用仓库的独立工作区。

## Technical Context
- Language/Version: Python 3标准库、Markdown、JSON、CSV；不安装新运行依赖。
- Primary Dependencies: douyin-world 1.0.104、VS Code现有CLI、已安装Antigravity扩展和agy。
- Storage: 小型文档、只读合同快照和小型ZIP；大型模型原位引用，不复制。
- Testing: 实际只读合同查询、技能结构验证、路径/JSON/哈希检查、工作区check和VS Code状态核验。
- Target Platform: 本机macOS/Apple Silicon；16GB内存，低剩余磁盘。
- Project Type: 已有游戏项目的交接文档与启动辅助脚本。
- Performance Goals: 不重跑渲染、不哈希全量数GB资产、不新增重型后台开发任务。
- Constraints: 只使用公开CLI/Scene SDK；无凭据导出；不发布、不收费生成；预览后等待反馈。
- Scope: 三世界、11个公开命令族、38个SDK方法、21种组件及文件类型清单。

## Constitution Check
- 用户可见真实性：交接完成与世界完成分别报告；未测试功能标待验证。
- 数据保全：保留已有dirty文件与工程，不删除或重写旧世界资料。
- 先证据后修改：只读核对实例、作者、回执后新增交接文件。
- 官方兼容：所有造世界状态通过公开CLI读，规格来自当前安装。
- 验收：文件与合同检查、CLI过程检查、窗口状态检查分别记录；本次不宣称游戏最终验收。
设计前后均无需要豁免的门禁。无extensions.yml，前后hooks不适用。

## Project Structure
- docs/gemini-handoff/：入口、工作流、接口、格式、云盘、各世界状态、原始快照与三个窗口。
- .agents/skills/three-world-handoff/：项目技能。
- tools/gemini_handoff/：只读采集、工作区准备、清单、验证和打开窗口。
- specs/004-gemini-three-world-handoff/：本次规格与验证任务。

Structure Decision: 三个窗口共享原仓库，角色写入范围互不重叠；不新建大副本或改全局个人偏好。
