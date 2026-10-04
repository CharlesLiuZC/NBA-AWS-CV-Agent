# CCTV 央视网「[NBA]常规赛2月1日：独行侠VS火箭」取流下载 · 成果说明

- 目标页：`https://sports.cctv.com/2026/02/01/VIDEbiAKX2GjKDofhMFk7G36260201.shtml`
- 目标视频：**[NBA]常规赛2月1日：独行侠VS火箭**
  - guid = `397493549a664831a228658b6892f871`
  - 时长 01:26:50（5210.2s），分辨率 **1920x1080**，25fps
  - 视频 H.264 High + 音频 AAC-LC 48kHz（无加密 HLS）
- 产物视频：`NBA常规赛2月1日_独行侠VS火箭_1080P.mp4`（约 1.9 GB，可直接播放）

---

## 取流链路（CCTV 央视网，无需登录 / 无签名）

1. 页面源码里提取 `guid`（本片 `397493549a664831a228658b6892f871`）。
2. 调接口获取视频信息：
   `GET https://vdn.apps.cntv.cn/api/getHttpVideoInfo.do?pid=<guid>`
   → 返回 `hls_url` / `manifest`（多个 HLS CDN 与清晰度）。
3. 高清源走 **h5e** CDN（`dh5wx.cntv.kfcbest.com`），`maxbr` 上限放开后可取到 1080P：
   - `manifest.hls_h5e_url` 的 `main.m3u8?maxbr=12000` → 列出 450/850/1200/2000/**3000**(1080P)
   - 本片最高为 `3000.m3u8`（1920x1080，3072kbps）。
4. `3000.m3u8` 是 VOD 清单，共 **522 段 TS**（0.ts~521.ts，每段约 10s，无 `#EXT-X-KEY`，即无 AES）。
5. 并发下载全部分段 → 按序号二进制拼接为 `full.ts` → ffmpeg `-c copy` 封装成 mp4（无转码）。

> 注意：默认 `main.m3u8?maxbr=2048` 只会返回 450(480x270) 一路低清；要 1080P 必须用
> h5e/enc2 通道并把 `maxbr` 提高（≥3000）。

## 一键复现

```bash
# 1. 下载 522 段 TS（并发 16，断点续传：已存在的段自动跳过）
python download.py

# 2. 拼接为 full.ts
python concat.py

# 3. 封装 mp4（本机 ffmpeg，流拷贝不转码）
ffmpeg -y -i full.ts -c copy -bsf:a aac_adtstoasc -movflags +faststart \
       "NBA常规赛2月1日_独行侠VS火箭_1080P.mp4"
```

## 目录结构

```
NBA常规赛2月1日_独行侠VS火箭_1080P.mp4   成片（主产物）
3000.m3u8        1080P 分片清单
video_info.json  getHttpVideoInfo 原始响应
download.py      并发分段下载器
concat.py        分段拼接脚本
check_*.jpg      抽帧校验（60s / 2600s / 5165s / 5200s 均有画面）
```

## 关键坑

1. **默认接口只给低清**：`getHttpVideoInfo` 的 `hls_url`（`hls.cntv.lxdns.com`）只有 450 一路；
   高清要用 `manifest` 里的 `hls_h5e_url` / `hls_enc2_url` 且 `maxbr≥3000` 才有 1080P。
2. 分段 TS **无 AES 加密**，直接 `cat` 拼接即可。
3. 偶发个别分段下载失败（本片 187/192/200/452/453/454/455 首次失败）——重跑 `download.py`
   会断点续传只补缺的段。
4. 源流在 ~5161s 处有极小的 CDN 源端拼接毛刺（段 516 与重下逐字节一致，非下载问题），
   表现为 remux 时几行 `Packet corrupt` 告警，不影响成片完整性与播放。
