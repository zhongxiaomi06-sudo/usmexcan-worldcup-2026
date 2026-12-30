# Implementation Plan: 官方发布流程自动化检测

## Summary

实现一个默认只读的 Python CLI，统一报告三模组导入、场景引用、编辑器加载、快速预览和正式发布进度；在用户提供官方导入产生的新 URI/assetID 后，支持带预演、停机检查、备份、原子写入和回读校验的原位替换。同步修订 Kimi 手册，使结论与本机 1.0.82 源码及现场场景一致。

## Technical Context

- **Language**: Python 3.11+
- **Dependencies**: Python 标准库；复用 `tools/zaoworld/export.py`
- **Testing**: `unittest`
- **Target**: macOS，本机造世界编辑器 1.0.82
- **Input**: 官方项目目录、三模组 GLB、用户提供的新资源身份映射、编辑器日志
- **Output**: JSON 进度报告；可选的已备份、原子写入场景
- **Constraints**: 默认不写；不得读取或输出凭据；不得绕过官方上传；不得删建节点

## Constitution Check

| Principle | Design response | Status |
|---|---|---|
| User-Visible Truth | 把文件、加载、预览、发布拆成不同状态，不以本地成功冒充 UI 成功 | PASS |
| Preserve User Data | 仅改四个资源身份字段；应用前停编辑器并备份 | PASS |
| Evidence Before Mutation | `status` 和 `patch` 默认均为只读/预演 | PASS |
| Official Editor Compatibility | 复用现有 scene.data 解析写回；新身份只接受官方导入结果 | PASS |
| End-to-End Verification | CLI 只判定证据阶段，正式发布与跨会话重进仍需官方 UI 验证 | PASS |

## Project Structure

```text
specs/002-automate-publish-flow/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/progress-report.md
├── checklists/requirements.md
└── tasks.md

tools/
├── world_publish_flow.py
└── test_world_publish_flow.py
```

## Design

1. `status` 读取项目、三 GLB、scene.data、world-config 和相关日志，输出唯一阶段和下一步。
2. `patch` 读取显式身份映射，先输出差异；仅 `--apply` 才允许写入。目标节点同时把两处 `opType` 从树木专用 CardTree(5) 校准为 Minimal(2)。
3. 应用时先确认编辑器未运行，再生成时间戳备份，用同目录临时文件和 `os.replace` 原子替换。
4. 写后重新解析并对比节点数、ID、层级、变换和所有非身份/风格字段。
5. 发布状态只采用官方配置/日志证据；旧二维码、本地 payload 和按钮点击不算成功。

## Complexity Tracking

无宪法例外。自动点击正式发布不在本功能范围内，因为它会扩大外部状态变更且缺少稳定、可审计的 UI 完成信号。
