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

    print("OFFLINE TESTS: all pass")


if __name__ == "__main__":
    main()
