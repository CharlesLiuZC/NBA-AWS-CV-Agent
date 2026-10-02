---
domain: A_literature
source: arXiv
url: http://arxiv.org/abs/2511.11644v1
license: arXiv (开放获取摘要)
title: Slow - Motion Video Synthesis for Basketball Using Frame Interpolation
---

# Slow - Motion Video Synthesis for Basketball Using Frame Interpolation

- arXiv: http://arxiv.org/abs/2511.11644v1
- 作者: Jiantang Huang
- 发布: 2025-11-10
- 分类: eess.IV, cs.CV

## 摘要

Basketball broadcast footage is traditionally captured at 30-60 fps, limiting viewers' ability to appreciate rapid plays such as dunks and crossovers. We present a real-time slow-motion synthesis system that produces high-quality basketball-specific interpolated frames by fine-tuning the recent Real-Time Intermediate Flow Estimation (RIFE) network on the SportsSloMo dataset. Our pipeline isolates the basketball subset of SportsSloMo, extracts training triplets, and fine-tunes RIFE with human-aware random cropping. We compare the resulting model against Super SloMo and the baseline RIFE model using Peak Signal-to-Noise Ratio (PSNR) and Structural Similarity (SSIM) on held-out clips. The fine-tuned RIFE attains a mean PSNR of 34.3 dB and SSIM of 0.949, outperforming Super SloMo by 2.1 dB and the baseline RIFE by 1.3 dB. A lightweight Gradio interface demonstrates end-to-end 4x slow-motion generation on a single RTX 4070 Ti Super at approximately 30 fps. These results indicate that task-specific adaptation is crucial for sports slow-motion, and that RIFE provides an attractive accuracy-speed trade-off for consumer applications.
