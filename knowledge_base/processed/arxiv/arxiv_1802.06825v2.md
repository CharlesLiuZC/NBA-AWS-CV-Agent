---
domain: A_literature
source: arXiv
url: http://arxiv.org/abs/1802.06825v2
license: arXiv (开放获取摘要)
title: Multi-resolution Tensor Learning for Large-Scale Spatial Data
---

# Multi-resolution Tensor Learning for Large-Scale Spatial Data

- arXiv: http://arxiv.org/abs/1802.06825v2
- 作者: Stephan Zheng, Rose Yu, Yisong Yue
- 发布: 2018-02-19
- 分类: cs.LG

## 摘要

High-dimensional tensor models are notoriously computationally expensive to train. We present a meta-learning algorithm, MMT, that can significantly speed up the process for spatial tensor models. MMT leverages the property that spatial data can be viewed at multiple resolutions, which are related by coarsening and finegraining from one resolution to another. Using this property, MMT learns a tensor model by starting from a coarse resolution and iteratively increasing the model complexity. In order to not "over-train" on coarse resolution models, we investigate an information-theoretic fine-graining criterion to decide when to transition into higher-resolution models. We provide both theoretical and empirical evidence for the advantages of this approach. When applied to two real-world large-scale spatial datasets for basketball player and animal behavior modeling, our approach demonstrate 3 key benefits: 1) it efficiently captures higher-order interactions (i.e., tensor latent factors), 2) it is orders of magnitude faster than fixed resolution learning and scales to very fine-grained spatial resolutions, and 3) it reliably yields accurate and interpretable models.
