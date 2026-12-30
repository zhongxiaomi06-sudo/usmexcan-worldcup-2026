# Quickstart
在仓库根目录：`uv sync --extra dev`，`uv build`，`uv run pytest tests/mcp -q`。
配置示例见 examples/mcp/client.json；必须替换项目及输出目录。
启动 `uv run zaoworld-mcp`；真实协议验证 `uv run python examples/mcp/smoke.py`。
本地构建使用 examples/mcp/recipe.json，不写官方项目。先检查 dry-run，再在编辑器退出后显式应用。
验收证据与限制见 ../../docs/mcp-validation.md。
