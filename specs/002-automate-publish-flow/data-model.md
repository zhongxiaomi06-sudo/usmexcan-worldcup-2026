# Data Model

## ModuleIdentity

| Field | Type | Rule |
|---|---|---|
| `resourceId` | string | 必须是三个允许的模组之一 |
| `uri` | string | 非空；也接受输入别名 `glbUri` |
| `assetID` | string | 非空，不从 URI 猜测 |

## SceneReference

| Field | Type | Meaning |
|---|---|---|
| `nodeId` | integer/string | 原节点稳定 ID |
| `nodeName` | string | 用于限定本项目目标节点 |
| `module` | string | 匹配到的 resourceId |
| `uriFields` | object | 四个受控身份字段及两个模型风格字段的旧/新值 |

## FlowSnapshot

| Field | Type | Meaning |
|---|---|---|
| `schemaVersion` | integer | 当前为 1 |
| `checkedAt` | ISO-8601 string | 检测时间 |
| `projectPath` | string | 被检项目绝对路径 |
| `worldId` | string/null | 官方世界 ID |
| `stage` | enum | 唯一当前阶段 |
| `modules` | array | GLB 与场景引用摘要 |
| `scene` | object | hash、节点数、目标计数 |
| `preview` | object | 仅含时间戳/hash，不含二维码内容 |
| `evidence` | array | 不含秘密的证据 |
| `blockers` | array | 当前阻塞 |
| `nextAction` | string | 唯一推荐下一步 |

## BackupRecord

| Field | Type | Meaning |
|---|---|---|
| `source` | string | 原 scene.data |
| `backup` | string | 带时间戳的恢复副本 |
| `beforeSha256` | string | 写前 hash |
| `afterSha256` | string | 写后 hash |
| `changedNodes` | integer | 被替换节点数 |
| `changedFields` | integer | 被替换字段数 |

## Stage transitions

```text
MISSING_INPUT → NEEDS_IMPORT → READY_TO_PATCH → BLOCKED_EDITOR_RUNNING
              → NEEDS_EDITOR_VERIFY → BLOCKED_ASSET → READY_TO_PUBLISH
              → PREVIEW_READY → PUBLISHING → PUBLISHED
```

状态不是强制单向：新日志出现资源 500 时可从验证或发布阶段退回 `BLOCKED_ASSET`。当前场景后生成的新二维码使状态进入 `PREVIEW_READY`；它不等于正式发布。
