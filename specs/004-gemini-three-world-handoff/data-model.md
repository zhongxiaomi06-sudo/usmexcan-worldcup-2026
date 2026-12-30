# Data Model

WorldTarget: world、projectRoot、workspaceId、prefabId、relatedPrefabs、instanceIdSnapshot、sourceArtifacts、newWritablePaths、status。目标ID以本次公开查询核验；实例快照需每次复查。
InterfaceSnapshot: command、file、exitCode、sha256、capturedAt、editorVersion。exitCode为0仍核对业务结果。
HandoffLane: target.json、AGENTS.md、START-PROMPT.md、STATUS.md、具名.code-workspace。窗口不自动发出提示词。
FileInventory: world、relativePath、bytes、extension、format、destinationOrOwner、formatCheck、sha256Status。仅GLB头部初检，备份时再哈希实际文件。
ArchiveRecord: path、bytes、sha256、remoteFileId、downloadVerified、restoreVerified、localReleased。只有恢复与引用检查通过后才推进释放，不能由uploaded直接转released。
