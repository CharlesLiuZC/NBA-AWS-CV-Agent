---
domain: A_literature
source: arXiv
url: http://arxiv.org/abs/1611.00328v4
license: arXiv (开放获取摘要)
title: Variational Inference via $χ$-Upper Bound Minimization
---

# Variational Inference via $χ$-Upper Bound Minimization

- arXiv: http://arxiv.org/abs/1611.00328v4
- 作者: Adji B. Dieng, Dustin Tran, Rajesh Ranganath, John Paisley, David M. Blei
- 发布: 2016-11-01
- 分类: stat.ML, cs.LG, stat.CO, stat.ME

## 摘要

Variational inference (VI) is widely used as an efficient alternative to Markov chain Monte Carlo. It posits a family of approximating distributions $q$ and finds the closest member to the exact posterior $p$. Closeness is usually measured via a divergence $D(q || p)$ from $q$ to $p$. While successful, this approach also has problems. Notably, it typically leads to underestimation of the posterior variance. In this paper we propose CHIVI, a black-box variational inference algorithm that minimizes $D_χ(p || q)$, the $χ$-divergence from $p$ to $q$. CHIVI minimizes an upper bound of the model evidence, which we term the $χ$ upper bound (CUBO). Minimizing the CUBO leads to improved posterior uncertainty, and it can also be used with the classical VI lower bound (ELBO) to provide a sandwich estimate of the model evidence. We study CHIVI on three models: probit regression, Gaussian process classification, and a Cox process model of basketball plays. When compared to expectation propagation and classical VI, CHIVI produces better error rates and more accurate estimates of posterior variance.
