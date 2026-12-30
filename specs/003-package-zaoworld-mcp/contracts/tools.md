# MCP contract
Transport: stdio，stdout 只供 JSON-RPC。
配置: ZAO_PROJECT（显式绝对项目目录）、ZAO_OUTPUT（独立构建目录）、ZAO_CDP_PORT（默认 9333）。
Tools: zao_project_status、zao_validate_glb、zao_build_scene、zao_apply_build、zao_editor_status、zao_import_glb、zao_upload_world、zao_publish_status、zao_local_preview。
输入: Pydantic 禁止额外字段、禁止 NaN/Inf；所有工具有 outputSchema、结构化返回、readOnly/destructive/idempotent/openWorld hints。
变更工具不自动重试。应用默认 dry-run。上传只受理，不提审；状态查询需传上传返回版本。任意错误为 MCP isError。
