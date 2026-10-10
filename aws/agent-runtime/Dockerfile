# AgentCore Runtime 容器：解说员 Agent（bedrock-agentcore SDK 契约 :8080）
# 源头 = agent/commentator + agent/personality + agent/eval/fixtures(ANNOT_BUS 数据)；部署前先跑 aws/sync-code.ps1 同步最新代码
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY commentator/ commentator/
COPY personality/ personality/
# NBA官方档案层(2026-10-07全量版,official_digest工具直读)
COPY digest/ digest/
# ANNOT_BUS 比赛事件 fixture(query_events/moments 等本地总线工具直读)
COPY eval/ eval/
ENV MODEL_PROVIDER=bedrock \
    PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["python", "-m", "commentator.runtime.http_server"]
