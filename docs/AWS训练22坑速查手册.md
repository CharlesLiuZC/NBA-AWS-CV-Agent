# AWS SageMaker 训练 22 坑速查手册(实战提炼版)

> 提炼自 NBA×AWS 黑客松 94 个真实训练作业的踩坑记录(54✅/25🔴/14⏸)。
> 原始台账:`docs/AWS_TRAINING_HANDBOOK.md` §四;本文件为独立速查版,按"发车前→环境→数据→训练→凭证→本地工具链"重排,便于新会话/新队友快速避坑。
> 每条格式:**症状一句话 → 根因 → 解法 → 血泪作业**。

## 〇、五条铁律(先背这个)

1. **发车前本地干跑**:entry 必须 `py_compile`+本地冒烟(坑 5/11/20 一条 import 错误=浪费 2h 容量排队)。
2. **组合冒烟,不是单包冒烟**:pip 装完直接 `import` 你要用的最深层符号(坑 14/15/18——三个坑的报错位置全不是真凶)。
3. **extras 是版本炸弹**:`pkg[train,loggers]` 会连坐 numpy/opencv/torch 整条 ABI 链,装完必须逐包钉版复核(坑 13/14/18)。
4. **Pending 排队零计费但不可见**:双池各发一辆对冲容量,先入 Training 者留(坑 16)。
5. **traceback 表面位置≠真凶**:顺着 import 链挖到模块级错误才算破案(坑 15→18 归因修正的教训)。

## 一、发车与镜像(坑 1-3)

| # | 症状 | 根因/解法 |
|---|---|---|
| 1 | 拉镜像 404 | DLC tag 用 `pytorch-training:2.1.0-gpu-py310-cu121`,**py311 不存在** |
| 2 | `can't open file '/opt/ml/input/data/code/xxx.py'` | Environment 必带 `SAGEMAKER_SUBMIT_DIRECTORY`(绝对路径) |
| 3 | CreateTrainingJob validation error | `S3DataType` 用 `S3Prefix`,**S3Object 不合法** |

## 二、容器环境链(坑 4/5/13/14/15/18——一场八车战役)

| # | 症状 | 根因/解法 |
|---|---|---|
| 4 | `_pytree.register_pytree_node` AttributeError | 镜像 torch 2.1 太老,先升 torch≥2.3 再装新栈 |
| 5 | `ImportError: BackboneConfigMixin` | 镜像自带旧 transformers(坑 14 的表象之一) |
| 13 | `No module named 'triton.backends'` | 镜像残留 triton 2.1.0,普通 install 被 already-satisfied 短路→**`pip install triton>=3.4 --upgrade` 强升** |
| 14 | transformers 5.17 装上了却报缺类 | **5.17 要求 torch≥2.5,低于门槛时静默禁用 PyTorch**(最阴:不报版本错,只报 ImportError)→ torch 升过门槛+组合冒烟 |
| 15 | ~~AutoBackbone×torch TypeError~~ | **归因修正:实为坑 18**(traceback 表面死在 transformers,真凶在 scipy) |
| 18 | 🥇 TypeError 死在 transformers/sklearn/scipy 任意一层 | **extras 把 numpy 顶到 2.2.6×镜像旧 scipy(numpy1 ABI)=模块级炸**;修=extras 后 `numpy==1.26.4` 钉回+`opencv-python-headless==4.10.0.84` 连坐钉(5.0 要 numpy≥2);无 extras 作业 numpy 不动所以全绿 |

## 三、数据通道与布局(坑 19/21)

| # | 症状 | 根因/解法 |
|---|---|---|
| 19 | rfdetr `dataset_file="yolo"` 找 `<root>/train/images` 找不到 | rfdetr 读**自己的布局** `<root>/<split>/images`(roboflow_map 回落规则),不是 ultralytics 的 `<root>/images/<split>`;data.yaml 写 `train: train/images`,valid+val 双名目录都造 |
| 21 | `ValueError: ...resolves outside the dataset root` | rfdetr 有 containment 守卫,**symlink 解析出根即拒**→`shutil.copytree(dirs_exist_ok=True)` 真实拷贝 |

## 四、训练运行时(坑 20/22)

| # | 症状 | 根因/解法 |
|---|---|---|
| 20 | 上车 10 秒 NameError 死 | entry 缺 import(`shutil` 都能忘)——铁律 1 的原型案例 |
| 22 | `torch.OutOfMemoryError`(A10G 22G,batch8@576) | batch 减半+accum 翻倍(有效 batch 不变);ROUNDS 配置表加 per-round batch/accum 键;rfdetr 1.11.2 无 AMP 参数可调 |

## 五、容量与凭证(坑 7/16/17)

| # | 症状 | 根因/解法 |
|---|---|---|
| 7 | `ExpiredTokenException` | SSO 链式凭证 1h TTL;恢复=NO_PROXY 直连+清过期 cache+链式刷新脚本(`tools/aws_chain_refresh.py`);**凭证 json 推远端要 rm 后重推——同字节数会被 SKIP 陷阱挡住** |
| 16 | 发车 `ResourceLimitExceeded` 或排 1.5h+ | 账号每机型配额=1;**Pending 不计费但 watcher 的 InProgress 判定看不见它**;双池(g6+g5)对冲,先上车者留;watcher 的 lane_busy 异常吞噬会误判空闲乱发车 |
| 17 | 收割时连续 400 Bad Request | 凭证换代瞬间签名失效,非对象问题;断点续传重跑自动补 |

## 六、本地工具链与数据搬运(坑 6/8/9/10/12)

| # | 症状 | 根因/解法 |
|---|---|---|
| 6 | boto3/aws 偶发 SSLEOF | Clash 层瞬断,重试即过;SageMaker 控制面高发,**S3 数据面不受影响**;Python 脚本用 `ProxyHandler({})` 直连国内端点 |
| 8 | Roboflow 403 | Cloudflare 盾,curl/requests 全废——浏览器直下或 API key |
| 9 | Git Bash 里 `/` 开头参数变形 | `MSYS_NO_PATHCONV=1`;**纯路径参数(如 `/root/...`)会被改写成 `C:\Program Files\Git\root\...` 传给 Windows Python=Errno2/惨案** |
| 10 | 容器内 `aws: command not found` | 容器只有 Python——一律 boto3 |
| 12 | court 模型换域检出 0% | 澳门拟合≠泛化,域外别用 |

## 七、附:本手册之外的血泪补丁(2026-10-08 迁移战役新增,候选入册)

- **大文件 sftp 单流死**:paramiko put 2.9G/400M 均 "Failure",100MB@69s 全通——**阈值是流时长(~2-3min)不是体积**;分片 ≤100MB 稳。
- **rscp 目录尾斜杠**:传 `/root/xxx/`(目录)给 sftp.put=必 Failure——remote 以目录结尾时自动拼 basename。
- **exec 同步等待被切**:远端大解压用 nohup/screen,SSH 断开不杀进程,但同步等它的本地命令会误报 ABORT。
- **凭证文件同长度 SKIP**:按 size 判等的续传逻辑对"等长不同内容"的 token json 失效——加 pushed_at 字段或先 rm。

---
*提炼:主Agent(L2)第 294 轮,2026-10-08;作业总数 94,踩坑成本 ~$25 学费。*
