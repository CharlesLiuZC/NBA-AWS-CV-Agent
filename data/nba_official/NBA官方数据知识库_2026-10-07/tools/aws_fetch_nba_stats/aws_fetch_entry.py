#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AWS SageMaker 入口:NBA 官方(stats.nba.com/cdn.nba.com)数据爬取 + Claude Sonnet 4.6 修复循环。

执行相位:
  P0 网络探针(stats.nba.com/cdn.nba.com 在 us-east-1 的可达性,对比本机封控实证)
  P1 赛季级数据集爬取(两队追踪数据全家桶)
  P2 从 leaguegamelog 找 HOU-DAL 交锋 → 逐场 box/track/hustle/shotchart/pbp
  P3 Claude 修复循环(≤6 轮):失败/空数据集 → Bedrock Converse 诊断 → 补丁(headers/url/
     params/skip)或补丁脚本(python 子进程) → 只重跑失败项
  P4 汇总:附件§4 长表合同(HOU/DAL 聚焦) + REPORT.md 验收报告

输出: /opt/ml/output/data/nba_stats_fetch/  (SageMaker 自动上传 S3)
  raw/ longform/ manifest.jsonl claude_sessions.jsonl REPORT.md
"""
import datetime as dt
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import crawler  # noqa: E402

OUT = Path(os.environ.get("NBA_FETCH_OUT", "/opt/ml/output/data/nba_stats_fetch"))
MODEL_ID = os.environ.get("NBA_FETCH_MODEL", "global.anthropic.claude-sonnet-4-6")
MAX_CLAUDE_ROUNDS = int(os.environ.get("NBA_FETCH_MAX_ROUNDS", "6"))
SESSIONS = OUT / "claude_sessions.jsonl"
# 兜底交锋:本机 api.nba.cn 全季日期迭代已实证的 4 场(leaguegamelog 被挡时用)
KNOWN_MATCHUPS = [
    {"gameId": "0022500160", "date": "2025-11-04", "matchup": "DAL @ HOU",
     "seasonType": "Regular Season"},
    {"gameId": "0022500356", "date": "2025-12-07", "matchup": "HOU @ DAL",
     "seasonType": "Regular Season"},
    {"gameId": "0022500491", "date": "2026-01-04", "matchup": "HOU @ DAL",
     "seasonType": "Regular Season"},
    {"gameId": "0022500701", "date": "2026-02-01", "matchup": "DAL @ HOU",
     "seasonType": "Regular Season"},
]


def ensure_curl_cffi():
    """Akamai 按 TLS 指纹拒 python 客户端(实证: us-east-1 直连 urllib 也超时/403)。
    curl_cffi impersonate=chrome 是社区标准解法,容器内联网 pip 装。"""
    try:
        from curl_cffi import requests  # noqa: F401
        log("curl_cffi 已可用")
        return True
    except ImportError:
        pass
    try:
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "curl_cffi"],
                           timeout=300, capture_output=True, text=True)
        from curl_cffi import requests  # noqa: F401
        log(f"curl_cffi 安装完成 rc={r.returncode}")
        return True
    except Exception as e:  # noqa: BLE001
        log(f"!! curl_cffi 不可用(退回 urllib,大概率被 Akamai 拒): {e}")
        return False

SYSTEM_PROMPT = """你是运行在 AWS us-east-1 SageMaker 容器内的爬虫修复工程师(Claude Sonnet 4.6)。
任务背景:为 NBA×AWS 黑客松抓取 NBA 官方 stats.nba.com / cdn.nba.com 数据(火箭 1610612745 vs
独行侠 1610612742,赛季 2025-26)。上游接口偶尔因 headers/参数/端点改名而 4xx 或返回空表。

你会收到:失败数据集清单(名称/URL/http状态/错误片段/原始响应前500字符)与已知成功样本。

