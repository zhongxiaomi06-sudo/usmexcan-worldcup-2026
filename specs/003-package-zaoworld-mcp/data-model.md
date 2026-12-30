# Data Model
Recipe: terrain_size、height_scale、placements（唯一 name / resource_id / uri / asset_id / x / z / offset_y / yaw / scale），spawn 可选。有限数值且边界严格。
Build manifest: source_sha256、artifact_sha256、recipe_sha256、placed_count。source 来自固定配置项目。
Apply: dry_run → applied 或 refused；必须来源 hash 一致、编辑器退出，写前备份，原子替换。
Upload: accepted → processing / remote_succeeded / remote_failed / version_mismatch；accepted 永不等价上线。
