# -*- coding: utf-8 -*-
"""把 westb:42877 实例盘查清单交给 glm-5.3-flash 做模块归属判断。
Key 只读环境变量 ZHIPU_API_KEY；输出落 flash_verdict.md。"""
import json
import os
import time
import urllib.request
from pathlib import Path

API = "https://open.bigmodel.cn/api/anthropic/v1/messages"
KEY = os.environ.get("ZHIPU_API_KEY", "")
HERE = Path(__file__).parent
RECON = (HERE / "recon_output.txt").read_text(encoding="utf-8")

PROMPT = """你是 NBA×AWS 黑客松项目(D:\\Desktop\\NBA AWS 仓库)的资产审计员。项目包含以下模块/工作线(互不重叠):
- cv线: CVAT标注/court_v2球场边界/ball持球/referee裁判/事件检测(YOLO系,.pt权重)
- basketjev线: 球员轨迹运动预测预训练+微调(SportVU数据, JevOmni基座, laya, 产出basketjev-*/runs)
- omni解说线: Qwen2.5-Omni-7B LoRA微调做中文解说(v9中文扩量, omni_lora_v9*)
- knowledge_base线: 双层RAG/语料/向量库(本地+Hermes云)
- aws线: CDK三栈部署(us-east-1)
- telestrator/agent线: 可视化渲染与解说人格(本地)

下面是某远程GPU实例(ssh端口42877, 8卡节点)的自动盘查输出。请独立判断:
1. 该实例属于(或主要承载)哪个模块/工作线? 若承载多条线请全部列出并给主次;
2. 列出支撑判断的关键证据(目录/文件/环境名/脚本, 逐条引用);
3. 关键资产清单: 模型权重(名字+大小)/数据集(大小)/conda环境/重要脚本;
4. 异常或值得注意的点(如磁盘水位、未跑完的任务、迁移痕迹)。
只依据证据说话, 不要猜测清单里没有的东西。输出中文, 用简洁markdown。

===实例盘查输出===
""" + RECON


def call_flash(prompt: str, retries: int = 4) -> str:
    body = json.dumps({"model": "glm-5.3-flash", "max_tokens": 4096,
                       "thinking": {"type": "enabled"},
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    for i in range(retries):
        try:
            req = urllib.request.Request(API, data=body, headers={
                "x-api-key": KEY, "anthropic-version": "2023-06-01",
                "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=180) as r:
                blocks = json.loads(r.read()).get("content", [])
            txt = next((b.get("text", "") for b in blocks if b.get("type") == "text"), "")
            if txt.strip():
                return txt
            raise RuntimeError("empty text block")
        except Exception as ex:
            if i == retries - 1:
                raise
            time.sleep(8 * (i + 1))


if __name__ == "__main__":
    out = call_flash(PROMPT)
    (HERE / "flash_verdict.md").write_text(out, encoding="utf-8")
    print(out)
