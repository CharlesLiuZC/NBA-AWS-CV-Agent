# -*- coding: utf-8 -*-
"""L5 官方指标适配器：api.nba.cn「深度赛场」inside API → DATA_CONTRACT metrics。

实测数据结构（2026-10-02 探测，全部【本工作区实测】）：
- GET inside/game?date=YYYY-MM-DD → data.games[]：{gameId, homeTeamId/Name, awayTeamId/Name, status}
- GET inside/shot?gameId= → data.teams[2]：{teamId, shotQuality, realShotQuality, fgm, fga,
      shots[N]：{success:0|1, shotQuality:xFG}} —— **逐投 xFG 序列但无时间/球员锚点**（按时间序）
- GET inside/leader → data.{sdlDetail,mdsDetail,leDetail,dpgDetail}[5]：{playerId, playerFIName,
      value, gameId, gameDate, teamName, eventId}（四榜：投篮难度/多数据源?/Leverage/防守引力）
- GET inside/config → data.topShot[15]：带球员与 eventId 的高光投篮
- GET inside/def?gameId= → data=None（当前恒空，保留端点不依赖）

对齐策略（DATA_CONTRACT §7.2 来源瀑布的官方档）：
- 主路径：主办方 Portal 官方数据（若含时间戳 → 直接行查找，adapter 不介入）
- 本适配器 = 官方口径锚点 + 序列对齐兜底：
  ① 比赛定位：scoreboard OCR 得比分/时钟 → 在 game?date= 列表中锁定 gameId（或赛方直接给）
  ② 逐投对齐：CV 检出的 (make/miss, 估距) 序列 ↔ official shots[] 的 (success, shotQuality)
     模式匹配（48s 片段 1-3 投，用比分差分缩小区间后按命中模式对齐）
- 输出 src="official_cn_api"（与 DATA_CONTRACT §7.2 枚举一致），永不冒充 `official`（Portal 档）。
"""
from __future__ import annotations

import json
import time
import urllib.request
from dataclasses import dataclass, field
from typing import Optional

BASE = "https://api.nba.cn/nba-web/api/web/inside/"
HEADERS = {"Referer": "https://china.nba.cn/", "User-Agent": "Mozilla/5.0"}
TEAM_ID_HOU = 1610612752  # 休斯顿火箭
TEAM_ID_DAL = 1610612742  # 达拉斯独行侠


class OfficialAPIError(RuntimeError):
    pass


@dataclass
class TeamShotStats:
    team_id: int
    shot_quality: float          # 队均 xFG（官方口径）
    real_shot_quality: float     # 实际命中率
    fgm: int
    fga: int
    shots: list = field(default_factory=list)   # [{success, shotQuality}] 按时间序


@dataclass
class LeaderEntry:
    board: str       # sdl | mds | le | dpg
    player_id: int
    player_name: str
    value: float
    game_id: str
    game_date: str
    team_name: str


