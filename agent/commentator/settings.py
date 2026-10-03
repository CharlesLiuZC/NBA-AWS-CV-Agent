# -*- coding: utf-8 -*-
"""环境配置：全部走环境变量，缺省值面向 Hermes 开发环境。"""
import os
from pathlib import Path

AGENT_ROOT = Path(__file__).resolve().parent.parent   # agent/
REPO_ROOT = AGENT_ROOT.parent                          # 仓库根

MODEL_PROVIDER = os.environ.get("MODEL_PROVIDER", "deepseek")   # deepseek | bedrock
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
DEEPSEEK_MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-chat")
BEDROCK_MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "us.anthropic.claude-sonnet-4-6")
BEDROCK_REGION = os.environ.get("BEDROCK_REGION", "us-east-1")

# Annotation JSON 总线（开发期=本地/服务器文件；比赛日=管线产物同构）
ANNOT_BUS = os.environ.get("ANNOT_BUS", str(AGENT_ROOT / "eval" / "fixtures" / "plays_b1_sample.json"))

# similar_plays 的知识库检索端点（未设则退化为本地语料检索）
KB_API_URL = os.environ.get("KB_API_URL", "")          # 例 https://kb.charlesliuzc.cloud
KB_API_TOKEN = os.environ.get("KB_API_TOKEN", "")

RUNTIME_PORT = int(os.environ.get("RUNTIME_PORT", "8080"))
AGENT_ROOT_STR = str(AGENT_ROOT)
