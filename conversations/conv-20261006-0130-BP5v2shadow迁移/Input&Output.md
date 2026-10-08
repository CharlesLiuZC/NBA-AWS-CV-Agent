# conv-20261006-0130-BP5v2shadow迁移 (WorldState v2 shadow 迁移子Agent, 主Agent接管卡5 BP5)

## 轮1 输入(主Agent派发令,原文)
> 你是 NBA×AWS 项目的 WorldState v2 shadow 迁移 Agent(主Agent 接管卡5 BP5,用户七步实施顺序令第①步)。工作目录 D:\Desktop\NBA AWS(Git Bash)。Python 用 C:\Users\Charles\AppData\Local\Programs\Python\Python312\python.exe。
> 【背景】卡5(self-loop 会话)停滞 16h+,BP5 悬置,主Agent 依催办令接管。GPT/Qwen 复核确认的阻断项中归你负责:①frame_id 仍用不稳定 int(t*100)(需 StateRef)②possession unknown 压平风险 ③单位/坐标语义未闭合。
> 【必读】①docs/specs/2026-10-06-可实现技术栈与架构方案.md §7.2/§7.5 ②docs/specs/2026-10-06-P0复核与赛事服务架构升级方案.md §7 ③world_model/state_builder.py+pipeline_entry.py+fullgame_adapter.py ④world_model/schema.py
> 【任务(BP5 v2 shadow,最小切片)】1. schema v2 增量(state_ref/possession_state 四态/velocity 单位) 2. builder v2 输出(--schema v2 开关,v1 行为不变) 3. 测试 tests/test_schema_v2.py 四组+全套不破坏(68+1) 4. 冻结窗口产物 worldstate_v2.jsonl+对比摘要
> 【纪律】不动 counterfactual/claims/visual_spec;不删文件;REPORT_BOARD 记行;终报(字段清单/测试数/对比摘要)。

注:开工时"2026-10-06-P0复核与赛事服务架构升级方案.md"尚不在盘上(主Agent 22c1ae9e 于本任务执行中入库),已在其入库后补读 §7 核对对齐。

## 轮1 输出(完成摘要)
- **schema.py**:新增 StateRef(run_id,seg_id?,source_frame_index?,source_t_s?,pts?,builder_version)子模型;FrameState.schema_version("framestate/v1|v2",可选)+state_ref(可选);PlayerState.possession_state(四态 controlled|loose|not_visible|unknown,可选,默认 None=未判定)+velocity_unit/speed_unit("px/s");velocity/speed 注释明确 px/s(0.12s 差分窗)。v1 字段零改动。
- **state_builder.py**:BUILDER_VERSION="state-builder-v0.2";build(...,schema="v1",run_id=None)+CLI --schema/--run-id;v2 每帧写 state_ref(run_id 解析:显式>meta.json>目录名>unknown;source_t_s=round(t,3);pts=null;frame/seg_id 取 tracks 行真源,缺=null 不猜)+schema_version;players 写 possession_state="unknown"(无四态来源不猜)+速度非 null 时单位 px/s;v1 模式 model_dump_json(exclude=_V1_EXCLUDE) 保证输出零变化。附带加固:显式路径模式无 run_dir 且不传 team_map 不再崩(None=unknown)。
- **pipeline_entry.py**:build_worldstate 透传 schema/run_id。
- **tests/test_schema_v2.py**(9 用例):①state_ref 存在+source_t_s 三位小数精度保留+权威帧号分离 ②缺源诚实 null ③四态枚举 schema 层强制(非法/bool 拒绝)+unknown 不压 false+v1 布尔兼容写位 ④velocity_unit px/s 条件写 ⑤v1 输出无 v2 键+可回读 ⑥改造前真实 v1 行解析兼容 ⑦冻结窗口 v2 构建跑通+v1/v2 帧数同+剥离 v2 字段后全等 ⑧StateRef 合同。
- **回归**:全套 77 passed+1 skipped(基线 68+1 已自然增长,零破坏)。
- **产物**:artifacts/gold/episode_houdal_0201/{worldstate_v2.jsonl(108帧/26KB),worldstate_v1_window_ref.jsonl,worldstate_v2_compare_summary.json};摘要要点:帧数 108=108;v1 对 git HEAD 旧 builder 同窗口输出**逐字节一致**;state_ref 108/108、schema_version 108/108、possession_state 845/845 全 unknown、velocity_unit 20/20(=velocity 非 null 数)。
- **⚠️事故与恢复**:首次三方对比时,git HEAD 旧 builder 以 --run-dir 直写模式把 20261002-164143 run 目录全量 worldstate.jsonl(742帧,pre-asof 语义)覆盖为 108 帧窗口版(旧 CLI 无 out 参数)。恢复:77d70a5e(pre-asof)版 builder+该 run 未变输入重建 742 帧,与 worldstate_v2asof.jsonl 差=155帧/224实例,与 T2 切片1 REPORT_BOARD 存档证据逐数吻合→恢复件与原件等价。根因=我调用旧 CLI 时未隔离输出目录;已改为输入复制到临时目录再跑。教训:跑任何历史版本 builder 一律先隔离输入/输出目录。
- **AOCI 欠账**:aoci_maintain 两次 30s 超时,aoci_report 被 volume_read_only 拒(Volumes v1 只认 maintain 批次);schema.py/state_builder.py/pipeline_entry.py 的正式 Entry 待下次 maintain 补创作,未手改索引。
- **P0文档§7 delta**:新入库 P0 复核方案要求 StateRef 保留 schema/timebase;派发令字段清单无此两项,按最小切片未扩,待主Agent裁量并入第②步。
- 未提交 git(派发令无提交指令,由主Agent 决定);未动 counterfactual/claims/visual_spec;未删任何文件。
