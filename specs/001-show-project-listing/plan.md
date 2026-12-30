# Implementation Plan: 官方项目列表可见性

**Branch**: `001-show-project-listing` | **Date**: 2026-10-14 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-show-project-listing/spec.md`

## Summary

将已确认的现有世界杯项目 `project_wxxc7tqh` 在造世界编辑器官方首页中显示为
「美加墨世界杯」，使用经用户批准的体育场图作为封面，并保留官方时间字段、世界 ID、
场景、模组和预览数据。实施采用最小化元数据更新：先备份实时 `project.json` 与全局
`projects.json`，再替换项目的 `name`、`cover`，并把这次真实修改写入目标登记项的
`latestEditTime`。封面使用官方渲染器已支持的 `data:` URL，避免外链过期。

## Technical Context

**Language/Version**: JSON 项目元数据；Python 3.14 只用于校验和安全生成

**Primary Dependencies**: 造世界编辑器 1.0.82（Electron 43.2.0）、官方 ProjectService 与 AssetCacheFrontendService

**Storage**: 本地文件系统；目标项目目录及同级全局 `projects.json`

**Testing**: JSON 语法/字段保留校验、场景结构校验、官方编辑器首页截图验收、应用重启复验

**Target Platform**: macOS 15，当前登录的桌面编辑器

**Project Type**: 桌面应用外部项目数据接入 + 仓库内审计工具/文档

**Performance Goals**: 官方首页加载后 10 秒内显示完整卡片；封面在卡片上无明显延迟

**Constraints**: 不修改应用包；不依赖过期签名 URL；不修改其他项目；不损坏现有场景和资源

**Scale/Scope**: 1 个目标项目、2 个元数据文件、1 张封面资产、1 个官方首页卡片

## Constitution Check

*GATE: Passed before research and re-checked after design.*

- **User-Visible Truth**: PASS — 验收必须使用官方首页可见卡片和截图。
- **Preserve User Data**: PASS — 目标由项目 ID、世界 ID、40 节点和 31 实例共同确认；写入前备份。
- **Evidence Before Mutation**: PASS — 已核对项目元数据、官方渲染代码、时间选择规则和日志。
- **Official Editor Compatibility**: PASS — 仅使用官方已观测的 `name`/`cover` 字段和 `data:` 旁路规则。
- **End-to-End Verification**: PASS — 要求文件、场景、首页和重启四层验收。

Post-design re-check: PASS. No constitutional violation or complexity exception is required.

## Project Structure

### Documentation (this feature)

```text
specs/001-show-project-listing/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── project-card.md
├── checklists/
│   ├── requirements.md
│   └── acceptance.md
└── tasks.md
```

### Source Code (repository root)

```text
assets/
└── project-covers/
    └── world-cup-stadium.jpg

tools/
├── update_project_listing.py
└── test_update_project_listing.py

docs/
└── error-log.md

~/Library/Application Support/AI World Creator/projects/project_wxxc7tqh/
└── project.json  # live external target; backed up before mutation

~/Library/Application Support/AI World Creator/projects/
└── projects.json  # official registry; only the target latestEditTime is changed
```

**Structure Decision**: 仓库保存批准的封面、可重放的最小元数据更新器与测试；官方项目目录
只作为经备份的部署目标，不作为仓库源码。

## Complexity Tracking

No constitution violations require justification.
