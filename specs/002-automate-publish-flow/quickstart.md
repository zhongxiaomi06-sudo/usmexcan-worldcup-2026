# Quickstart

## 1. 查看当前断点（只读）

```bash
python3 tools/world_publish_flow.py status \
  --project="$HOME/Library/Application Support/AI World Creator/projects/project_wxxc7tqh"
```

当前已完成最小链路时应报告 `PREVIEW_READY`。若资产或场景被替换，则按报告的唯一 `nextAction` 重新进入对应关口。

## 2. 官方导入

优先在带 CDP 端口的官方编辑器中逐个运行 `tools/cdp_import.py`；资产面板文件选择器或拖放作为回退。每个文件只能触发一次 importer：

- `exported/world-cup/modules/module-world-cup-2026-stadium-ad-board/model.glb`
- `exported/world-cup/modules/module-argentina-soccer-player/model.glb`
- `exported/world-cup/modules/module-speed-boost-shoe/model.glb`

把官方返回的三个 `uri` 与 `assetID` 写入 `exported/world-cup/registered-modules.json`；不要把 token、Cookie 或签名写入。

## 3. 预演和应用

```bash
python3 tools/world_publish_flow.py patch \
  --project="$HOME/Library/Application Support/AI World Creator/projects/project_wxxc7tqh" \
  --identities=/path/to/new-identities.json

# 确认差异后，退出编辑器，再显式应用
python3 tools/world_publish_flow.py patch \
  --project="$HOME/Library/Application Support/AI World Creator/projects/project_wxxc7tqh" \
  --identities=/path/to/new-identities.json \
  --apply
```

## 4. 编辑器与发布验证

重新打开项目，确认场景加载完成且目标 URI 不再出现 asset-cache 4xx/5xx。先完成手机预览；再按 [Agent 操作手册第 9 节](../../docs/agent-operation-manual.md#9-完整发布关口与卡点登记唯一权威记录) 依次完成 3D 视口、手机实机、正式上传、审核和跨会话验证。
