---
domain: A_literature
source: arXiv
url: http://arxiv.org/abs/2411.05784v1
license: arXiv (开放获取摘要)
title: Safe Reinforcement Learning of Robot Trajectories in the Presence of Moving Obstacles
---

# Safe Reinforcement Learning of Robot Trajectories in the Presence of Moving Obstacles

- arXiv: http://arxiv.org/abs/2411.05784v1
- 作者: Jonas Kiemel, Ludovic Righetti, Torsten Kröger, Tamim Asfour
- 发布: 2024-11-08
- 分类: cs.RO

## 摘要

In this paper, we present an approach for learning collision-free robot trajectories in the presence of moving obstacles. As a first step, we train a backup policy to generate evasive movements from arbitrary initial robot states using model-free reinforcement learning. When learning policies for other tasks, the backup policy can be used to estimate the potential risk of a collision and to offer an alternative action if the estimated risk is considered too high. No matter which action is selected, our action space ensures that the kinematic limits of the robot joints are not violated. We analyze and evaluate two different methods for estimating the risk of a collision. A physics simulation performed in the background is computationally expensive but provides the best results in deterministic environments. If a data-based risk estimator is used instead, the computational effort is significantly reduced, but an additional source of error is introduced. For evaluation, we successfully learn a reaching task and a basketball task while keeping the risk of collisions low. The results demonstrate the effectiveness of our approach for deterministic and stochastic environments, including a human-robot scenario and a ball environment, where no state can be considered permanently safe. By conducting experiments with a real robot, we show that our approach can generate safe trajectories in real time.
