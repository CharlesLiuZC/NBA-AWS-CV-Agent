---
domain: A_literature
source: arXiv
url: http://arxiv.org/abs/1912.05534v1
license: arXiv (开放获取摘要)
title: Why Can't I Dance in the Mall? Learning to Mitigate Scene Bias in Action Recognition
---

# Why Can't I Dance in the Mall? Learning to Mitigate Scene Bias in Action Recognition

- arXiv: http://arxiv.org/abs/1912.05534v1
- 作者: Jinwoo Choi, Chen Gao, Joseph C. E. Messou, Jia-Bin Huang
- 发布: 2019-12-11
- 分类: cs.CV

## 摘要

Human activities often occur in specific scene contexts, e.g., playing basketball on a basketball court. Training a model using existing video datasets thus inevitably captures and leverages such bias (instead of using the actual discriminative cues). The learned representation may not generalize well to new action classes or different tasks. In this paper, we propose to mitigate scene bias for video representation learning. Specifically, we augment the standard cross-entropy loss for action classification with 1) an adversarial loss for scene types and 2) a human mask confusion loss for videos where the human actors are masked out. These two losses encourage learning representations that are unable to predict the scene types and the correct actions when there is no evidence. We validate the effectiveness of our method by transferring our pre-trained model to three different tasks, including action classification, temporal localization, and spatio-temporal action detection. Our results show consistent improvement over the baseline model without debiasing.
