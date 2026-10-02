---
domain: A_literature
source: arXiv
url: http://arxiv.org/abs/2411.07984v4
license: arXiv (开放获取摘要)
title: Scalable piecewise smoothing with BART
---

# Scalable piecewise smoothing with BART

- arXiv: http://arxiv.org/abs/2411.07984v4
- 作者: Ryan Yee, Soham Ghosh, Sameer K. Deshpande
- 发布: 2024-11-12
- 分类: stat.ME

## 摘要

Although it is an extremely effective, easy-to-use, and increasingly popular tool for nonparametric regression, the Bayesian Additive Regression Trees (BART) model is limited by the fact that it can only produce discontinuous output. Initial attempts to overcome this limitation were based on regression trees that output Gaussian Processes instead of constants. Unfortunately, implementations of these extensions cannot scale to large datasets. We propose ridgeBART, an extension of BART built with trees that output linear combinations of ridge functions (i.e., a composition of an affine transformation of the inputs and non-linearity); that is, we build a Bayesian ensemble of localized neural networks with a single hidden layer. We develop a new MCMC sampler that updates trees in linear time and establish posterior contraction rates for estimating piecewise anisotropic Hölder functions and nearly minimax-optimal rates for estimating isotropic Hölder functions. We demonstrate ridgeBART's effectiveness on synthetic data and use it to estimate the probability that a professional basketball player makes a shot from any location on the court in a spatially smooth fashion.