class OfficialMetricsAdapter:
    """api.nba.cn inside API 客户端（带 TTL 缓存 + 超时 + 只读）。"""

    def __init__(self, base_url: str = BASE, timeout: float = 12.0,
                 cache_ttl_s: float = 300.0):
        self.base = base_url.rstrip("/")
        self.timeout = timeout
        self.cache_ttl = cache_ttl_s
        self._cache: dict = {}   # url -> (ts, data)

    # ------------------------------------------------------------ transport
    def _get(self, path: str, params: str = "") -> dict:
        url = f"{self.base}/{path}" + (f"?{params}" if params else "")
        hit = self._cache.get(url)
        if hit and (time.time() - hit[0]) < self.cache_ttl:
            return hit[1]
        req = urllib.request.Request(url, headers=HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
        except Exception as e:  # 网络/解析异常统一封装
            raise OfficialAPIError(f"{path}: {type(e).__name__} {e}") from e
        if data.get("code") not in (0, None):
            raise OfficialAPIError(f"{path}: code={data.get('code')} msg={data.get('msg')}")
        self._cache[url] = (time.time(), data)
        return data

    # -------------------------------------------------------------- queries
    def get_games(self, date: str) -> list:
        """date='YYYY-MM-DD' → games 列表。"""
        return self._get("game", f"date={date}")["data"]["games"]

    def find_game(self, date: str, team_keyword: str) -> Optional[dict]:
        """按队名关键词（'火箭'/'独行侠'）在指定日期找比赛。"""
        for g in self.get_games(date):
            names = f"{g.get('awayTeamName', '')}{g.get('homeTeamName', '')}"
            if team_keyword in names:
                return g
        return None

    def get_shot(self, game_id: str) -> list:
        """gameId → [TeamShotStats×2]（主客队）。"""
        data = self._get("shot", f"gameId={game_id}")["data"]
        out = []
        for t in data.get("teams", []):
            out.append(TeamShotStats(
                team_id=t["teamId"], shot_quality=t["shotQuality"],
                real_shot_quality=t["realShotQuality"],
                fgm=t["fgm"], fga=t["fga"],
                shots=[{"success": s["success"], "shotQuality": s["shotQuality"]}
                       for s in t.get("shots", [])]))
        return out

    def get_leader(self) -> list:
        """→ [LeaderEntry×20]（四榜×5）。"""
        data = self._get("leader")["data"]
        out = []
        for board in ("sdlDetail", "mdsDetail", "leDetail", "dpgDetail"):
            for e in data.get(board, []):
                out.append(LeaderEntry(
                    board=board[:3], player_id=e["playerId"],
                    player_name=f'{e.get("playerFIName", "")}{e.get("playerLName", "")}'.strip(),
                    value=e["value"], game_id=e.get("gameId", ""),
                    game_date=e.get("gameDate", ""), team_name=e.get("teamName", "")))
        return out

    # ------------------------------------------------------- 序列对齐（核心）
    @staticmethod
    def align_shots(cv_shots: list, official_shots: list) -> list:
        """CV 检出投篮序列 ↔ 官方逐投序列的模糊对齐。

        Args:
            cv_shots: [{'make': bool, 'est_xfg': float|None}]（时间序，48s 片段 1-3 投）
            official_shots: [{'success': 0|1, 'shotQuality': float}]（整场 80-100 投）

        Returns:
            [{'cv_idx': i, 'official_idx': j, 'xFG': float, 'score': float}]
            —— score = 命中匹配(0/1) + xFG 一致性(0..1)，无解返回 []。

        算法：滑动窗口全搜（整场长度 <100，片段 ≤3 投，暴力可接受）：
        每个窗口位置打分 = mean(命中位匹配 + |est_xfg-shotQuality| 衰减)，
        取最高分窗口。est_xfg 缺失时只按命中位匹配。
        """
        if not cv_shots or not official_shots:
            return []
        n_cv = len(cv_shots)
        best, best_score = [], -1.0
        for start in range(0, len(official_shots) - n_cv + 1):
            window = official_shots[start:start + n_cv]
            scores = []
            for i, (cv, off) in enumerate(zip(cv_shots, window)):
                hit = 1.0 if bool(cv["make"]) == bool(off["success"]) else 0.0
                est = cv.get("est_xfg")
                if est is None:
                    scores.append(hit)
                else:
                    scores.append(0.6 * hit + 0.4 * max(0.0, 1 - abs(est - off["shotQuality"]) * 2))
            s = sum(scores) / n_cv
            if s > best_score:
                best_score = s
                best = [{"cv_idx": i, "official_idx": start + i,
                         "xFG": window[i]["shotQuality"],
                         "success": window[i]["success"],
                         "score": round(scores[i], 3)}
                        for i in range(n_cv)]
        return best if best_score > 0.5 else []

    # --------------------------------------------- DATA_CONTRACT metrics 输出
    @staticmethod
    def to_contract_xfg(aligned: list) -> list:
        """对齐结果 → DATA_CONTRACT metrics.xFG 条目（src='official_cn_api'）。"""
        return [{"event": None, "value": a["xFG"],
                 "src": "official_cn_api",
                 "src_ref": f"inside/shot shots[{a['official_idx']}]",
                 "align_score": a["score"]} for a in aligned]
