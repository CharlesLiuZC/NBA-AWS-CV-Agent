"""BasketJEV-Base v1: shared System-1 policy brain for 10 logical agents.

Architecture (H800 训练规范 §16/§22):
  per-player temporal encoder (Transformer, shared weights across slots)
    -> per-frame entity tokens pooled over time
  graph/set attention over the 10 entities with relation-edge bias and
     visibility masking (attention is structurally blocked to invisible
     entities)
  fusion (actor-conditioned) -> heads:
     action  : 4-way (shoot/pass/drive/hold)
     target  : 9 other-slot logits (trained only on teammate slots)
     traj    : future 1s xy for the actor slot
     value   : scalar EPV proxy
     recon   : masked-motion reconstruction head (pretraining)

All normalization uses fixed physical constants (no dataset statistics ->
no normalization leakage possible).

Input contract (from basketjev.data.decision_samples):
  X    [B, 10, 21, 14]
  R    [B, 9, 21, 7]
  mask [B, 10], vis [B, 9]
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional

import math
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as Fn

COURT_X, COURT_Y = 94.0, 50.0
V_MAX, A_MAX, SPEED_MAX = 35.0, 80.0, 35.0
SHOT_CLOCK_MAX = 24.0
GAME_CLOCK_MAX = 720.0


@dataclass
class BasketJEVConfig:
    in_feat: int = 14
    rel_feat: int = 7
    hidden_dim: int = 384
    temporal_layers: int = 6
    graph_layers: int = 3
    num_heads: int = 8
    dropout: float = 0.1
    n_slots: int = 10
    hist_frames: int = 21
    fut_frames: int = 10
    n_actions: int = 4
    max_players_id: int = 600   # player-id embedding table (2015-16 league)
    # ablation switches (v2 §66): structurally disable one module at a time
    no_visibility: bool = False   # feed all-visible (bypass attention cone)
    no_graph: bool = False        # skip graph/set attention layers
    # V3-B: full-matrix court-relation edge bias (basketball pair features)
    court_edges: bool = False

    def to_dict(self):
        return asdict(self)


class TemporalEncoder(nn.Module):
    """Shared-weight per-slot transformer over the 21-frame history."""

    def __init__(self, cfg: BasketJEVConfig):
        super().__init__()
        self.cfg = cfg
        self.input_proj = nn.Linear(cfg.in_feat, cfg.hidden_dim)
        self.pos_embed = nn.Parameter(torch.randn(1, cfg.hist_frames,
                                                  cfg.hidden_dim) * 0.02)
        layer = nn.TransformerEncoderLayer(
            d_model=cfg.hidden_dim, nhead=cfg.num_heads,
            dim_feedforward=4 * cfg.hidden_dim, dropout=cfg.dropout,
            batch_first=True, norm_first=True, activation="gelu")
        self.blocks = nn.TransformerEncoder(layer, num_layers=cfg.temporal_layers)

    def forward(self, x: torch.Tensor, pad_mask: torch.Tensor) -> torch.Tensor:
        # x: [B, S, T, F] -> encode each slot's temporal stream (shared weights)
        B, S, T, F = x.shape
        h = self.input_proj(x.reshape(B * S, T, F)) + self.pos_embed[:, :T]
        pad = (pad_mask.reshape(B * S, 1)
               .expand(-1, T).reshape(B * S, T).to(torch.bool))
        h = self.blocks(h, src_key_padding_mask=~pad)
        return h.reshape(B, S, T, -1)


class GraphAttentionLayer(nn.Module):
    """Multi-head attention over entity tokens with additive edge bias.

    Attention logits: QK^T/sqrt(d) + phi(e_ij); invisible entities receive
    a large negative bias so no information flows from them to the actor.
    """

    def __init__(self, cfg: BasketJEVConfig):
        super().__init__()
        self.cfg = cfg
        d = cfg.hidden_dim
        self.qkv = nn.Linear(d, 3 * d)
        self.proj = nn.Linear(d, d)
        self.edge_mlp = nn.Sequential(
            nn.Linear(cfg.rel_feat, d), nn.GELU(), nn.Linear(d, cfg.num_heads))
        self.norm1 = nn.LayerNorm(d)
        self.norm2 = nn.LayerNorm(d)
        self.ffn = nn.Sequential(nn.Linear(d, 4 * d), nn.GELU(),
                                 nn.Linear(4 * d, d), nn.Dropout(cfg.dropout))
        self.norm_e = nn.LayerNorm(cfg.rel_feat)
        # V3-B court edge channel (created lazily only when used)
        self.court_mlp = None
        self.norm_court = None

    def enable_court_edges(self, court_feat_dim: int):
        d = self.cfg.hidden_dim
        self.court_mlp = nn.Sequential(
            nn.Linear(court_feat_dim, d), nn.GELU(),
            nn.Linear(d, self.cfg.num_heads)).to(
            next(self.parameters()).device)
        self.norm_court = nn.LayerNorm(court_feat_dim).to(
            next(self.parameters()).device)

    def forward(self, h: torch.Tensor, edges: torch.Tensor,
                vis: torch.Tensor, court: torch.Tensor = None) -> torch.Tensor:
        # h: [B, S, D]; edges: [B, 9, 7] actor-row rel feats; vis: [B, 9]
        # court: [B, S, S, K] full-matrix pair features (V3-B, optional)
        B, S, D = h.shape
        H = self.cfg.num_heads
        qkv = self.qkv(h).reshape(B, S, 3, H, D // H).permute(2, 0, 3, 1, 4)
        q, k, v = qkv[0], qkv[1], qkv[2]           # [B, H, S, d]

        bias = torch.zeros(B, H, S, S, device=h.device, dtype=q.dtype)
        e = self.edge_mlp(self.norm_e(edges))      # [B, 9, H]
        bias[:, :, 0, 1:] = e.permute(0, 2, 1)
        if court is not None and self.court_mlp is not None:
            c = self.court_mlp(self.norm_court(court))      # [B,S,S,H]
            bias = bias + c.permute(0, 3, 1, 2)
        # visibility: block invisible others from the actor's attention row
        # (slot 0 = self stays attendable)
        inv = (~vis.to(torch.bool)).reshape(B, 1, 1, S - 1)
        block = torch.cat([torch.zeros_like(inv[:, :, :, :1]), inv], dim=3)
        bias = bias.masked_fill(block, -1e4)

        att = Fn.scaled_dot_product_attention(
            q, k, v, attn_mask=bias)               # [B, H, S, d]
        att = att.permute(0, 2, 1, 3).reshape(B, S, D)
        h = self.norm1(h + self.proj(att))
        h = self.norm2(h + self.ffn(h))
        return h


class BasketJEV(nn.Module):
    def __init__(self, cfg: Optional[BasketJEVConfig] = None):
        super().__init__()
        self.cfg = cfg or BasketJEVConfig()
        c = self.cfg
        self.temporal = TemporalEncoder(c)
        self.graph = nn.ModuleList([GraphAttentionLayer(c)
                                    for _ in range(c.graph_layers)])
        self.time_attn = nn.Linear(c.hidden_dim, 1)  # attention pooling over T
        if c.court_edges:
            from basketjev.relations.court_geometry import CourtEdgeFeatures
            self.court_feats = CourtEdgeFeatures()
            for layer in self.graph:
                layer.enable_court_edges(13)
        else:
            self.court_feats = None
        self.fusion = nn.Sequential(
            nn.Linear(2 * c.hidden_dim, c.hidden_dim), nn.GELU(),
            nn.Dropout(c.dropout))
        self.action_head = nn.Linear(c.hidden_dim, c.n_actions)
        self.target_head = nn.Linear(2 * c.hidden_dim, 1)  # per-other score
        self.traj_head = nn.Linear(c.hidden_dim, c.fut_frames * 2)
        self.value_head = nn.Linear(c.hidden_dim, 1)
        self.recon_head = nn.Linear(c.hidden_dim, c.in_feat)
        self.player_embed = nn.Embedding(c.max_players_id + 1, 32, padding_idx=0)
        self.pid_proj = nn.Linear(c.in_feat + 32, c.in_feat)

    # -- fixed-constant feature scaling (no dataset stats, no leakage);
    #    NaN in raw features (missing frames / shot clock off) -> 0 --
    @staticmethod
    def normalize_x(x: torch.Tensor) -> torch.Tensor:
        x = torch.nan_to_num(x.clone(), nan=0.0, posinf=0.0, neginf=0.0)
        x[..., 0] = x[..., 0] / COURT_X
        x[..., 1] = x[..., 1] / COURT_Y
        x[..., 2] = x[..., 2] / V_MAX
        x[..., 3] = x[..., 3] / V_MAX
        x[..., 4] = x[..., 4] / SPEED_MAX
        # 5,6 heading sin/cos already in [-1,1]
        x[..., 7] = torch.nan_to_num(x[..., 7], nan=0.0) / COURT_X
        x[..., 8] = torch.nan_to_num(x[..., 8], nan=0.0) / COURT_Y
        x[..., 9] = torch.nan_to_num(x[..., 9], nan=0.0) / 13.0   # ball z ft
        # 10 has_ball already 0/1
        x[..., 11] = torch.nan_to_num(x[..., 11], nan=50.0) / 100.0  # rim dist
        x[..., 12] = (torch.nan_to_num(x[..., 12], nan=SHOT_CLOCK_MAX)
                      / SHOT_CLOCK_MAX).clamp(0, 1.2)
        x[..., 13] = (torch.nan_to_num(x[..., 13], nan=GAME_CLOCK_MAX)
                      / GAME_CLOCK_MAX)
        return x

    @staticmethod
    def normalize_r(r: torch.Tensor) -> torch.Tensor:
        r = torch.nan_to_num(r.clone(), nan=0.0, posinf=0.0, neginf=0.0)
        r[..., 0] = r[..., 0] / COURT_X
        r[..., 1] = r[..., 1] / COURT_Y
        r[..., 2] = r[..., 2] / (2 * V_MAX)
        r[..., 3] = r[..., 3] / (2 * V_MAX)
        r[..., 4] = r[..., 4] / COURT_X
        return r

    def forward(self, X, R, mask, vis, player_ids=None,
                mask_frac: float = 0.0, rng=None):
        """Returns dict of head outputs.

        X [B,S,T,F], R [B,S-1,T,7], mask [B,S], vis [B,S-1],
        player_ids [B,S] long (0 = unknown -> no embedding)
        mask_frac: pretraining masked-motion fraction in [0,1)
        """
        B, S, T, F = X.shape
        x = self.normalize_x(X)
        r = self.normalize_r(R)
        if self.cfg.no_visibility:
            vis = torch.ones_like(vis)

        if player_ids is not None:
            pid = player_ids.clamp(0, self.cfg.max_players_id)
            emb = self.player_embed(pid)                    # [B,S,32]
            x = self.pid_proj(torch.cat(
                [x, emb.unsqueeze(2).expand(B, S, T, 32)], dim=-1))

        # masked-motion pretraining: drop random (slot,frame) tokens
        keep_token = torch.ones(B, S, T, device=x.device)
        if mask_frac > 0:
            keep = (torch.rand(B, S, T, device=x.device) >= mask_frac)
            keep_token = keep.float()
            x = x * keep_token.unsqueeze(-1)

        h = self.temporal(x, mask)                           # [B,S,T,D]
        # temporal attention pooling -> entity tokens
        w = torch.softmax(self.time_attn(h), dim=2)          # [B,S,T,1]
        ent = (h * w).sum(dim=2)                             # [B,S,D]

        r_last = r[:, :, -1, :]                              # [B,9,7]
        court = (self.court_feats(X).to(h.dtype)
                 if self.court_feats is not None else None)
        if not self.cfg.no_graph:
            for layer in self.graph:
                ent = layer(ent, r_last, vis, court=court)

        actor = ent[:, 0]                                    # [B,D]
        # target head consumes actor + each other entity
        others = ent[:, 1:]                                  # [B,9,D]
        tgt_in = torch.cat([actor.unsqueeze(1).expand(B, S - 1, -1), others], -1)
        fused = self.fusion(torch.cat([actor, ent.mean(dim=1)], dim=-1))

        out = {
            "action_logits": self.action_head(fused),        # [B,4]
            "target_logits": self.target_head(tgt_in).squeeze(-1),  # [B,9]
            "traj": self.traj_head(actor).reshape(B, self.cfg.fut_frames, 2),
            "value": self.value_head(fused).squeeze(-1),     # [B]
        }
        if mask_frac > 0:
            out["recon"] = self.recon_head(h)                # [B,S,T,F]
            out["keep_token"] = keep_token
        return out

    def param_count(self) -> int:
        return sum(p.numel() for p in self.parameters())
