---
domain: A_literature
source: arXiv
url: http://arxiv.org/abs/2608.29563v1
license: arXiv (开放获取摘要)
title: HoopMind: A Real-Time Neural Game-Tree System for Opponent-Aware Possession Planning
---

# HoopMind: A Real-Time Neural Game-Tree System for Opponent-Aware Possession Planning

- arXiv: http://arxiv.org/abs/2608.29563v1
- 作者: Yibo Gong, Cong Guo, Jiacheng Ding
- 发布: 2026-08-30
- 分类: cs.LG, cs.AI, cs.HC

## 摘要

School coaches prepare for opponents with game film and intuition. The analytics tools of professional teams stay out of reach. We ask how far public data can close this gap. Professional basketball is our case study, chosen for its data rather than the league. We fuse five public sources into one per-shot dataset of 4.23M shots over 21 seasons. The sources are shot locations, two play-by-play feeds, official matchup tracking, and player biometrics. Alignment across them is 99.5% to 100%. We also report two data pitfalls that are easy to miss. We then model a half-court possession as a sequential game. Shot values come from ShotNet, an embedding multilayer perceptron (MLP). On a held-out season it beats a zone-rate baseline and a logistic baseline, and its probabilities are well calibrated. A depth-limited expectimax search then solves the offensive decision tree, with branch-and-bound pruning to keep it real time. All training runs offline, so the online system stays light. A scouting planner and a playable simulator both run in a single browser page.
