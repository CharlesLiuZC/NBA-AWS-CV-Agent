# CloudFoundry? No — Fargate 渲染容器（Step Functions EcsRunTask 调起）
# PIPELINE_MODE=cloud-demo（默认）：ffmpeg 云端渲染（预签名下载→字幕烧录→staging 上传）
# PIPELINE_MODE=full：本地 4070 全链产物的云端镜像路径（FTv4/DSL 集成后启用，见 aws/README.md §P2）
FROM python:3.11-slim-bookworm

RUN apt-get -o Acquire::Retries=3 update \
    && apt-get -o Acquire::Retries=3 install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*
# 分层纪律:单层≤~350MB — Docker Desktop 代理对>2-3min 的长上传流掐断,577MB 合并层必死(2026-10-10 实测)
RUN apt-get -o Acquire::Retries=3 update \
    && apt-get -o Acquire::Retries=3 install -y --no-install-recommends \
    fonts-noto-cjk fontconfig \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# full 模式附加依赖（比赛日前预烘焙镜像时取消注释重推 ECR）：
# COPY requirements-full.txt .
# RUN pip install --no-cache-dir -r requirements-full.txt
# COPY nbaws_render/ nbaws_render/

COPY worker.py .
ENV PYTHONUNBUFFERED=1 \
    PIPELINE_MODE=cloud-demo
ENTRYPOINT ["python", "worker.py"]
