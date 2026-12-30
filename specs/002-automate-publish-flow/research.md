# Research: 官方发布流程自动化检测

## Decision 1: 官方导入仍是资源身份边界

- **Decision**: 三个 GLB 必须先经官方资产面板或编辑器 Agent 导入，CLI 不伪造 URI/assetID。
- **Evidence**: 编辑器上传依赖登录态、动态签名和官方 RPC；本机安装包的资产面板支持 `.glb/.mix/.wprefab/.zip` 批量拖放和文件选择。
- **Consequence**: “拖拽”不是唯一触发方式，但“官方导入”是不可绕过的身份注册边界。

## Decision 2: 原位替换，不删建节点

- **Decision**: 仅修改 `aigcModelData.uri`、`assetData.uri`、`assetData.assetID`、`glbSliceData.sourceUri`。
- **Evidence**: 现场 30 个目标节点的位置、层级、脚本和碰撞设置有效；现有 `build_pitch.py --into` 会删除并重建项目节点。
- **Consequence**: 自动化必须验证除四个身份字段外的数据保持不变。

## Decision 3: 使用分层状态而不是一个“成功”布尔值

- **Decision**: 区分输入、导入、补丁、编辑器加载、预览、正式上传和审核。
- **Evidence**: 旧二维码仍可显示，但 scene.data 中 30 个引用已失效；本地打包与云端上传也可分别成功或失败。
- **Consequence**: 报告输出阶段、证据、阻塞和唯一下一步。

## Decision 4: 本功能不自动点击正式发布

- **Decision**: 检测并验证官方发布进度，但保留“上传虚拟世界”与审核为用户可见的官方 UI 检查点。
- **Evidence**: 编辑器源码表明正式流程含容量校验、manifest 导出、上传、约 10 秒轮询和审核状态；尚无本机完整成功记录。
- **Consequence**: 不把源码存在、按钮可见或调用开始描述为已发布；完成需 UI 成功态和跨会话重进。

## Corrected assumptions

- `dev_pack` 仅能说“已观察到隔日失效”，不能据此断言固定 TTL。
- 正式发布是官方设计的持久化路径，但“发布后资源不再失效”仍待端到端和跨会话验证。
- `hamlet.bytedance.net` 私网可达性不能单独证明或否定正式数据链路；以官方 UI 结果和版本状态为准。
