# Tasks: 三世界Gemini交接

## Phase 1 Setup
- [x] T001 核对项目门禁、根规则和当前修改，建立 specs/004-gemini-three-world-handoff/spec.md。
## Phase 2 Foundation
- [x] T002 从官方CLI采集 docs/gemini-handoff/reference/ 的帮助、指南和实时合同。
## Phase 3 US1 当前成果接续
- [x] T003 [US1] 核对证据并编写 docs/gemini-handoff/worlds/mexico.md。
- [x] T004 [US1] 核对POI、几何与室内，编写 docs/gemini-handoff/worlds/taiwan.md。
- [x] T005 [US1] 核对六店、任务与烘焙，编写 docs/gemini-handoff/worlds/middle-east.md。
## Phase 4 US2 接口和上传
- [x] T006 [US2] 编写 docs/gemini-handoff/INTERFACES.md 与 FILE-FORMATS.md。
- [x] T007 [US2] 编写 docs/gemini-handoff/CLOUD-STORAGE.md 并区分未验证状态。
## Phase 5 US3 三窗口
- [x] T008 [US3] 编写 .agents/skills/three-world-handoff/SKILL.md 和三份完整提示词。
- [x] T009 [US3] 生成 docs/gemini-handoff/*.code-workspace 和逐文件清单。
- [x] T010 [US3] 检查并打开三个窗口，记录 docs/gemini-handoff/window-launch.json。
## Final Validation
- [x] T011 验证技能、引用、合同、格式、ZIP和摘要，写入 docs/gemini-handoff/VALIDATION.md。

依赖：T001→T002→T003至T007→T008→T009→T010→T011。US1三个文档可独立研究，US2格式和云归档可独立编写；三个窗口写入范围不交叉。实现策略：先交接事实，再格式与技能，最后窗口和完整检查。世界后续开发另按各窗口STATUS.md执行，不在此任务中虚构完成。

## 三窗口自动启动与云端存储接续（2026-11-18）
- [x] T012 将项目改名为造世界建模，保留旧路径兼容链接，避免已有脚本失效。
- [x] T013 将三个工作区缩减为单独lane，新增造世界建模.command与启动命令目录。
- [x] T014 新增重复任务锁、2MiB日志上限、5GiB重型任务与三任务启动空间门禁。
- [ ] T015 接通Google Drive，验证上传、恢复、摘要及工程依赖后释放本地历史副本。
- [ ] T016 磁盘门禁通过后，实际自动启动三个Gemini开发任务并核对响应。
