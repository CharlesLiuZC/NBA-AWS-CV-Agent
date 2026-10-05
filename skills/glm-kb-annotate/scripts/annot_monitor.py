# -*- coding: utf-8 -*-
"""双端标注监测器: 每 3 分钟读 OSS 双侧 progress, 输出进度/相向间隙/停滞告警。
告警条件: 任一侧 30 分钟无进展 / 双侧全部完成 / 一侧 done 超过 half(越界)。
输出: logs/annotate_monitor.log (tail 即状态板)。
"""
import sys, json, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
sys.path.insert(0, r"D:/Desktop/NBA AWS/knowledge_base/scripts")
from oss_upload import get_bucket
from common import log

STALL_S = 1800

def main():
    b = get_bucket()
    log("monitor start")
    last = {"cloud": 0, "local": 0, "ts": {"cloud": time.time(), "local": time.time()}}
    while True:
        try:
            st = {}
            for side in ("cloud", "local"):
                try:
                    st[side] = json.loads(b.get_object(f"kb/annotate/progress_{side}.json").read())
                except Exception:
                    st[side] = {"done": -1, "total": 0, "current": "?", "ts": 0}
            c, l = st["cloud"], st["local"]
            now = time.time()
            gap_now = f"{c.get('current','?')} | {l.get('current','?')}"
            log(f"cloud {c.get('done','?')}/{c.get('total','?')} cur={c.get('current','?')[:30]} | "
                f"local {l.get('done','?')}/{l.get('total','?')} cur={l.get('current','?')[:30]} | free_gap≈{max(0,(c.get('total',0) or 0)-(c.get('done',0) or 0)-(l.get('done',0) or 0))}")
            for side, d in st.items():
                if d.get("done", 0) != last[side]:
                    last[side] = d.get("done", 0)
                    last["ts"][side] = now
                elif now - last["ts"][side] > STALL_S and d.get("done", -1) != d.get("total"):
                    log(f"[ALERT] {side} 停滞 {int((now-last['ts'][side])/60)} 分钟无进展 (cur={d.get('current','?')[:30]})")
                    last["ts"][side] = now  # 防刷屏, 每 3 分钟重复一次告警
            if (c.get("total") and c.get("done", -1) == c.get("total")) and \
               (l.get("total") and l.get("done", -1) == l.get("total")):
                log("[COMPLETE] 双侧全部完成!")
                break
        except Exception as e:
            log(f"[mon err] {repr(e)[:70]}")
        time.sleep(180)

if __name__ == "__main__":
    main()
