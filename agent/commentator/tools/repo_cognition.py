# -*- coding: utf-8 -*-
"""repo_cognition — 仓库认知索引(AOCI)检索:架构/模块/职责/契约类问题的读取路径。

数据源: 仓库根 aoci.code.txt / aoci.meta.txt(随 Git 版本化,365+ Entry)。
本地 Agent 直读文件;AWS 侧同名 Lambda(aws/tool-lambdas/repo_cognition.py)
读站点桶 bus/default/aoci.*.txt(部署时同步,见该文件头)。
话语纪律: 返回的是代码结构事实(AOCI 索引),不含比赛运行数据。
"""
import json

from ..compat import tool

from .. import settings

_VOL = settings.REPO_ROOT / "aoci.code.txt"
_META = settings.REPO_ROOT / "aoci.meta.txt"


def search_entries(entries_text: str, query: str, max_results: int = 8) -> list:
    """纯函数: 关键词打分检索 Entry 行(测试直接用,不碰文件/总线)。

    打分: query 按空白/顿号/逗号切词,Entry 行命中一个词 +1(大小写不敏感);
    并列返回所属目录段(最近的 ===...=== 头)。
    """
    kws = [k.lower() for k in
           (query.replace("，", " ").replace("、", " ").replace(",", " ")).split() if k]
    if not kws:
        return []
    out, cur_dir = [], ""
    for line in entries_text.splitlines():
        s = line.strip()
        if s.startswith("===") and s.endswith("==="):
            cur_dir = s.strip("= ")
            continue
        if ": F:" not in s:
            continue
        low = s.lower()
        score = sum(1 for k in kws if k in low)
        if score:
            out.append({"file": s.split("[", 1)[0], "dir": cur_dir,
                        "score": score, "entry": s})
    out.sort(key=lambda r: -r["score"])
    return out[:max_results]


def _hint(entries_text: str) -> list:
    dirs = [l.strip("= ") for l in entries_text.splitlines()
            if l.startswith("===")][:24]
    return dirs


@tool
def repo_cognition(query: str, max_results: int = 8) -> str:
    """检索仓库认知索引(AOCI):按关键词查模块职责/强关系/接口/约束。

    用于回答"这个仓库/模块是干什么的、改哪里、依赖谁"类架构问题。
    返回条目 = 路径[标签]: F:职责 | R:强关系 | A:接口 | S:非显然约束。

    Args:
        query: 关键词(空格/顿号分隔多词,如 "state_builder 唯一 writer")
        max_results: 最多返回条数(默认8)
    """
    if not _VOL.exists():
        return json.dumps({"source": "aoci", "error": "aoci.code.txt 不存在(索引未建或未随仓库分发)"},
                          ensure_ascii=False)
    text = _VOL.read_text(encoding="utf-8")
    hits = search_entries(text, query, max_results)
    resp = {"source": "aoci.code.txt", "query": query, "count": len(hits), "entries": hits}
    if not hits:
        resp["hint"] = "无命中;可换模块级关键词(如 court/state_builder/AgentCore/mm/gold)或查目录清单"
        resp["dirs"] = _hint(text)
    if _META.exists():
        resp["index_tokens_hint"] = "完整索引经 aoci_overview 分块交付;本工具是局部检索入口"
    return json.dumps(resp, ensure_ascii=False)
