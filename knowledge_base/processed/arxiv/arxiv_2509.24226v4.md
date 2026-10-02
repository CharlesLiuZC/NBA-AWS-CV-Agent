---
domain: A_literature
source: arXiv
url: http://arxiv.org/abs/2509.24226v4
license: arXiv (开放获取摘要)
title: Multi-Agent Guided Policy Search for Non-Cooperative Dynamic Games
---

# Multi-Agent Guided Policy Search for Non-Cooperative Dynamic Games

- arXiv: http://arxiv.org/abs/2509.24226v4
- 作者: Jingqi Li, Gechen Qu, Jason J. Choi, Somayeh Sojoudi, Claire Tomlin
- 发布: 2025-09-29
- 分类: eess.SY

## 摘要

Multi-agent reinforcement learning (MARL) optimizes strategic interactions in non-cooperative dynamic games, where agents have misaligned objectives. However, data-driven methods such as multi-agent policy gradients (MA-PG) often suffer from instability and limit-cycle behaviors. Prior stabilization techniques typically rely on entropy-based exploration, which slows learning and increases variance. We propose a model-based approach that incorporates approximate priors into the reward function as regularization. In linear quadratic (LQ) games, we prove that such priors stabilize policy gradients and guarantee local exponential convergence to an approximate Nash equilibrium. We then extend this idea to infinite-horizon nonlinear games by introducing Multi-agent Guided Policy Search (MA-GPS), which constructs short-horizon local LQ approximations from trajectories of current policies to guide training. Experiments on nonlinear vehicle platooning and a six-player strategic basketball formation show that MA-GPS achieves faster convergence and more stable learning than existing MARL methods.
