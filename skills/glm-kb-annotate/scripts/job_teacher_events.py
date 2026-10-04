# -*- coding: utf-8 -*-
"""Job A: 帧序列 → Teacher JSON(冠军核心八字段)。
输入: 帧目录(scene 关键帧) + 可选转写; 每隔 N 帧取窗(前后帧拼图), GLM-5.3-flash 产出:
{event, key_players, space_creator, gravity_creator, actual_action, alternatives, why, counterfactual}
输出: knowledge_base/processed/teacher_events/<目录名>/<帧名>.json (供 Qwen3-VL Student 训练/复盘)
"""
import sys, json, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from glm_client import chat, extract_json
sys.path.insert(0, r'D:/Desktop/NBA AWS/knowledge_base/scripts')
from common import ROOT, log

MODEL = "glm-5.3-flash"
OUT = ROOT / "processed" / "teacher_events"
SYSTEM = ("你是 NBA 战术 Teacher。只依据帧内可见事实(球衣号码/球队颜色/站位/球位置), 不臆测帧外信息。"
          "输出严格 JSON, 八字段: event(战术事件, 如 pick_and_roll/isolation/transition/zone_defense), "
          "key_players(参与球员, 用 主队#号/客队#号 或特征描述), space_creator(创造空间的球员数组), "
          "gravity_creator(吸引防守重力的球员数组), actual_action(实际选择), "
          "alternatives(可行替代选项数组[{option,probability}], 2-3 个), why(战术因果一句话), "
          "counterfactual(如果走替代选项会怎样, 一句话)。")

def annotate_window(frames, context=""):
    prompt = (f"以下是同一战术回合的 {len(frames)} 帧按时间顺序排列(进攻方向通常从左向右)。"
              f"{context}\n请输出该回合的 Teacher JSON(只输出 JSON):")
    imgs = frames[:3]  # 最多3帧拼图控成本
    txt = chat(MODEL, prompt, image_path=imgs[0], system=SYSTEM, temperature=0.1, max_tokens=1500)
    return extract_json(txt), txt

def main(frame_dir, limit=50, every=1):
    fd = pathlib.Path(frame_dir)
    frames = sorted(fd.glob("*.jpg")) + sorted(fd.glob("*.png"))
    if not frames:
        print("no frames"); return
    outd = OUT / fd.name
    outd.mkdir(parents=True, exist_ok=True)
    done = 0
    targets = frames[::every][:limit]
    for f in targets:
        out = outd / f"{f.stem}.json"
        if out.exists():
            continue
        try:
            j, raw = annotate_window([f])
            if j and j.get("event"):
                j["_frame"] = f.name
                j["_video"] = fd.name
                out.write_text(json.dumps(j, ensure_ascii=False, indent=1), encoding="utf-8")
                done += 1
                log(f"[ok] {f.name} {j.get('event', '')[:30]}")
            else:
                log(f"[skip] {f.name} 非JSON")
        except Exception as e:
            log(f"[FAIL] {f.name}: {repr(e)[:80]}")
        time.sleep(1.2)
    log(f"[DONE] {fd.name} annotated={done}")

if __name__ == "__main__":
    fd = sys.argv[1] if len(sys.argv) > 1 else None
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 50
    every = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    if fd:
        main(pathlib.Path(fd), limit, every)
    else:
        print("用法: python job_teacher_events.py <帧目录> [limit] [every]")
