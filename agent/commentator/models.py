# -*- coding: utf-8 -*-
"""模型适配器：deepseek（开发迭代）⇄ bedrock（比赛部署）。其余代码不感知供应商。"""
from . import settings


def get_model():
    if settings.MODEL_PROVIDER == "bedrock":
        from strands.models.bedrock import BedrockModel
        return BedrockModel(
            model_id=settings.BEDROCK_MODEL_ID,
            region_name=settings.BEDROCK_REGION,
            params={"temperature": 0.4, "max_tokens": 1200},
        )
    from strands.models.openai import OpenAIModel
    if not settings.DEEPSEEK_API_KEY:
        raise RuntimeError("DEEPSEEK_API_KEY 未设置（.env 或环境变量）")
    return OpenAIModel(
        client_args={"api_key": settings.DEEPSEEK_API_KEY, "base_url": settings.DEEPSEEK_BASE_URL},
        model_id=settings.DEEPSEEK_MODEL,
        params={"temperature": 0.4, "max_tokens": 1200},
    )
