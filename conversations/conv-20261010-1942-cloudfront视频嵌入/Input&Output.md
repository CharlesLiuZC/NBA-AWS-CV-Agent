# conv-20261010-1942-cloudfront视频嵌入

## 任务
用户两附件：视频.zip（视频产出.mp4 / 3D还原.mp4）+ NBA-CHINA-GAMES-UI-20261010-v1.3.zip（队友交接五屏 UI）。要求：两视频嵌入网站、点击播放、发布到 AWS CloudFront。

## 执行
1. 解压；两"图片"实为视频：视频产出.mp4(mpeg4 1920x1080 9s) / 3D还原.mp4(HEVC 2304x1440 21s)。
2. ffmpeg 转码 H.264（HEVC Firefox 不支持）：public/showcase_production.mp4(14MB) + public/hero_3d_rebuild.mp4(3MB)，faststart，各抽封面帧。
3. 嵌入：中央"赛事视频"屏换源 showcase_production.mp4；"3D 英雄时刻"屏新增 heroVideo+heroPlayButton（改 replica/index.html + screen.js 点击播放/互斥暂停 + screen.css）。node sync-entry.cjs 同步首页。
4. 本地 serve.cjs:4176 + IAB 浏览器验证：点击播放/暂停/双视频互斥全绿（hero t=1.7s playing，中央 t=6.13s，互斥生效）。注意投影 matrix3d 内元素 Playwright locator 点不动，用 getBoundingClientRect+CUA 坐标点击。
5. 部署：S3 桶 nbawsfrontend-sitebucket397a1860-tiv7zizewukj（=门户已提交 URL 的源站）；旧 WebGL 首页先备份为 /index-webgl.html；上传 HTML/CSS/JS/素材/双视频；⚠️坑：create-invalidation 用了域名前缀当 ID 报 NoSuchDistribution，正确 ID=E1L9R0NIH5WWT3（list-distributions 查得；另有 standalone 分发 d6e3svx4ww8w1=队友独立部署的 UI 桶，未动）。
6. 失效 /* Completed；线上 curl 全绿：HTML 含双视频、全部资源 200、MP4 Range 206 流式。
7. 线上浏览器点击验证：用户已在浏览器打开 https://d1i6eidgjy6kgs.cloudfront.net/ 自行可见。

## 产物
- 线上：https://d1i6eidgjy6kgs.cloudfront.net/ （中央=视频产出，3D 屏=3D还原，均点击播放）
- 工作副本：.tmp_video_embed/ui/（未入 git）
- 门户 URL 未变（同一 CloudFront 域名），无需重提门户表单。

## 2026-10-11 第二/三轮：四画面重排 + AWS 收权阻塞
- 用户三轮指令最终布局：左上=NBA_SVG_2D_Hero(focused_v2.svg 战术板)；正中央=输出画面.mp4(桌面新素材,h264 12.4MB)；右上=3D还原.mp4；右下=视频产出.mp4。三视频点击播放+三路互斥。输出画面参考视频全程是原始转播画面(视觉模型确认非UI)。
- 实现：court屏courtDiagram换img.tactical-hero；comparison屏意图/决策树SVG换showcaseVideo+slot-play；hero屏heroVideo回装；drawCourt/drawIntent/drawDecision加if(!s)return守卫；screen.js三路互斥；CSS hero-*/slot-*两套。本地浏览器验证：四区+互斥全绿(输出画面/视频产出无音轨→IAB后台标签被Chromium省电暂停play()报AbortError，前台正常，非bug)。
- AWS阻塞：昨晚20:0x后主办方改 ParticipantRole permissions boundary，今新SSO会话(1791712707)对两桶(list/put)、两分发(invalidation/list)全拒——四画面版推不上云；线上 d1i6eidgjy6kgs 仍是昨夜版(中央=视频产出/右上=3D还原)。SSO登录本日又过期一次(code NKPN-RGCR用户已点)。
- 产物：桌面 NBA-GAMES-UI-4quadrant-20261011.zip(58.8MB,含DEPLOY.md一键部署命令)；standalone分发d6e3svx4ww8w1(队友桶)同样不可写未动。
- 待决：决赛新权限通道(主办方配给/有权限队友)到位后按DEPLOY.md推。

## 2026-10-11 18:2x 第三轮收官：buge 服务器上线（用户令"推送到buge云服务器"）
- 网络三层坑破案：①SSH/443/8443 全断=TUN 半死（PowerShell TNC 22 通但 sshd banner 超时；baidu 直连 000 而 cloud.tencent.com 200=选择性丢载荷；nslookup 返回 198.18.x fake-ip 实锤）②修复=UAC route add 1.14.209.83+203.195.197.190 /32 via 192.168.24.1（TUN 绕行）③浏览器仍挂=系统代理对域名/IP 全生效→HKCU ProxyOverride 追加两 IP+buge 域名（免提权）+hosts 加 1.14.209.83 buge.charlesliuzc.cloud（UAC）+flushdns。
- buge 拓扑：buge-caddy-1 容器 80/443/8443；Caddyfile(/opt/buge/deploy/caddy/Caddyfile.prod)=/console/*→file_server /srv/console(挂载 /opt/buge/web/console,ubuntu 可写)+/annot/*→nba-annotator+默认→buge-gateway。**零改动方案：复用 /console 静态路由放子目录 games/**——不碰容器/compose/Caddyfile/重启。
- 部署：本地 stage_games(37M:index+replica 四件+7资产+3mp4)→scp→/opt/buge/web/console/games/。服务器侧 curl --resolve 全绿(index 200/svg 200/mp4 全量字节符/Range 206)；外网 curl 39ms。
- 线上终测(IAB)：**https://buge.charlesliuzc.cloud/console/games/** 标题/SVG/三视频全载入；右下点击播放 t=1.44 ready3；右上点击播放且互斥(右下自动暂停)。全绿收官。
- 注：AWS 权限仍锁(主办方 boundary)；本机 Clash TUN 半死未根治(建议用户重启 Clash)，绕行仅覆盖两台腾讯服务器 IP+buge 域名。
