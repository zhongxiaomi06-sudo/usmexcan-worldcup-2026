#!/bin/zsh
# 安装/登录入口；不包含账号或凭据，不选择镜像全部文件。
set -eu
if [[ -d "/Applications/Google Drive.app" ]]; then
  exec /usr/bin/open -a "/Applications/Google Drive.app"
fi
TASK_DRIVE_INSTALLER="$HOME/Downloads/GoogleDrive-造世界归档.dmg"
if [[ ! -f "$TASK_DRIVE_INSTALLER" ]]; then
  print "请先从 Google 官方下载 Drive for desktop：https://www.google.com/drive/download/"
  exit 1
fi
exec /usr/bin/open "$TASK_DRIVE_INSTALLER"
