---
domain: A_literature
source: arXiv
url: http://arxiv.org/abs/2607.21267v1
license: arXiv (开放获取摘要)
title: BasketEvent: Understanding Who Did What and When in Basketball Videos
---

# BasketEvent: Understanding Who Did What and When in Basketball Videos

- arXiv: http://arxiv.org/abs/2607.21267v1
- 作者: Yu Zhang, Jiayuan Rao, Haoning Wu, Weidi Xie
- 发布: 2026-07-23
- 分类: cs.AI

## 摘要

Comprehensive basketball video understanding requires resolving not only what event occurs, but also who is responsible and when the key evidence appears. However, exist- ing methods typically treat spatial perception and semantic recognition as isolated tasks, failing to ground events to individual players or pinpoint their temporal boundaries within complex collective dynamics. To bridge this gap, we introduce BasketEvent, a player- centric basketball event understanding dataset curated from real NBA broadcasts. In BasketEvent, event labels are grounded to the responsible players, and a manually an- notated subset of 1,000 samples with precise event intervals is provided to evaluate tem- poral evidence localization. Based on this data, we propose PlayNet, a player-centric reasoning framework that maps basketball videos to player-level event predictions with temporal evidence. Concretely, PlayNet tracks key entities, associates player identities, and reasons about events by modeling player-player, player-ball, and global court inter- actions, while aggregating sparse temporal evidence via gated pooling. Extensive experi- ments demonstrate that PlayNet significantly outperforms representative video-level and crop-based baselines, proving the superiority of player-centric modeling for fine-grained sports video understanding. Our data, code, and models will be made publicly available.