只允许返回一个 JSON 对象(不要 markdown 代码块包裹),schema:
{
 "patches": [
   {"dataset": "名称",
    "action": "replace_url" | "update_params" | "update_headers" | "skip",
    "url": "新完整URL模板(仅 replace_url)",
    "params": {"k": "v"}(仅 update_params,整体替换),
    "headers": {"k": "v"}(仅 update_headers,合并覆盖)}
 ],
 "code_patch": null 或 {"file": "patch_RN.py",
   "code": "完整python文件,定义 def run(out_dir: str) -> dict,返回 {数据集名: ok布尔};该脚本可用 urllib 请求任意端点并把原始 JSON 写到 out_dir/raw/<数据集名>.json"},
 "note": "一句话诊断"
}
判断准则:
- 400 Invalid Parameter/Required → 修 params
- 401/403/超时 → TLS 指纹被 Akamai 拒:确认用 curl_cffi(容器已装,`from curl_cffi import requests`,
  `requests.get(url, headers=..., impersonate="chrome124")`)而非 urllib;headers 只需社区组合
  (UA/Referer=https://www.nba.com/stats//x-nba-stats-origin=stats/x-nba-stats-token=true)
- 404/endpoint 改名 → replace_url(stats.nba.com/stats/ 前缀;v2↔v3、leaguedash 命名差异都可能出现)
- 返回 200 但 resultSets 空 → 检查 PerMode/SeasonType 取值
- 端点确实已下线 → skip 并在 note 说明
不需要修的返回 {"patches": [], "code_patch": null, "note": "all good"}。"""


def log(msg):
    print(f"[{dt.datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def bedrock():
    import boto3
    return boto3.client("bedrock-runtime", region_name="us-east-1")


def ask_claude(failures, ok_sample, round_no):
    prompt = json.dumps({
        "round": round_no,
        "failed_datasets": failures,
        "successful_sample": ok_sample,
        "contract": "修复后由 harness 重跑,只重跑失败项;补丁脚本有 180s 超时。",
    }, ensure_ascii=False, indent=1)
    r = bedrock().converse(
        modelId=MODEL_ID,
        system=[{"text": SYSTEM_PROMPT}],
        messages=[{"role": "user", "content": [{"text": prompt}]}],
        inferenceConfig={"maxTokens": 4000, "temperature": 0.0})
    text = r["output"]["message"]["content"][0]["text"].strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:]
    usage = r.get("usage", {})
    return json.loads(text), prompt, usage


def apply_patches(datasets, plan):
    by_name = {d["name"]: d for d in datasets}
    for p in plan.get("patches") or []:
        name = p.get("dataset")
        d = by_name.get(name)
        if not d:
            log(f"  !! 补丁目标不存在: {name}")
            continue
        act = p.get("action")
        if act == "replace_url":
            d["url"] = p["url"]
        elif act == "update_params":
            d["params"] = p.get("params") or {}
        elif act == "update_headers":
            d["headers"].update(p.get("headers") or {})
        elif act == "skip":
            d["_skip"] = True
        log(f"  patch {name}: {act}")


def run_code_patch(cp, round_no, out_dir):
    """执行 Claude 写的补丁脚本(180s 超时,输出 JSON 到 patch_result_RN.json)。"""
    f = OUT / cp["file"]
    f.write_text(cp["code"], encoding="utf-8")
    resfile = OUT / f"patch_result_R{round_no}.json"
    code = (f"import json,sys;sys.path.insert(0,'{f.parent}');"
            f"import importlib.util as u;spec=u.spec_from_file_location('p','{f}');"
            f"m=u.module_from_spec(spec);spec.loader.exec_module(m);"
            f"json.dump(m.run('{out_dir}'),open('{resfile}','w'))")
    try:
        subprocess.run([sys.executable, "-c", code], timeout=180, check=False,
                       capture_output=True, text=True)
        return json.loads(resfile.read_text()) if resfile.exists() else {}
    except Exception as e:  # noqa: BLE001
        log(f"  !! 补丁脚本失败: {e}")
        return {}


def failure_context(results, limit=25):
    fails = []
    for name, r in results.items():
        if r.get("ok") or r.get("_skip"):
            continue
        ctx = {"dataset": name, "url": r["url"], "http": r["status"],
               "error": (r.get("error") or "")[:300]}
        raw = OUT / "raw" / f"{name}.json"
        if raw.exists():
            ctx["response_head"] = raw.read_text(encoding="utf-8", errors="replace")[:500]
        fails.append(ctx)
        if len(fails) >= limit:
            break
    return fails


def crawl_with_repair(datasets):
    todo = [d for d in datasets if not d.get("_skip")]
    results = crawler.run(todo, OUT)
    for round_no in range(1, MAX_CLAUDE_ROUNDS + 1):
        fails = {k: v for k, v in results.items() if not v.get("ok") and not v.get("_skip")}
        if not fails:
            log(f"P3 Claude 循环: 无失败,共 {len(results)} 数据集,轮次 {round_no - 1}")
            break
        log(f"P3 第 {round_no} 轮修复: 失败 {len(fails)} 项 → Claude({MODEL_ID})")
        try:
            ok_sample = {k: {"url": v["url"], "rows": v.get("n_rows")}
                         for k, v in results.items() if v.get("ok")}
            ok_sample = dict(list(ok_sample.items())[:5])
            plan, prompt, usage = ask_claude(failure_context(results), ok_sample)
        except Exception as e:  # noqa: BLE001
            log(f"  !! Claude 调用失败,中止循环: {e}")
            with SESSIONS.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"round": round_no, "error": str(e),
                                    "time": dt.datetime.now().isoformat()},
                                   ensure_ascii=False) + "\n")
            break
        apply_patches(datasets, plan)
        cp_res = {}
        if plan.get("code_patch"):
            cp_res = run_code_patch(plan["code_patch"], round_no, OUT)
        retry = [d for d in datasets
                 if not d.get("_skip") and not results.get(d["name"], {}).get("ok")]
        if retry:
            new = crawler.run(retry, OUT)
            for k, v in new.items():
                if v.get("ok"):
                    results[k] = v
            # 补丁脚本产出的 raw 文件也算数
            for k, ok in cp_res.items():
                if ok:
                    results[k] = results.get(k, {"url": "code_patch", "status": 200})
                    results[k].update({"ok": True, "n_rows": -1, "source": "code_patch"})
        with SESSIONS.open("a", encoding="utf-8") as f:
            f.write(json.dumps({
                "round": round_no, "failed_count": len(fails),
                "note": plan.get("note"), "patches": plan.get("patches"),
                "code_patch_file": (plan.get("code_patch") or {}).get("file"),
                "usage": usage, "prompt_head": prompt[:400],
                "time": dt.datetime.now().isoformat()}, ensure_ascii=False) + "\n")
    return results


def probe():
    log("P0 网络探针(本机 curl_cffi Chrome 指纹;注:AWS 数据中心 IP 已实证被 Akamai 黑洞)")
    out = {}
    probes = [
        ("stats_nba", "https://stats.nba.com/stats/leaguegamelog?" + crawler.make_qs(
            PlayerOrTeam="T"), dict(crawler.BASE_HEADERS)),
        ("cdn_nba", f"{crawler.CDN}/liveData/scoreboard/todaysScoreboard_00.json",
         dict(crawler.CDN_HEADERS)),
    ]
    for tag, url, hdrs in probes:
        try:
            spec = {"url": url, "qs": "", "params": {}, "headers": hdrs}
            # qs 已预拼进 url,清空避免二次拼接
            u, status, payload, err = crawler.fetch_one(spec, timeout=25, retries=1)
            ok = payload is not None
            out[tag] = f"HTTP {status}, ok={ok}" + (f" ERR {err}" if err else "")
        except Exception as e:  # noqa: BLE001
            out[tag] = f"ERR {type(e).__name__}: {str(e)[:150]}"
        log(f"  {tag}: {out[tag]}")
    (OUT / "network_probe.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def build_longform_houdal():
    """附件§4 长表合同:season/season_type/.../metric_name/metric_value/source_url/retrieved_at。
    从赛季级主表提取两队行 → 每(球员,指标)一行。"""
    import csv
    long_rows = []
    targets = [f for f in (OUT / "longform").glob("*.csv")
               if any(k in f.name for k in
                      ("players_base", "players_advanced", "pt_player_", "hustle_player",
                       "defend_player", "clutch_player", "lineups_advanced"))]
    for f in targets:
        name = f.stem
        with f.open(encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                team_id = str(row.get("TEAM_ID") or "")
                if team_id not in (crawler.HOU, crawler.DAL):
                    continue
                player = row.get("PLAYER_NAME") or row.get("GROUP_NAME") or ""
                pid = row.get("PLAYER_ID") or row.get("GROUP_ID") or ""
                mins = row.get("MIN") or row.get("GP") or ""
                for metric, value in row.items():
                    if metric in ("TEAM_ID", "PLAYER_ID", "PLAYER_NAME", "GROUP_NAME",
                                  "GROUP_ID", "TEAM_NAME", "TEAM_ABBREVIATION", "MIN", "GP",
                                  "CFID", "CFPARAMS", "NICKNAME"):
                        continue
                    long_rows.append({
                        "season": crawler.SEASON, "season_type": "Regular Season",
                        "game_date": "", "game_id": "", "team_id": team_id,
                        "team_name": row.get("TEAM_NAME") or row.get("TEAM_ABBREVIATION") or "",
                        "player_id": pid, "player_name": player, "minutes": mins,
                        "metric_name": f"{name}::{metric}", "metric_value": value,
                        "source_url": f"stats.nba.com/stats/{name}",
                        "retrieved_at": dt.datetime.now(dt.timezone.utc)
                        .strftime("%Y-%m-%dT%H:%M:%SZ")})
    out = OUT / "longform" / "houdal_tracking_longform.csv"
    if long_rows:
        with out.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(long_rows[0].keys()))
            w.writeheader()
            w.writerows(long_rows)
    return len(long_rows)


def report(results, matchups, n_long):
    ok = sum(1 for v in results.values() if v.get("ok"))
    lines = [
        "# NBA 官方数据爬取验收报告(AWS 通道)", "",
        f"完成时间(UTC): {dt.datetime.now(dt.timezone.utc).isoformat()}",
        f"数据集: {ok}/{len(results)} 成功",
        f"HOU-DAL 交锋: {len(matchups)} 场 "
        f"({', '.join(m['gameId'] + ' ' + m.get('date', '') for m in matchups)})",
        f"长表行数(houdal_tracking_longform.csv): {n_long}", "",
        "## 数据集明细", "",
        "| dataset | http | rows | 备注 |", "|---|---|---|---|",
    ]
    for name, r in sorted(results.items()):
        note = (r.get("error") or "")[:80].replace("|", "/")
        if r.get("source") == "code_patch":
            note = "Claude 补丁脚本产出"
        lines.append(f"| {name} | {r.get('status')} | {r.get('n_rows')} | {note} |")
    lines += ["", "## Claude 修复会话", "",
              (str(sum(1 for _ in SESSIONS.open(encoding="utf-8")))
               if SESSIONS.exists() else "0")
              + " 轮(详见 claude_sessions.jsonl)"]
    (OUT / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    log(f"输出目录 {OUT}")
    ensure_curl_cffi()
    probe()
    log("P1 赛季级数据集")
    datasets = crawler.season_datasets()
    results = crawl_with_repair(datasets)
    matchups = crawler.find_matchups(OUT)
    if not matchups:
        matchups = KNOWN_MATCHUPS
        log(f"P2 leaguegamelog 未拿到交锋,启用本机 api.nba.cn 实证兜底 {len(matchups)} 场")
    else:
        log(f"P2 交锋 {len(matchups)} 场: {[m['gameId'] for m in matchups]}")
    if matchups:
        game = crawler.game_datasets(matchups)
        r2 = crawl_with_repair(game)
        results.update(r2)
    log("P4 汇总")
    n_long = build_longform_houdal()
    report(results, matchups, n_long)
    log(f"完成: REPORT.md 已生成,长表 {n_long} 行")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        (OUT / "ENTRY_TRACEBACK.txt").write_text(traceback.format_exc(),
                                                 encoding="utf-8")
        raise
