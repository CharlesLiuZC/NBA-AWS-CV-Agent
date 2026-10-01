# 逆向账本

## 任务
逆向 https://sports.qq.com/kbsweb/game.htm?mid=100000:10022500701 的「NBA常规赛：独行侠VS火箭中文解说全场回放」，拿到 Sign(cKey) 与签名算法，并把视频下载到本地。 —— **已完成**

## ✅ 已确认事实
1. 目标 vid = **p3189tc9o3l**（03:15:50 / 1080P / covers=mzc00200d7kfukp / isPay=1）。页面默认播的是集锦 t41018fhkh4（5:15），**不是**目标。
   回放清单见 `work/playbackList.json`。  〔证据：page_elements 读到 playbackList 的 props；qq_grab 取流得到 td=11750.1〕
2. 取流接口 = `POST https://vd6.l.qq.com/proxyhttp`，body `{"buid":"onlyvinfo","vinfoparam":"<query串>"}`。
   `buid=vinfoad` 也能用但模板不同；`onlyvinfo` 返回完整 vinfo（含 fl 清晰度表 + ul 多 CDN 地址）。
3. **Sign = cKey**，encryptVer=8.5：`cKey = "--01" + HEX_UPPER(AES-128-CBC-PKCS7(JSON, key, iv))`
   - key = `2A5AA60178AA6C8DA662E443773A6C4E`（16B）、iv = `CFAC216FAA2D396013575D4055C63350`（16B）
   - 明文 JSON 字段顺序 `{vid,sdkVer:"1.0.1",nonce,rand,appVer:"1.70.2",guid,platform:"40201",ts,h38,sj:"",bj:"",os:"{}"}`
   - nonce = 11 字符取自 `ABCEFGHIJKLMNOPQRSTUVWXYZabcefgijklmnpqrsuvwxz0124679`（实际表见 qq_ckey.js）
   - rand = md5(nonce+"1234").slice(0,8)；`tm` = ts（秒）
   - 生成点 = `mat1.gtimg.com/sports/kbs-player/scripts/playerConfig.<hash>.js` 的 `FH()/MH()`（sv() 字符串表混淆）
   - 纯 Node 实现：`out/qq_ckey.js`（decodeCKey 回环一致），**无浏览器依赖**
4. 取流结果：4 档 sd38/hd85/shd125/fhd195(1080P, fs=2.358GB)；m3u8 为 VOD，**991 段**，TS 无加密（0x47），token 服务端已给。
5. 4 个备用 CDN 域名**不是都能用**：`ui[1..3]` 需跟随 302（成功），`ui[0]`(ltshsy.gtimg.com) 后来 401。
6. 产物：`videos/NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4` 2253.7MB / 11750.144s / HEVC 1920x1080 25fps + AAC 48k；
   抽帧 60s/6000s/11700s 均有画面。

## 脚本
- `out/qq_ckey.js` 签名算法（模块 + CLI）
- `out/qq_grab.cjs <vid> [defn]` 取流 → work/<vid>.m3u8 / .stream.json
- `out/qq_dl.cjs <vid> [conc] [limit] [budgetSec]` 并发下载分段（探活 CDN、跟随 302、可续跑）
- `out/qq_concat.cjs <vid> [budgetSec] [total]` 顺序合并 .ts（可续跑）
- `out/qq_remux.cjs <vid> <out.mp4>` ffmpeg -c copy 出 mp4
- `out/qq_all.cjs <vid> <out.mp4> [defn] [conc]` 一条龙
- 说明文档：`out/README_腾讯体育取流.md`

## ⛔ 已否决 · 别重试
- 别把 `t41018fhkh4` 当目标视频（那只是页面默认的集锦）。
- 别对 `work/dl_*` 用 `detached` 后台进程跑整夜下载：本工具链 30s 会杀掉进程树（实测 _bgtest.log 无 tick）→ 必须分批+可续跑。
- 别只用 `ui[0]` 一个 CDN 域名下载（单连接 ~170KB/s，且后来 401）。

## ✅ 交叉验证（新增）
- `out/qq_ckey.py`（纯标准库外的 pycryptodome，AES-128-CBC）与 `out/qq_ckey.js` 在 3 组固定输入下 **cKey 逐字节一致**，且 Python `decode_ckey` 解出的明文 == Node 侧明文。证据：`node work/verify_ckey.cjs` → ALL MATCH，输出存 `out/verify_ckey.txt`。
- 打包脚本 `work/pack_zip.py`；成品 zip 已通过 `zipfile.testzip()` 全条目 CRC 校验。

## ⛔ 已否决 · 别重试
- 别用 `zipfile.ZipFile.write()` 直接塞 2.2GB 的 mp4：内部 `shutil.copyfileobj(...,8KB)` 太慢 → 用 `ZipFile.open(name,'w',force_zip64=True)` + 8MB 分块流式写（`work/pack_zip.py` 已实现，含 compression 恢复）。
