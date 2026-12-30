# 美加墨世界杯 3D 足球小游戏

> 一个基于抖音「造世界」编辑器的 3D 足球小游戏项目。

## 项目分工

- **你**：使用抖音「造世界」编辑器生成 3D 场景、模组、玩法逻辑
- **我**：提供 2D 贴图 / 参考图 / UI / 宣传图 + 完整游戏设计文档 + 新手操作指引

## 目录结构

```
美加墨世界杯造世界/
├── docs/
│   ├── prompts.md          # 所有 2D 素材的 AI 生成 prompt
│   └── assets-tracker.md   # 素材清单和生成跟踪表
├── ai-output/              # 生成的 2D 图片存放处（按类别分子文件夹）
│   ├── textures/
│   ├── characters/
│   ├── props/
│   ├── ui/
│   ├── legendary/
│   └── marketing/
└── README.md               # 本文件
```

## 快速开始

### 第一步：生成 2D 素材

1. 打开即梦 AI（Dreamina）
2. 复制 `docs/prompts.md` 中的 prompt
3. 按 `docs/assets-tracker.md` 的清单逐个生成
4. 下载后按编号命名，放到 `ai-output/` 对应文件夹

### 第二步：导入造世界

1. 打开抖音「造世界」编辑器
2. 创建新项目「世界杯 3D 足球」
3. 在资源面板上传 `ai-output/` 中的图片
4. 按 `docs/prompts.md` 中的「给造世界的自然语言描述模板」生成 3D 内容

### 第三步：设置玩法逻辑

参考 `docs/prompts.md` 中的玩法逻辑模板：
- 90 秒比赛
- 虚拟摇杆 + A/B 按钮
- 进球得分
- 名场面模式决策节点

### 第四步：测试发布

1. 在造世界中点击预览
2. 手机上测试操作手感和性能
3. 修复问题后发布到抖音/多闪

## 游戏模式

1. **快速比赛**：任选两队，90 秒对战
2. **世界杯之路**：从小组赛打到决赛，解锁美加墨球场
3. **名场面模式**：重演经典世界杯时刻（首发 2 个：马拉多纳 1986、梅西 2022）
4. **训练场**：无限制练习

## 核心操作

| 控件 | 功能 |
|------|------|
| 虚拟摇杆 | 移动球员 |
| 按钮 A | 传球 / 切换球员 |
| 按钮 B | 射门 / 抢断 |

## 三国主题球场

- 🇺🇸 **美国**：现代都市 + 霓虹灯 + 自由女神像剪影
- 🇨🇦 **加拿大**：雪山 + 枫叶 + 森林
- 🇲🇽 **墨西哥**：玛雅金字塔 + 仙人掌 + 夕阳

## 注意事项

1. 所有生成图不要带文字
2. UI 素材需要透明背景 PNG
3. 严格按照建议尺寸生成
4. 保持 Low-poly 卡通 3D 风格一致
5. 如担心版权问题，可用虚构球队替代真实国家队

## 官方 CLI

本仓库的造世界设置和编辑器操作只使用官方 `douyin-world` CLI，禁止使用旧 MCP、CDP、内部 CLI 或桌面自动化路线。仓库级约束见 [AGENTS.md](AGENTS.md)。

```sh
# 检查官方 CLI 安装与本机接入
douyin-world setup cli status

# 阅读工作流程，查看命令参数
douyin-world guide workflow
douyin-world <scope> --help

# 发现并核验当前编辑器实例
douyin-world instance list
douyin-world instance status --instance <instanceId>
```

后续作者资源、场景和运行操作分别通过 `authoring`、`scene`、`runtime` 命令完成，执行前必须核验项目、实例及目标 ID。

## 文档索引

- [中东世界上下文与 Kimi 会话检查](docs/middle-east-context-handoff.md) — 当前目录、会话入口、已验证证据与待完成事项
- [Prompt 手册](docs/prompts.md) — 所有 AI 生成 prompt
- [素材跟踪表](docs/assets-tracker.md) — 清单和生成状态
