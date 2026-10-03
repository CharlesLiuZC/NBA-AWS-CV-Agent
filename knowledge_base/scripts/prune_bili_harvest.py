# -*- coding: utf-8 -*-
"""B站收割剪枝: 搜索词歧义(火箭=航天/独行侠=电影)混入离题视频, 按 NBA 相关度剪。
规则: 正文不含任一 NBA 信号词 → 移入 processed/bili_search_harvest_off/ (可复查, 不直删)。
"""
import sys, shutil, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import ROOT, log

SIGNALS = ["NBA", "篮球", "火箭队", "独行侠", "小牛", "申京", "杜兰特", "弗拉格", "戴维斯",
           "浓眉", "欧文", "克莱", "汤普森", "阿门", "赛季", "季后赛", "常规赛", "总冠军",
           "湖人", "勇士", "凯尔特人", "快船", "掘金", "雷霆", "森林狼", "太阳", "雄鹿",
           "扣篮", "三分球", "全明星", "选秀", "库里的球队", "灰熊", "国王", "马刺", "爵士",
           "公牛", "热火", "尼克斯", "76人", "篮网", "魔术", "步行者", "老鹰", "黄蜂",
           "猛龙", "鹈鹕", "开拓者", "奇才", "骑士", "活塞", "快艇"]


def main():
    d = ROOT / "processed" / "bili_search_harvest"
    off = ROOT / "raw" / "bili_harvest_off"  # raw/ 不进 corpus, 离题样本隔离可复查
    off.mkdir(parents=True, exist_ok=True)
    moved = kept = 0
    for p in sorted(d.glob("*.md")):
        text = p.read_text(encoding="utf-8")
        if not any(s in text for s in SIGNALS):
            shutil.move(str(p), off / p.name)
            moved += 1
        else:
            kept += 1
    log(f"[prune] kept={kept} moved_off={moved} -> {off}")


if __name__ == "__main__":
    main()
