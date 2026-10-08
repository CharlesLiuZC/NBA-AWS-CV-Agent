# conv-20261006-0900-4090无卡en_para准备 · Input&Output

> Agent: 4090 无卡数据准备 Agent(主Agent 派发, 训练/解说语音线卡3)。会话模型执行, 逐轮落盘。

## 任务输入(主Agent 派发原文摘要)

4090 无卡模式开机(无 GPU)。四件任务:
A. en_para 完整性校验(本地)→ tools/validate_en_para.py + artifacts/en_para_validation.json
B. 训练配置复核(对照 boot4_chain.sh v5 配方 vs 15k 全量)→ boot7_commentary.sh 草案
C. 数据打包(服务器): en_para 校验/上传 + commentary_v1 目录结构+README
D. 环境预装(服务器): venv_omni pip 依赖核对(只读保护 sess_499f)
纪律: 不删文件; SSH banner 3 次退避重试全败→登记卡点+产出待执行脚本包 tools/deploy/autodl/pending_4090/; 密码不回显; 每件完成记 REPORT_BOARD。

## 执行记录

1. **[本地] 任务A 完成** — tools/validate_en_para.py: 九字段 schema/start<end/text 非空/数值类型/同 text 去重/跨场统计。
   数字: 9 文件 15,085 行全部合法, 0 坏行; 总时长 50,307.35s=13.974h; 唯一文本 14,861(重复 147 组 371 行, 仅列清单); emotion 覆盖 0.23%; 697,585 字符。
   产物: artifacts/en_para_validation.json(含 9 文件 md5 = 待执行包校验清单来源)。
2. **[SSH] 2 轮×3 次全败** — paramiko "Error reading SSH protocol banner"(connect.westb.seetacloud.com:35048), 间隔 30s, 跨约 15min。端口可达但 banner 无响应。按预案转待执行包模式, REPORT_BOARD 已登记卡点(建议控制台查实例状态)。
3. **[本地] 任务B 完成** — tools/deploy/autodl/boot7_commentary.sh:
   - 配方复核: v5(boot4)=zh4089+en2000(len>40 句子采样 seed42, v4 热启动 5e-5 cosine 1ep); en2000 仅 13% 覆盖。
   - 实证修正: len>40 池仅 6,886 句(<8000)→采纳 len>30(池 10,093, 均值 10.7 词/句)→en_sample=8000。
   - 定稿配比: zh4089 全量(锚定) + en8000 = 12,089 条; emotion 覆盖 0.23%→不做 emotion 条件, 统一 [language=en][style=broadcast]。
   - 结构: 数据组装段(md5 校验→去重→采样→组装→README)完整+本地干跑 PASS; 训练+双评估段 GPU 守卫占位(v5 热启动 5e-5 cosine 1ep → runs/omni_lora_v7_commentary), 无卡自动 SKIP, 等卡重跑自动继续。
   - 干跑存证: artifacts/boot7_build_dryrun.txt。
   - v5 checkpoint 路径: 预期 /root/autodl-tmp/runs/omni_lora_v5/final(boot4_chain.sh + Handoff §43-8 v5 新王 44.1), 服务器 ls 未核实(SSH 断), 已入待执行包 P1 勘察项。
4. **[待执行包] 任务C/D 完成(待执行形态)** — tools/deploy/autodl/pending_4090/:
   - en_para.zip(630KB, zip md5=a0ad7bd792401e504a681428c6154c9d) + en_para_manifest.md5(9 文件)
   - 02_server_pipeline.sh: P1 无卡确认+勘察(nvidia-smi/runs//v5 final/训练进程只看) → P2 en_para 落位(已有只 md5 校验, 缺失 unzip -n 增量; 不一致 STOP 保留现场) → P3 boot7 数据组装 → P4 venv 核对
   - 03_env_check_venv_omni.sh: requirements-omni.txt vs pip freeze, 缺口写 logs/venv_omni_gap.txt; pgrep 占用→强制只读; 默认 ALLOW_OMNI_INSTALL=0 只记录, 显式开关才装
   - push_pending_4090.py: 一键推送+执行+拉回日志(3 次退避重试, 密码不回显)
   - 全部 bash -n / py_compile 通过。
5. **[汇报]** REPORT_BOARD 追加 5 行(A 完成/B 完成/SSH 卡点/C 待执行/D 待执行), UTF-8 验证完好。

## 关键裁定与数字

- 配比裁定(本 Agent 建议, 待主Agent 确认): boot7 = zh4089+en8000(len>30 seed42); 备选 boot8 en 主导轮(en12000+zh replay 25%)待 v7 评估。
- en_para 质量结论: schema 100% 合法可直接用; 371 重复行已去重处理; emotion 字段基本全空(0.23%), 不承载情感条件。
- 未决: ①SSH 恢复后跑 push_pending_4090.py ②v5 checkpoint 服务器实际路径核实 ③venv_omni 缺口清单待 P4 产出 ④boot7 训练段等卡模式执行。
