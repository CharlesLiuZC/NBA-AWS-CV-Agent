---
domain: A_literature
source: arXiv
url: http://arxiv.org/abs/1609.04849v5
license: arXiv (开放获取摘要)
title: Predicting Shot Making in Basketball Learnt from Adversarial Multiagent Trajectories
---

# Predicting Shot Making in Basketball Learnt from Adversarial Multiagent Trajectories

- arXiv: http://arxiv.org/abs/1609.04849v5
- 作者: Mark Harmon, Abdolghani Ebrahimi, Patrick Lucey, Diego Klabjan
- 发布: 2016-09-15
- 分类: stat.ML, cs.LG

## 摘要

In this paper, we predict the likelihood of a player making a shot in basketball from multiagent trajectories. Previous approaches to similar problems center on hand-crafting features to capture domain specific knowledge. Although intuitive, recent work in deep learning has shown this approach is prone to missing important predictive features. To circumvent this issue, we present a convolutional neural network (CNN) approach where we initially represent the multiagent behavior as an image. To encode the adversarial nature of basketball, we use a multi-channel image which we then feed into a CNN. Additionally, to capture the temporal aspect of the trajectories we "fade" the player trajectories. We find that this approach is superior to a traditional FFN model. By using gradient ascent to create images using an already trained CNN, we discover what features the CNN filters learn. Last, we find that a combined CNN+FFN is the best performing network with an error rate of 39%.
