"""CourtRelationEdge (V3-B): differentiable basketball pair features.

All features derive from the raw X tensor [B,S,T,F] (T<=T0 window) — no
dataset rebuild needed, no future information possible (X is already the
causally-sliced window). Computes the full 10x9 directed-pair matrix used
as attention bias in the graph layers.

Feature list (K=13, per ordered pair i->j):
  0  dist                distance / 47ft
  1  bearing_cos         direction i->j vs attack axis
  2  bearing_sin
  3  closing_speed       radial relative velocity toward each other /35
  4  lateral_speed       tangential relative velocity /35
  5  heading_delta_sin   sin(heading_j - heading_i) at T0
  6  depth_diff          x_j - x_i (attack depth) /94
  7  rim_align_i         is j roughly on the i->rim line (defender in path)
  8  time_to_closeout    dist / max(closing, 0.5) clipped /8s
  9  rim_dist_diff       (rim_j - rim_i)/50
 10  pressure_proxy      1/(1+dist/6ft)
 11  rel_speed           |v_j - v_i| /35
 12  pers_dist_mean      mean distance over the 2s window /47 (persistence)
"""

from __future__ import annotations

import torch
import torch.nn as nn

RIM = (94.0, 25.0)


class CourtEdgeFeatures(nn.Module):
    """Vectorized (no Python loops) pair feature computation."""

    def forward(self, X: torch.Tensor) -> torch.Tensor:
        # X: [B, S, T, F] raw (un-normalized) feature tensor
        B, S, T, F = X.shape
        last = X[:, :, -1, :]
        pos = last[..., 0:2]                       # [B,S,2]
        vel = last[..., 2:4]
        hsin, hcos = last[..., 5], last[..., 6]
        rim_d = last[..., 11]

        rel = pos.unsqueeze(2) - pos.unsqueeze(1)  # [B,S,S,2]  rel[b,i,j] = p_j - p_i
        dist = rel.norm(dim=-1, keepdim=True).clamp(min=1e-6)     # [B,S,S,1]
        bearing = rel / dist

        rvel = vel.unsqueeze(2) - vel.unsqueeze(1)                # [B,S,S,2]
        closing = -(rvel * bearing).sum(-1, keepdim=True)
        lateral = (rvel[..., 0] * bearing[..., 1]
                   - rvel[..., 1] * bearing[..., 0]).unsqueeze(-1)
        rel_speed = rvel.norm(dim=-1, keepdim=True)

        # heading delta sin at T0: sin(hj - hi)
        hds = (hsin.unsqueeze(2) * hcos.unsqueeze(1)
               - hcos.unsqueeze(2) * hsin.unsqueeze(1)).unsqueeze(-1)

        depth = rel[..., 0:1]

        # defender-in-path: cos(angle between i->j and i->rim)
        rim_vec = torch.tensor([RIM[0], RIM[1]], device=X.device) - pos  # [B,S,2]
        rim_n = rim_vec.norm(dim=-1, keepdim=True).clamp(min=1e-6)
        rim_hat = rim_vec / rim_n
        align = (bearing * rim_hat.unsqueeze(2)).sum(-1, keepdim=True)

        ttc = dist / closing.clamp(min=0.5)
        rim_diff = (rim_d.unsqueeze(2) - rim_d.unsqueeze(1)).unsqueeze(-1)
        pressure = 1.0 / (1.0 + dist / 6.0)

        # persistence: mean |p_j - p_i| over the window
        win_pos = X[..., 0:2]                                       # [B,S,T,2]
        wrel = win_pos.unsqueeze(2) - win_pos.unsqueeze(1)          # [B,S,S,T,2]
        pers = wrel.norm(dim=-1).mean(dim=-1, keepdim=True)         # [B,S,S,1]

        feats = torch.cat([
            dist / 47.0,
            bearing[..., 0:1],
            bearing[..., 1:2],
            closing / 35.0,
            lateral / 35.0,
            hds,
            depth / 94.0,
            align,
            (ttc / 8.0).clamp(0.0, 3.0),
            rim_diff / 50.0,
            pressure,
            rel_speed / 35.0,
            pers / 47.0,
        ], dim=-1)                                                  # [B,S,S,13]
        return torch.nan_to_num(feats, nan=0.0, posinf=0.0, neginf=0.0)
