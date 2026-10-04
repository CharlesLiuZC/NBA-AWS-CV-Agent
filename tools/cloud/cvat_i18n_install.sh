#!/bin/bash
# CVAT UI 汉化层安装（容器内直改，重建容器后重跑）
# 用法: bash cvat_i18n_install.sh   （在宿主机执行）
set -e
# 1) 注入 index.html 引用（root 用户绕 nginx 只读；只注一次）
sudo docker exec -u root cvat_ui sh -c 'grep -q i18n_patch /usr/share/nginx/html/index.html || sed -i "s|</head>|<script src=\"/i18n_patch.js\"></script></head>|" /usr/share/nginx/html/index.html'
# 2) 补丁拷入（首次需先 scp cvat_i18n_patch.js 到 ~/nba-deploy/cvat/）
sudo docker cp ~/nba-deploy/cvat/cvat_i18n_patch.js cvat_ui:/usr/share/nginx/html/i18n_patch.js
echo "安装完成，浏览器 Ctrl+F5 刷新生效"
