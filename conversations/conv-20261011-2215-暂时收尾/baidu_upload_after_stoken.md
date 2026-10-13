# STOKEN 到位后的一键执行清单（baidu_upload_after_stoken）

> 前置：tools/baidu_env.local 增加 STOKEN 行；双端重新 login（bduss+stoken）；冒烟通过后立即发车。

## 1. 双端重新登录（BDUSS+STOKEN 完整态）
- 本地: `BaiduPCS-Go.exe login -bduss=$(cut -d= -f2 tools/baidu_env.local|head -1) -stoken=$(grep STOKEN tools/baidu_env.local|cut -d= -f2)`
- 4090: 同参数（凭证文件已就位 /root/baidupcs/baidu_env.local，追加 STOKEN 行后重跑 login）
- 冒烟: `upload /root/baidupcs/bpc.zip /NBA-AWS-Archive/4090_24485/` + `ls` 应能看到文件

## 2. P0 · 4090 直传 33G（nohup 后台）
```
cd /root/baidupcs/BaiduPCS-Go-v4.0.2-linux-amd64
nohup ./BaiduPCS-Go upload /root/autodl-tmp/match_videos_20261009 /root/autodl-tmp/houdal_20261009 \
  /root/autodl-tmp/basketjev_v3b_last.pt /root/autodl-tmp/referee_clean \
  /NBA-AWS-Archive/4090_24485/ > /root/baidupcs/upload_p0.log 2>&1 &
echo $! > /root/baidupcs/upload_p0.pid
```
- 并发建议: `config set -max_upload_parallel=4 -max_upload_load=4`
- 完成判据: 日志尾"上传结束, 以下文件上传成功" / `ls /NBA-AWS-Archive/4090_24485/` 对账四项
- **完成后即可释放两台实例**（33G 唯一副本已双保险）

## 3. P1 · 本地 44G 过夜（后台）
```
cd /d/tools/baidupcs/BaiduPCS-Go-v4.0.2-windows-x64
export MSYS_NO_PATHCONV=1   # 防路径改写(已踩: /NBA-AWS-Archive 被改写成本地路径)
./BaiduPCS-Go.exe upload "D:/Desktop/NBA AWS/artifacts/aws_recovery_1007" "D:/Desktop/NBA AWS/_annot/dataset" "D:/Desktop/NBA AWS/videos/bili_up_tmp" /NBA-AWS-Archive/local/ > upload_p1.log 2>&1 &
```
- 本地出口 2.5MB/s 天花板 → 44G ≈ 5h；睡前发车即可

## 4. 可选 P2 · H800 datasets 缺段 80-90G（默认不做）
- H800 /root/baidupcs/ 工具已装，login 后同 P0 语法

## 纪律
- BDUSS/STOKEN 只存 tools/baidu_env.local（gitignored）与实例 /root/baidupcs/baidu_env.local(600)，日志/Handoff/git 零出现
- 上传全部为"复制"语义，源文件零删除；实例释放仍等用户控制台拍板
