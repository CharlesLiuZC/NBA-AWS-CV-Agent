"""10-player batch runtime: one forward -> ten agent policies (v2 §72).

Consumes DecisionSample-shaped tensors (the SportVU-trained contract);
the target-domain WorldState adapter maps the project's Canonical
WorldState (worldstate.jsonl) into the same shape separately — BasketJEV
never bypasses the WorldState fact layer.

Outputs per player slot: action scores (relative scores, NOT calibrated
probabilities), pass-target scores, value estimate, visibility summary.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import torch

from basketjev.model import BasketJEV, BasketJEVConfig
from basketjev.train.common import load_checkpoint

ACTION_NAMES = ["shoot", "pass", "drive", "hold"]


@dataclass
class PlayerDecision:
    player_id: int
    action_scores: Dict[str, float]
    top_action: str
    pass_target_slot: Optional[int]
    pass_target_scores: List[float]
    value: float
    visible_slots: List[int]

    def to_dict(self):
        return {
            "player_id": self.player_id,
            "action_scores": self.action_scores,
            "top_action": self.top_action,
            "pass_target_slot": self.pass_target_slot,
            "pass_target_scores": [round(s, 4) for s in self.pass_target_scores],
            "value": round(self.value, 4),
            "visible_slots": self.visible_slots,
            "score_type": "relative_score_uncalibrated",
        }


def _rotate_actors(X, R, mask, vis):
    """Build the all-actor batch: every slot takes a turn as slot-0 actor.

    X [B,10,21,F], R [B,9,21,7] (others w.r.t. current slot-0), vis [B,9].
    Returns X_rot [B*10,...], R_rot, mask_rot, vis_rot where row b*10+s has
    slot s rotated to position 0 (relation features + visibility recomputed
    from the rotated geometry).
    """
    B, S, T, F = X.shape
    team = R[:, :, 0, 5]                       # [B,9] same_team of others
    dev = X.device
    X_rot = torch.zeros(B * S, S, T, F, device=dev)
    R_rot = torch.zeros(B * S, S - 1, T, R.shape[-1], device=dev)
    mask_rot = torch.zeros(B * S, S, device=dev)
    vis_rot = torch.zeros(B * S, S - 1, device=dev)
    for b in range(B):
        slots = list(range(S))
        teams = [1.0] + team[b].tolist()       # actor team = 1 baseline
        for s in slots:
            perm = [s] + [k for k in slots if k != s]
            X_rot[b * S + s] = X[b, perm]
            mask_rot[b * S + s] = mask[b, perm]
            rel_x = X_rot[b * S + s, 1:, :, 0] - X_rot[b * S + s, 0:1, :, 0]
            rel_y = X_rot[b * S + s, 1:, :, 1] - X_rot[b * S + s, 0:1, :, 1]
            rel_vx = X_rot[b * S + s, 1:, :, 2] - X_rot[b * S + s, 0:1, :, 2]
            rel_vy = X_rot[b * S + s, 1:, :, 3] - X_rot[b * S + s, 0:1, :, 3]
            dist = torch.hypot(rel_x, rel_y)
            same = torch.tensor([[1.0 if teams[k] == teams[s] else 0.0]
                                 for k in perm[1:]], device=dev)
            hs = X_rot[b * S + s, 0, -1, 5:7]  # actor heading sin/cos at T0
            rel0 = X_rot[b * S + s, 1:, -1, :2] - X_rot[b * S + s, 0, -1, :2]
            d0 = torch.clamp(torch.norm(rel0, dim=-1, keepdim=False), min=1e-6)
            dot = (rel0[:, 0] * hs[1] + rel0[:, 1] * hs[0]) / d0
            v = ((dot > 0.0) | (d0 < 6.0)) & (d0 < 45.0)
            vf = v.float()
            R_rot[b * S + s] = torch.stack(
                [rel_x, rel_y, rel_vx, rel_vy, dist,
                 same.unsqueeze(-1).expand(-1, T), vf.unsqueeze(-1).expand(-1, T)], dim=-1)
            vis_rot[b * S + s] = vf
    return X_rot, R_rot, mask_rot, vis_rot


class BasketJEVRuntime:
    """Batched 10-agent inference; one model.forward per frame batch."""

    def __init__(self, checkpoint: Path, device: str = "cuda",
                 cfg: Optional[BasketJEVConfig] = None):
        self.device = device
        self.model = BasketJEV(cfg or BasketJEVConfig()).to(device)
        ck = load_checkpoint(checkpoint, self.model, map_location=device)
        self.model.eval()
        self.checkpoint = str(checkpoint)
        self.model_version = f"basketjev-base-v1+{Path(checkpoint).stem[:12]}"

    @torch.no_grad()
    def infer_all_actors(self, X, R, mask, vis, player_ids=None
                         ) -> List[List[PlayerDecision]]:
        """True 10-agent mode: every on-court player gets its own policy.

        Rotates each slot into the actor position (own visibility cone),
        then runs a single forward over the B*10 rotated batch.
        """
        B, S = X.shape[0], X.shape[1]
        X_rot, R_rot, mask_rot, vis_rot = _rotate_actors(X, R, mask, vis)
        out = self._forward(X_rot, R_rot, mask_rot, vis_rot)
        probs = out["action_logits"].float().softmax(-1).cpu().numpy()
        tgt = out["target_logits"].float().cpu().numpy()
        val = out["value"].float().cpu().numpy()
        results: List[List[PlayerDecision]] = []
        for b in range(B):
            decs = []
            for s in range(S):
                if mask[b, s] <= 0:
                    continue
                scores = {ACTION_NAMES[k]: round(float(probs[b * S + s, 0, k]), 4)
                          for k in range(len(ACTION_NAMES))}
                tgt_scores = tgt[b * S + s].tolist()
                decs.append(PlayerDecision(
                    player_id=int(player_ids[b][s]) if player_ids is not None else s,
                    action_scores=scores,
                    top_action=ACTION_NAMES[int(probs[b * S + s, 0].argmax())],
                    pass_target_slot=int(np.argmax(tgt_scores)),
                    pass_target_scores=[round(float(v), 4) for v in tgt_scores],
                    value=float(val[b * S + s]),
                    visible_slots=[int(i) for i in np.flatnonzero(vis_rot[b * S + s] > 0)]))
            results.append(decs)
        return results

    def _forward(self, X, R, mask, vis):
        X = X.to(self.device); R = R.to(self.device)
        mask = mask.to(self.device); vis = vis.to(self.device)
        with torch.autocast("cuda", dtype=torch.bfloat16,
                            enabled=self.device.startswith("cuda")):
            return self.model(X, R, mask, vis)

    @torch.no_grad()
    def latency_benchmark(self, X, R, mask, vis, n_warmup: int = 10,
                          n_iter: int = 100) -> Dict[str, float]:
        """p50/p90/p99 latency (ms) for a 10-agent possession batch."""
        import time
        for _ in range(n_warmup):
            self.infer_all_actors(X, R, mask, vis)
        torch.cuda.synchronize()
        ts = []
        for _ in range(n_iter):
            t0 = time.perf_counter()
            self.infer_all_actors(X, R, mask, vis)
            torch.cuda.synchronize()
            ts.append((time.perf_counter() - t0) * 1000)
        ts = sorted(ts)
        vram = torch.cuda.max_memory_allocated() / 2**30 if torch.cuda.is_available() else 0
        return {
            "p50_ms": round(ts[len(ts) // 2], 2),
            "p90_ms": round(ts[int(len(ts) * 0.9)], 2),
            "p99_ms": round(ts[min(len(ts) - 1, int(len(ts) * 0.99))], 2),
            "vram_gb": round(vram, 2),
            "model_version": self.model_version,
        }
