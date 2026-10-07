#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Subagent 并发标注分片器 —— 把帧清单切成批次清单 + 生成即贴即用的派发 Prompt

配合 skills/pre-annotate/SUBAGENT_FRAMEFEAT_TEMPLATE.md 使用:
  1. 生成分片:     python split_subagent_batches.py --frames-dir <帧图目录> --dst <frame_feats子目录> --batch-size 40
     (或从既有标注重建重标清单: --from-jsons <frame_feats子目录>)
  2. 并发派发:     每个批次实例化模板 Prompt, 并发 6-10 个 general-purpose Subagent
  3. 断点续跑:     已存在 <帧名>.json 的自动跳过(先到先得); 批次完成写 _DONE 标记
输出(outdir, 默认 <dst>_batches/):
  batch_001.txt     每行一个帧文件绝对路径
  batch_001.prompt.md 实例化好的派发 Prompt(直接粘贴给 Subagent)
  dispatch_plan.md  派发总览(N 批/并发建议/进度查看命令)
"""
import argparse
import glob
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
TEMPLATE = os.path.join(REPO, "skills", "pre-annotate", "SUBAGENT_FRAMEFEAT_TEMPLATE.md")


def load_template():
    """提取模板文件中第一个 ``` 围栏内的纯 Prompt 体（不含说明文档）"""
    if os.path.exists(TEMPLATE):
        txt = open(TEMPLATE, encoding="utf-8").read()
        i = txt.find("```")
        if i >= 0:
            j = txt.find("```", i + 3)
            if j > i:
                return txt[i + 3:j].lstrip("\n")
        return txt
    return "【批次清单文件】\n【输出目录】\n【帧示例】\n【video 背景】"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames-dir", help="帧图目录(*.jpg)")
    ap.add_argument("--from-jsons", help="从既有标注 json 目录重建帧清单(重标/续跑)")
    ap.add_argument("--dst", required=True, help="frame_feats 目标子目录名(如 houdal_0201_sample)")
    ap.add_argument("--batch-size", type=int, default=40)
    ap.add_argument("--outdir", default=None)
    ap.add_argument("--video-bg", default="HOU-DAL 2025-26 常规赛交锋回放", help="视频背景一句话")
    a = ap.parse_args()

    feats_root = os.path.join(REPO, "knowledge_base", "processed", "frame_feats")
    dst_dir = os.path.join(feats_root, a.dst)

    if a.frames_dir:
        frames = sorted(glob.glob(os.path.join(a.frames_dir, "*.jpg")))
        frames = [os.path.abspath(f) for f in frames]
    elif a.from_jsons:
        src = os.path.join(feats_root, a.from_jsons)
        names = [os.path.basename(p)[:-5] + ".jpg"
                 for p in sorted(glob.glob(os.path.join(src, "frame_*.json"))
                                 + glob.glob(os.path.join(src, "s_*.json")))]
        frames = [os.path.join(a.frames_dir or "", n) for n in names]
        if not a.frames_dir:
            frames = names  # 无帧目录时仅按名字排批(执行机自定路径前缀)
    else:
        ap.error("需要 --frames-dir 或 --from-jsons 之一")

    # 断点续跑: 目标目录已有同名 json 的跳过
    done = set()
    if os.path.isdir(dst_dir):
        done = {os.path.basename(p)[:-5] for p in
                glob.glob(os.path.join(dst_dir, "*.json")) if not os.path.basename(p).startswith("_")}
    todo = [f for f in frames
            if os.path.splitext(os.path.basename(f))[0] not in done]
    print(f"总帧 {len(frames)} | 已完成 {len(frames) - len(todo)} | 待标 {len(todo)}")

    outdir = a.outdir or (dst_dir + "_batches")
    os.makedirs(outdir, exist_ok=True)
    tmpl = load_template()
    nb = 0
    for i in range(0, len(todo), a.batch_size):
        nb += 1
        batch = todo[i:i + a.batch_size]
        bid = f"batch_{nb:03d}"
        with open(os.path.join(outdir, bid + ".txt"), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(batch) + "\n")
        listing = "\n".join("  " + os.path.basename(f) for f in batch[:6])
        more = f"\n  …(共 {len(batch)} 帧, 全清单见 {bid}.txt)" if len(batch) > 6 else ""
        prompt = (tmpl
                  .replace("【批次清单文件】", os.path.join(outdir, bid + ".txt"))
                  .replace("【输出目录】", dst_dir)
                  .replace("【帧示例】", listing + more)
                  .replace("【video 背景】", a.video_bg))
        with open(os.path.join(outdir, bid + ".prompt.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write(prompt)

    plan = [f"# 派发总览 — {a.dst}",
            f"- 待标 {len(todo)} 帧 → {nb} 批(每批 ≤{a.batch_size})",
            f"- 建议: 并发 6-10 个 general-purpose Subagent, 每个领一个 {outdir}\\batch_XXX.prompt.md",
            f"- 续跑: 重跑本脚本自动跳过已存在 json; 进度: `python {__file__} --from-jsons {a.dst} --dst {a.dst}`",
            f"- 收尾质检: `python {os.path.join(HERE, 'validate_framefeat.py')} {dst_dir}`"]
    open(os.path.join(outdir, "dispatch_plan.md"), "w", encoding="utf-8", newline="\n").write("\n".join(plan) + "\n")
    print(f"OK {nb} 批 → {outdir}\n下一步: 逐批把 batch_XXX.prompt.md 内容派给 Subagent(并发6-10), 完成后跑 validate_framefeat.py")


if __name__ == "__main__":
    main()
