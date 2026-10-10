# -*- coding: utf-8 -*-
"""无网络自检（cwd=agent/ 运行：python -m tests.test_offline）。"""
import json
from pathlib import Path

from commentator import settings
from commentator.tools import official_metric, query_events, replay_moment
from commentator.tools.similar_plays import _local_search
from commentator.agent import build_commentary_prompt, parse_narration
from commentator.runtime.http_server import handle_invocations


def main():
    bus = json.loads(Path(settings.ANNOT_BUS).read_text(encoding="utf-8"))
    assert len(bus["events"]) == 9, "fixture 事件数应为9"

    r = json.loads(query_events("make", 0, 1e9))
    assert r["count"] == 1 and r["events"][0]["actors"] == ["格林"], "make 过滤错误"

    r = json.loads(query_events("", 46, 60))
    assert r["count"] == 4, f"46-60s 应有4事件，得{r['count']}"

    r = json.loads(replay_moment(41.0, 2.0))
    assert r["game_state"]["home"]["score"] == 54
    assert any(e["type"] == "make" for e in r["events_in_window"])
    assert len(r["players_near_t"]) >= 2, "41s 附近应有球员轨迹"

    r = json.loads(official_metric("xFG%"))
    assert r["value"]["value"] == 0.538, "官方指标读取错误"
    r = json.loads(official_metric("不存在的指标"))
    assert r["value"] is None, "缺失指标必须返回 null（禁编造）"

    hits = _local_search("挡拆 申京", 2)
    assert hits and "挡拆" in hits[0]["text"], "本地相似检索失效"

    p = build_commentary_prompt(bus)
    assert "narrate_events" in p and "格林" in p

    assert parse_narration('前置```json\n[{"t":1,"text":"好"}]\n```后置') == [{"t": 1, "text": "好"}]
    assert parse_narration("没有数组") == []

    assert handle_invocations({}) == {"error": "'prompt' must be a non-empty string"}, "空 prompt 应报契约错误"
    assert handle_invocations({"prompt": "   "})["error"].startswith("'prompt'"), "空白 prompt 同样拒绝"

    from commentator import personality
    styles = personality.list_styles()
    assert len(styles) >= 4, f"风格包应≥4: {styles}"
    sys_p = personality.compose_system("humor.zh")
    assert "球场之声" in sys_p and "包袱" in sys_p, "SOUL+风格包应同时注入"
    try:
        personality.compose_system("不存在")
        raise AssertionError("未知风格应报错")
    except ValueError:
        pass
    vc = personality.voice_config("passionate.zh")
    assert "polly" in vc, "风格应有声音参数"

    # ── commentate 出口守门（gate_bus_narration）──
    from commentator.agent import gate_bus_narration
    ok_narr = [{"t": 41.0, "text": "火箭把比分拉开到54比51，格林这球提气！"},
               {"t": 41.6, "text": "申京这一挡卡得实，防守人绕不过来。"}]
    out, blocked = gate_bus_narration(ok_narr, bus)
    assert blocked == 0, f"有源比分不应拦截: {[o.get('_gate_reason') for o in out]}"
    no_jersey = [{"t": 41.6, "text": "火箭7号这一挡卡得实。"}]
    out, blocked = gate_bus_narration(no_jersey, bus)
    assert blocked == 1, "bus 无球衣号字段时『7号』必须拦截（X号须有源）"
    bus_with_jersey = json.loads(json.dumps(bus))
    bus_with_jersey["events"][0]["actors"] = ["火箭7"]
    out, blocked = gate_bus_narration(no_jersey, bus_with_jersey)
    assert blocked == 0, "actors 带球衣号字段时『7号』应放行"
    bad_narr = [{"t": 42.0, "text": "分差来到99比88，彻底打花了！"},
                {"t": 42.5, "text": "独行侠51比54还落后3分。"}]
    out, blocked = gate_bus_narration(bad_narr, bus)
    assert blocked >= 1, "无源比分必须拦截"
    assert any("_gate_reason" in o for o in out), "被拦句子应带原因痕迹"
    assert all(o["text"] for o in out), "降级句不得为空"
    rev_narr = [{"t": 43.0, "text": "火箭51比54还落后，得抓紧。"}]
    out, blocked = gate_bus_narration(rev_narr, bus)
    assert blocked == 1, "比分归属颠倒（火箭实为54）必须拦截"
    cn_jersey = [{"t": 3351.4, "text": "五号球员这一球也进！"}]
    out, blocked = gate_bus_narration(cn_jersey, bus)
    assert blocked == 1, "中文数字『五号』必须拦截（_NUM_PAT 盲区补拦）"
    real_bus = json.loads(Path(settings.ANNOT_BUS.replace("plays_b1_sample", "plays_0362da728ad6_real")).read_text(encoding="utf-8")) if Path(settings.ANNOT_BUS.replace("plays_b1_sample", "plays_0362da728ad6_real")).exists() else None
    if real_bus:
        conf_line = [{"t": 3352.637, "text": "这一投判定置信度 0.45，进没进再看。"}]
        out, blocked = gate_bus_narration(conf_line, real_bus)
        assert blocked == 1, "真实 run bus 无源 conf 数字必须拦截"
        assert out[0]["text"] == "出手了——看这球的弧线。", "拦截后应降级为事件类型句(shot)而非占位句"

    print("OFFLINE TESTS: all pass")


if __name__ == "__main__":
    main()
