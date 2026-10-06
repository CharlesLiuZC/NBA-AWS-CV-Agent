# GATEREPORT — world_model B 线 · T2 Sole Builder(第一工程门)

> 追加制验收报告。方案 §14.3 Done 定义:input hash/commit/config/producer/时间/状态/remaining gap。
> 本轮 Agent=self-loop 会话(conv-20261006-0321),2026-10-06 03:2x-03:4x,断点栈 BP1-BP5。

## Round 1 · 2026-10-06 03:4x(BP1-BP4)

- **commit**:工作树未提交(攒批纪律:等用户批准统一 commit;本轮改动均不在攒批五文件内)
- **改动清单**:world_model/teacher.py、world_model/state_builder.py、world_model/no_bypass_guard.py(新)、tools/make_demo.py、tests/test_teacher_xfg.py(新)、tests/test_state_builder_asof.py(新)、tests/test_no_bypass.py(新)
- **Python**: C:\Users\Charles\AppData\Local\Programs\Python\Python312\python.exe(测试/守卫);D:\anaconda3\python.exe(make_demo 实弹,docstring 口径)

| BP | 内容 | 验收命令 | 结果 | 判定 |
|---|---|---|---|---|
| BP-2 | teacher.py xfg_est 红线(Handoff §43):SCHEMA_DESC 除名 0-1 邀请+SYSTEM 规则呼应+**解析端 sanitize 钉死 null**(LLM 填数也落 null) | `pytest tests/test_teacher_xfg.py -q`;`grep -c "0.0-1.0或null" teacher.py` | 5/5 passed;grep=0 | ✅ PASS |
| BP-3 | state_builder ±2s 未来泄漏根治:abs(±2s)→as-of(0≤t−e_t≤2s) | `pytest tests/test_state_builder_asof.py -q`(负例:未来 make 不挂/as-of 前刻无预知/当刻闭区间挂/>2s 出窗) | 3/3 passed | ✅ PASS |
| BP-4a | make_demo 主链接入唯一 builder 产 worldstate.jsonl(+`--facts-only` T3/T4 消费者入口) | `pytest tests/test_no_bypass.py -q`(含 subprocess E2E:mini run→make_demo→builder→as-of 生效) | 4/4 passed | ✅ PASS |
| BP-4b | no-bypass 守卫 `world_model/no_bypass_guard.py`(消费者直读 tracks=FAIL;known_gaps 登记制) | `python world_model/no_bypass_guard.py; echo $?` | 干净6/已知缺口1(overlay)/新违规0/exit=0 | ✅ PASS |
| BP-4c | make_demo 全链实弹(run-dir 复用模式) | `make_demo.py --run-dir artifacts/runs/20261002-164143-0362da728ad6 --t0 3348 --t1 3360` | 渲染 323 帧→demo mp4 9359KB/66s;builder 步骤就位(该 run worldstate 已存在故跳过) | ✅ PASS |

**全套回归**:`pytest tests/`(world_model+teacher_xfg+asof+no_bypass+t0_manifest) = **29/29 passed**

## Remaining gaps(诚实账)

1. **BP-5 v2 shadow 迁移=挂起**:裸 t/`int(t*100)`/StateRef(run_id/seg_id/PTS)/px-ft 混单位/unknown→false 防回归——动攒批五文件(schema.py/player_agent.py 在 M 态),**等用户批准攒批 commit 后开工**。
2. **overlay.py 直读 tracks+events**:KNOWN_GAPS 在案,归 T5 Timeline/VisualSpec("Renderer 不重算事实")。
3. **既有 run 的 worldstate.jsonl 为旧 abs 版产物**(20261002-164143 run,10-05 08:47 产):as-of 修复未体现在既有产物。重建命令:`python world_model/state_builder.py --run-dir artifacts/runs/20261002-164143-0362da728ad6`(覆盖自产物,30s 级)——未执行,避免动并行会话产物,留下轮/用户裁决。
4. narrate 链(agent/eval fixture)仍走 events JSON 未迁 FrameState——归 T5/T6 消费者迁移。
