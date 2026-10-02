---
domain: A_literature
source: arXiv
url: http://arxiv.org/abs/2310.14729v3
license: arXiv (开放获取摘要)
title: MAS: Multi-view Ancestral Sampling for 3D motion generation using 2D diffusion
---

# MAS: Multi-view Ancestral Sampling for 3D motion generation using 2D diffusion

- arXiv: http://arxiv.org/abs/2310.14729v3
- 作者: Roy Kapon, Guy Tevet, Daniel Cohen-Or, Amit H. Bermano
- 发布: 2023-10-23
- 分类: cs.CV, cs.GR

## 摘要

We introduce Multi-view Ancestral Sampling (MAS), a method for 3D motion generation, using 2D diffusion models that were trained on motions obtained from in-the-wild videos. As such, MAS opens opportunities to exciting and diverse fields of motion previously under-explored as 3D data is scarce and hard to collect. MAS works by simultaneously denoising multiple 2D motion sequences representing different views of the same 3D motion. It ensures consistency across all views at each diffusion step by combining the individual generations into a unified 3D sequence, and projecting it back to the original views. We demonstrate MAS on 2D pose data acquired from videos depicting professional basketball maneuvers, rhythmic gymnastic performances featuring a ball apparatus, and horse races. In each of these domains, 3D motion capture is arduous, and yet, MAS generates diverse and realistic 3D sequences. Unlike the Score Distillation approach, which optimizes each sample by repeatedly applying small fixes, our method uses a sampling process that was constructed for the diffusion framework. As we demonstrate, MAS avoids common issues such as out-of-domain sampling and mode-collapse. https://guytevet.github.io/mas-page/
