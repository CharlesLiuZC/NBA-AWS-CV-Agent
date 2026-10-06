workspace "NBA-AWS-CV-Agent 球场之声 · 当前态系统模型" "生成 2026-10-05 ｜ 路由 system-modeler + c4model ｜ 证据索引见 system-model.evidence.md ｜ 现状/目标态用 tags 区分，勿当已验收架构读" {

    model {

        // ============ 人（L1 actor）============
        judge = person "NBA×AWS 评委" "按 input/analyze/visualize/narrate 四环节打分；10/10 现场抽签发正式视频"
        annotatorTeam = person "人工标定员 ×5" "CVAT annotator01-05 分工 + 云端标注器 ⚡低置信队列复核（小金标必须纯人工，ADR-0002/0005）"
        operator = person "作者与运维" "Charles + 各 Agent 会话：跑链路、部署、Gate 取证"

        // ============ 外部系统（系统边界之外）============
        broadcastVideo = softwareSystem "转播视频源" "videos/*.mp4 全场 11750s（.gitignore，只存本地，不进仓库）" {
            tags "External"
        }
        espn = softwareSystem "ESPN / api.nba.cn" "赛果、PBP、inside 官方指标（唯一官方数据入口）" {
            tags "External"
        }
        oss = softwareSystem "Aliyun OSS nba-aws" "oss-cn-beijing：批次帧图、KB 语料、训练备份；欠费事故已登记（Handoff §22）" {
            tags "External"
        }
        cvatCloud = softwareSystem "CVAT 平台" "cvat/server:v2.77.0，9 容器 + Postgres16 + kvrocks + redis，buge.charlesliuzc.cloud:8443" {
            tags "External"
        }
        autodl = softwareSystem "AutoDL GPU 实例" "connect.westc.seetacloud.com:33115，3 个 venv，tmux 链 asr/omni/ftv4/bili" {
            tags "External"
        }
        hermes = softwareSystem "Hermes 服务器" "203.195.197.190，cron 巡检 + 微信通知；agent 开发期宿主" {
            tags "External"
        }
        glm = softwareSystem "智谱 GLM API" "open.bigmodel.cn：/api/anthropic（glm-5.3 系 Coding Plan）与 /api/paas/v4（glm-4.6v）" {
            tags "External"
        }
        bailian = softwareSystem "百炼 Qwen API" "MaaS 兼容端点：qwen3.8-max=Teacher、qwen3-vl-plus=画面复核" {
            tags "External"
        }
        polly = softwareSystem "AWS Polly / Nova Sonic" "TTS 兜底与全双工语音（Sonic 桥当前 NotImplemented）" {
            tags "External"
        }
        awsPlatform = softwareSystem "AWS AgentCore 交付栈" "CDK 三栈 + S3/DynamoDB/CloudFront/Bedrock/AgentCore Runtime+Gateway+Memory；synth 全绿、待账号部署；aws/ 骨架 24 py 已入库，agent-runtime 载荷 21 py 与 .github/workflows 仍未入库" {
            tags "Target"
        }

        // ============ 被测系统（本仓库）============
        nbaaws = softwareSystem "球场之声 NBA-AWS-CV-Agent" "视频 → 感知 → WorldState → 图/Agent/反事实 → 渲染 + 解说 的一条纵向切片管线" {

            makeDemo = container "端到端编排器" "Python subprocess" "tools/make_demo.py：唯一把 CV→渲染→解说串起来的驱动（当前旁路 WorldState）" {
                tags "Orchestrator"
            }

            cv = container "感知层 cv/" "Python + Ultralytics YOLO11-pose + ByteTrack + PySceneDetect + faster-whisper" "rtchain(管线) / spatial(单应标定) / events(多源投票) / identity(队色) / metrics(官方适配) / render(叠加渲染)"
            wm = container "世界模型层 world_model/" "Python + pydantic" "schema / state_builder / attention_cone / graph_builder / ball_possession / player_agent / teacher；状态=存在，未接入（无生产消费者）" {
                tags "Gap"
            }
            cf = container "反事实引擎 counterfactual/" "不存在" "action_space / candidates / value / contribution；目录未创建，冠军核心 0→1" {
                tags "Target"
            }

            agentc = container "解说 Agent agent/commentator" "Python + OpenAI 兼容层 + Strands" "内核循环 + 四工具(query_events/replay_moment/official_metric/similar_plays) + 人格/风格 + voice + eval + supervisor"
            kb = container "知识库构建 knowledge_base/scripts" "Python + bge-m3 + LightRAG(glm-4-flash)" "抓取→分块→向量层(全量) + 图层(LightRAG) + KG；离线构建产物，不是运行时依赖"
            annotweb = container "云端标注器 tools/fast_annotator.py" "Python stdlib ThreadingHTTPServer :8127 + Caddy /annot/*" "批次/姿态/标签/锚点/队列 API，图片 302 到 OSS 预签名，/cvlogin 桥接 CVAT"
            trainchain = container "数据飞轮 tools/golden_* + court_v2 + mm" "Python + paramiko/scp/ossutil" "golden_harvest → golden_retrain(FTv4) → golden_queue；court_v2 GOLD 多边形链；GLM 预标注链"
            skillsmod = container "技能包 skills/" "Markdown + Python CLI" "pre-annotate / cvat-rescue / glm-kb-annotate / pro-annotate / boundary-behavior / bili-tactics-align"

            bus = container "Annotation JSON 总线" "JSON + JSON Schema" "docs/DATA_CONTRACT.md + schemas/annotation.schema.json；文档自称全系统唯一事实源（SSOT）" {
                tags "DataStore"
            }
            runsstore = container "run 产物 artifacts/runs/<id>" "JSONL + JSON" "tracks.jsonl / events.json / meta.json / worldstate*.jsonl / narration.json（多数 gitignore）" {
                tags "DataStore"
            }
            weights = container "权重与训练集 _annot/runs + tools/golden_data" ".pt + YOLO dataset" "FTv3/FTv4 best.pt、court_kpt.pt、court_v2.pt；*.pt 全部 gitignore" {
                tags "DataStore"
            }
            kbstore = container "知识库语料与索引 knowledge_base/" "jsonl + vectors.npy + GraphML" "corpus/chunks/vectors(85730×1024) / kg / lightrag_data / aws_kb；体积>500MB，属数据资产非代码" {
                tags "DataStore"
            }
        }

        // ============ 关系（标签含类型 + 证据强度）============
        judge -> nbaaws "评审成片与问答" "四环节打分；解说数字必须能在总线 JSON 里找到出处（DATA_CONTRACT §9）"
        annotatorTeam -> annotweb "手工标定" "labels.json / queue.json ⚡队列 / 小金标纯人工确认"
        annotatorTeam -> cvatCloud "骨骼与球场标定" "annotator01-05 分工 19 个 job"
        operator -> trainchain "驱动飞轮" "本机 D:/anaconda3/python.exe 起链，用户优先让路令"
        operator -> makeDemo "起演示链"

        broadcastVideo -> cv "读帧（文件）" "高：cv/rtchain/sources/video_file.py"
        cv -> runsstore "写 tracks.jsonl / events.json / meta.json" "高：cv/rtchain/writers/jsonl_writer.py, cv/scripts/detect_events.py"
        makeDemo -> cv "subprocess 调用" "高：tools/make_demo.py:104/114/122"
        cv -> weights "加载 best.pt / court_kpt.pt" "高：cv/scripts/run_pipeline.py:32-40, detect_events.py:39"
        weights -> trainchain "训练产出并回填" "高：tools/golden_retrain.py → _annot/runs/pose_ftv4_*"

        runsstore -> wm "读 tracks+events+team_map → 写 worldstate*.jsonl" "高：world_model/state_builder.py:37-102（唯一 writer，ADR-0006）"
        wm -> bailian "Teacher 标注（HTTPS）" "高：world_model/teacher.py:106-109，qwen3.8-max"
        wm -> cf "为反事实提供状态输入" "目标态：counterfactual/ 尚不存在"
        cf -> agentc "决策价值与归因" "目标态"

        makeDemo -> runsstore "直接读 tracks/events 渲染（旁路 WorldState）" "高但为缺口：docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md §1，CONTEXT.md 状态层级例证"
        makeDemo -> agentc "调用 runtime.cli 出解说" "高：tools/make_demo.py:44-48"
        agentc -> bus "只读总线快照" "高：agent/commentator/tools/_bus.py:15-27"
        runsstore -> bus "events.json → narr_fixture.json 灌入" "高：agent/eval/make_fixture_from_run.py:29"
        agentc -> glm "快车道生成解说（HTTPS）" "高：agent/commentator/models.py:8-26"
        agentc -> polly "TTS 兜底 / Sonic 双向流" "中：voice/tts_fallback.py:13 已接；voice/bridge.py 为 MockBridge"
        agentc -> kb "相似回合检索" "低/断链：similar_plays.py 调 KB_API_URL/search，仓库内无实现该端点的服务，降级为本地 fixture"
        kb -> kbstore "写语料与索引" "高：knowledge_base/scripts/index_vector.py, index_lightrag.py"
        kb -> espn "抓官方数据" "高：knowledge_base/scripts/fetch_espn.py, fetch_nbacn.py"
        kb -> glm "图层实体抽取 LLM" "高：scripts/index_lightrag.py（glm-4-flash）"
        cv -> espn "官方 metrics 适配" "中：cv/metrics/official_adapter.py:76-78，仅被自身测试引用（生产未接）"

        annotweb -> oss "图片 302 预签名 / 批次上传" "高：fast_annotator.py oss_url(), tools/run_batch.sh"
        annotweb -> cvatCloud "CVAT 登录桥 + cookie 播种" "高：/cvlogin → :8443/api/auth/login"
        trainchain -> annotweb "收割 labels.json" "高：tools/golden_harvest.py（GET /annot/api/labels）"
        trainchain -> annotweb "回写 queue.json（scp→/opt/nba/fast_data）" "高：tools/golden_queue.py --deploy"
        trainchain -> autodl "SSH 起训 / 断点续跑" "高：tools/court_v2/_remote.py, tools/deploy/autodl/scripts/*"
        trainchain -> oss "批次帧图与训练备份" "高：ossutil cp -rf"
        trainchain -> cvatCloud "REST 建 job / 取预标注" "高：tools/cvat_quad_task.py, cvat_rescue/*"
        trainchain -> glm "画面预标注与 ASR 修复" "高：tools/mm/pre_annotate.py:22, vlm_scene_tag53.py"
        skillsmod -> kb "写入 processed/ 语料" "高：skills/glm-kb-annotate/scripts/annot_*.py sys.path.insert"
        skillsmod -> cvatCloud "低置信骨骼/球场二次识别" "高：skills/cvat-rescue"

        nbaaws -> awsPlatform "比赛期迁移（契约不变，换载体）" "目标态：agent/ARCHITECTURE.md §6 对齐矩阵；aws/cdk/nbaws/*_stack.py 未入库"
        hermes -> autodl "cron 巡检 GPU 状态" "中：tools/deploy/autodl/scripts/monitor_hermes.sh, agent/supervisor/supervisor.py"
    }

    views {
        systemContext context "系统上下文" "评委/标定员/运维与外部依赖，10/10 比赛日视角" {
            include nbaaws
            include -> nbaaws
            include nbaaws ->
        }

        container containers "容器与数据资产" "仓库内可运行单元 + 数据仓 + 外部集成" {
            include nbaaws *
            include nbaaws * ->
            include -> nbaaws *
        }

        styles {
            element "External" {
                background #6b7280
                color #ffffff
            }
            element "DataStore" {
                shape Cylinder
                background #1f6feb
                color #ffffff
            }
            element "Gap" {
                background #b45309
                color #ffffff
                strokeDashStyle Dashed
            }
            element "Target" {
                background #d1d5db
                color #374151
                strokeDashStyle Dashed
            }
            element "Orchestrator" {
                background #7c3aed
                color #ffffff
            }
            element "Actor" {
                shape Hexagon
                background #0ea5e9
                color #ffffff
            }
        }
    }
}
