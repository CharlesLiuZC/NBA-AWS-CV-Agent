---
domain: A_literature
source: arXiv
url: http://arxiv.org/abs/1606.02825v2
license: arXiv (开放获取摘要)
title: Arbitrage-Free Combinatorial Market Making via Integer Programming
---

# Arbitrage-Free Combinatorial Market Making via Integer Programming

- arXiv: http://arxiv.org/abs/1606.02825v2
- 作者: Christian Kroer, Miroslav Dudík, Sébastien Lahaie, Sivaraman Balakrishnan
- 发布: 2016-06-09
- 分类: cs.GT, cs.AI

## 摘要

We present a new combinatorial market maker that operates arbitrage-free combinatorial prediction markets specified by integer programs. Although the problem of arbitrage-free pricing, while maintaining a bound on the subsidy provided by the market maker, is #P-hard in the worst case, we posit that the typical case might be amenable to modern integer programming (IP) solvers. At the crux of our method is the Frank-Wolfe (conditional gradient) algorithm which is used to implement a Bregman projection aligned with the market maker's cost function, using an IP solver as an oracle. We demonstrate the tractability and improved accuracy of our approach on real-world prediction market data from combinatorial bets placed on the 2010 NCAA Men's Division I Basketball Tournament, where the outcome space is of size 2^63. To our knowledge, this is the first implementation and empirical evaluation of an arbitrage-free combinatorial prediction market on this scale.
