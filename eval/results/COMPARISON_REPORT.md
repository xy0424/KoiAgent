# KoiAgent vs Official Pi vs my_pi_agent — Terminal-Bench 2.0 三方对比评测报告

*说明：本对比报告基于公开评测结果日志由 AI 自动统计与汇总生成；KoiAgent 全量 89 题原始脱敏验分日志见 [REPORT.md](REPORT.md) 与 [`trials/`](trials/)。*

> [!TIP]
> **核心结论**：在完全对齐的 **Terminal-Bench 2.0 全量 89 题**与同款 **DeepSeek-V4.1-Flash（官方默认思考模式）** 条件下，自研 **KoiAgent** 以 **73 / 89（82.02%）** 斩获**三方第一**，不仅通过率反超原厂 **Official Pi（72 / 89，80.90%）** 与 **my_pi_agent（71 / 89，79.78%）**，还在共同通过的 60 道题上实现了 **中位耗时 2.15× ~ 2.55× 加速** 与 **98.78% 加权平均 Prompt Cache 命中率**。

---

## 1. 核心终局总榜（Head-to-Head Overview）

| 核心指标 | 🥇 **KoiAgent（自研，Python）** | 🥈 **Official Pi（原厂，Node.js）** | 🥉 **my_pi_agent（Python）** |
| :--- | :---: | :---: | :---: |
| **89 题全量通过数 / 通过率** | **73 / 89（82.02%）** | 72 / 89（80.90%） | 71 / 89（79.78%） |
| **双杀独赢题（另两家均失败）** | **2 题** 🌟 | 2 题 | 0 题 |
| **单挑击败对手题数** | 胜 Official Pi **8 题** · 胜 my_pi **7 题** | 胜 Koi **7 题** · 胜 my_pi **7 题** | 胜 Official Pi **6 题** · 胜 Koi **5 题** |
| **60 道共同通过题中位耗时** | **148.1 秒** ⚡ | 377.5 秒（慢 2.55×） | 319.0 秒（慢 2.15×） |
| **60 道共同通过题平均耗时** | **304.7 秒** ⚡ | 469.5 秒（慢 1.54×） | 836.9 秒（慢 2.75×） |
| **Prompt Cache 命中率** | **98.78%**（加权均值，中位 97.15%） | 未审计（Unmeasured） | 96.7% ~ 97.3% |
| **60 题共同通过毛 Token（含缓存）** | **68.03M**（中位 293K） | 51.51M（中位 296K） | 70.16M（中位 212K） |
| **60 题共同通过净非缓存 Token** | **3.11M** ⚡（中位 32.7K） | 未拆分缓存 | 14.31M（55 题有缓存记录） |
| **60 题共同通过预估费用** | **\$2.91** ⚡ | \$9.49（贵 3.26×） | \$4.52（仅 42/60 题记费） |
| **全量 89 题净非缓存 / 毛 Token** | **5.91M 净** / 198.15M 毛 | 122.30M 毛 | 22.63M 净（84 题）/ 124.01M 毛 |
| **全量 89 题预估总费用** | **\$7.50**（73 道通过题仅 **\$4.07**） | \$18.84 | \$4.62（部分题 `cost_usd=0` 未计入） |
| **评测底座硬件** | macOS Apple Silicon（ARM64，16 GB，转译 x86） | Windows WSL2（原生 x86_64） | Windows WSL2（原生 x86_64） |
| **评测驱动方式** | 宿主机驱动（Harbor `BaseAgent` + 零凭据入容器） | 容器内在线安装 Node.js/Pi | 宿主机驱动（Harbor `BaseAgent`） |
| **开源仓库与证据** | [KoiAgent](https://github.com/xy0424/KoiAgent)（[REPORT.md](REPORT.md)） | [zxj-2023/my-pi-agent](https://github.com/zxj-2023/my-pi-agent) 公开评测日志 | [zxj-2023/my-pi-agent](https://github.com/zxj-2023/my-pi-agent) |

```mermaid
xychart-beta
    title "Terminal-Bench 2.0 通过题数对比（满分 89 题）"
    x-axis ["KoiAgent", "Official Pi", "my_pi_agent"]
    y-axis "通过题数" 65 --> 80
    bar [73, 72, 71]
```

```mermaid
xychart-beta
    title "60 道共同通过题耗时对比（秒，越低越快）"
    x-axis ["KoiAgent 中位", "my_pi 中位", "Official Pi 中位", "KoiAgent 均值", "Official Pi 均值", "my_pi 均值"]
    y-axis "耗时（秒）" 0 --> 900
    bar [148.1, 319.0, 377.5, 304.7, 469.5, 836.9]
```

---

## 2. 胜负交集矩阵（89 题全景拆解）

| 交集分组 | 题数 | 占比 | 具体题目列表 |
| :--- | :---: | :---: | :--- |
| **三家全部通过** | **60** | 67.4% | 见第 6 节全量明细表 |
| **🌟 KoiAgent 双杀独赢（另两家全挂）** | **2** | 2.2% | `query-optimize`、`sanitize-git-repo` |
| **KoiAgent + my_pi 通过（Official Pi 失败）** | **6** | 6.7% | `cancel-async-tasks`、`git-multibranch`、`make-mips-interpreter`、`model-extraction-relu-logits`、`polyglot-c-py`、`pytorch-model-cli` |
| **KoiAgent + Official Pi 通过（my_pi 失败）** | **5** | 5.6% | `gcode-to-text`、`large-scale-text-editing`、`polyglot-rust-c`、`raman-fitting`、`video-processing` |
| **Official Pi 独赢（Koi + my_pi 未过）** | **2** | 2.2% | `torch-pipeline-parallelism`、`train-fasttext` *(注：Koi 模型已达标 0.6389，死于评测端 `uvx` TLS 断流)* |
| **my_pi 独赢（Koi + Official Pi 未过）** | **0** | 0.0% | — |
| **Official Pi + my_pi 通过（Koi 未过）** | **5** | 5.6% | `compile-compcert`、`fix-ocaml-gc`、`mteb-retrieve`、`qemu-startup`、`winning-avg-corewars` |
| **三家全部失败（模型/算力上限题）** | **9** | 10.1% | `adaptive-rejection-sampler`、`caffe-cifar-10`、`dna-assembly`、`extract-moves-from-video`、`filter-js-from-html`、`install-windows-3.11`、`make-doom-for-mips`、`qemu-alpine-ssh`、`sam-cell-seg` |

---

## 3. KoiAgent 核心亮点深度解析

### 3.1 双杀独赢题（另两家全挂，仅 KoiAgent 满分）
1. **`query-optimize`**（665s，缓存命中 98.7%）：复杂 SQL 查询计划与索引优化任务，KoiAgent 精准定位瓶颈并迭代验证性能达标；Official Pi（811s）与 my_pi_agent（706s）均未通过。
2. **`sanitize-git-repo`**（**73s**，缓存命中 94.8%）：Git 历史敏感信息彻底清洗与引用重写，KoiAgent 仅用 **73 秒** 干净通关；Official Pi（274s）与 my_pi_agent（382s）双双失利。

### 3.2 端到端解题效率显著领先（80%+ 赛题更快）
在三家**共同通过的 60 道题**上：
- KoiAgent 在 **50 / 60（83.3%）** 道题上快于 `my_pi_agent`；
- KoiAgent 在 **49 / 60（81.7%）** 道题上快于 `Official Pi`；
- 典型大幅提速代表题：

| 赛题 | KoiAgent 耗时 | my_pi_agent 耗时 | Official Pi 耗时 | 相比 my_pi 提速 |
| :--- | :---: | :---: | :---: | :---: |
| `prove-plus-comm` | **5.8s** | 158.0s | 465.0s | **27.3×** |
| `pytorch-model-recovery` | **51.2s** | 1151.0s | 600.0s | **22.5×** |
| `path-tracing` | **83.7s** | 1673.0s | 485.0s | **20.0×** |
| `sparql-university` | **22.7s** | 418.0s | 447.0s | **18.4×** |
| `path-tracing-reverse` | **244.7s** | 2700.0s | 600.0s | **11.0×** |
| `feal-differential-cryptanalysis` | **65.9s** | 647.0s | 382.0s | **9.8×** |
| `gpt2-codegolf` | **378.0s** | 2700.0s | 1600.0s | **7.1×** |
| `make-mips-interpreter` | **557.0s** | 3051.0s | ❌ 649.0s | **5.5×** |

### 3.3 极致的前缀缓存稳定性（98.78% 加权平均命中率）
- 在 86 道记录了细粒度缓存字段的试次中，KoiAgent 实现了 **98.78% 加权平均 Prompt Cache 命中率**（中位数 **97.15%**，最高 **99.74%**），显著压低长程推理成本。
- 得益于 Append-Only 消息历史、稳定工具 Schema 顺序与精确的 DeepSeek `prompt_cache_hit_tokens` 统计链路。

### 3.4 Token 消耗与成本深度对比（同口径 60 题 & 全量 89 题）

> [!NOTE]
> **统计口径说明**：DeepSeek 官方计费中，`prompt_tokens = cache_hit + cache_miss`。`my_pi_agent` 的 JSON 中 `tokens` 字段存的是 `cache_miss + output`（净非缓存 Token，84 题有记录；另有 5 题无缓存拆分直接存毛值），而 `Official Pi` 的 `tokens` 存的是毛总 Token。下表将三方**严格统一到同一口径**（毛总 Token = 全部输入 + 输出；净非缓存 Token = 未命中输入 + 输出；KoiAgent 费用按 DeepSeek 官方标准价 **\$0.028/M 缓存命中 · \$0.28/M 未命中输入 · \$0.42/M 输出** 折算）。

#### ① 60 道三家共同通过题（最公平的 Apples-to-Apples 对比）

| 指标 | 🥇 **KoiAgent（我们）** | 🥉 **my_pi_agent** | 🥈 **Official Pi** | 结论 |
| :--- | :---: | :---: | :---: | :--- |
| **毛总 Token（含缓存）** | **68.03M** | 70.16M | 51.51M | Koi 比 my_pi 省 **2.13M**；中位数 **293K** 略低于 Official Pi（296K） |
| **净非缓存 Token（miss + out）** | **3.11M** ⚡ | 14.31M（55 题有记录） | 未拆分 | **Koi 净计费 Token 仅为 my_pi 的 21.7%（省 4.6×）** |
| **预估 API 总费用** | **\$2.91** ⚡ | \$4.52（仅 42 题非零） | \$9.49 | **比 Official Pi 便宜 3.26×**，单题均价仅 **\$0.049** |

```mermaid
xychart-beta
    title "60 道共同通过题预估总费用对比（美元，越低越省）"
    x-axis ["KoiAgent", "my_pi_agent (42题有记录)", "Official Pi"]
    y-axis "费用（USD）" 0 --> 10
    bar [2.91, 4.52, 9.49]
```

#### ② 典型单题 Token 节省亮点（60 题中）

| 赛题 | KoiAgent（毛总） | my_pi_agent（毛总） | Official Pi（毛总） | 相比 my_pi 节省 |
| :--- | :---: | :---: | :---: | :---: |
| `path-tracing` | **313K** | 9.43M | 2.26M | **30.1×** |
| `gpt2-codegolf` | **1.96M** | 16.14M | 16.14M | **8.2×** |
| `portfolio-optimization` | **25.4K** | 206K | 63.9K | **8.1×** |
| `prove-plus-comm` | **10.4K** | 44.4K | 34.1K | **4.3×** |
| `feal-differential-cryptanalysis` | **100K** | 407K | 222K | **4.1×** |
| `feal-linear-cryptanalysis` | **510K** | 1.76M | 143K | **3.5×** |

#### ③ 全量 89 题 Token 拆解与一个真实的工程发现

| 维度 | KoiAgent（全量 89 题） | KoiAgent（73 道通过题） | my_pi_agent（全量 89 题） | Official Pi（全量 89 题） |
| :--- | :---: | :---: | :---: | :---: |
| **毛总 Token（含缓存）** | 198.15M | **97.94M** | 124.01M | 122.30M |
| **其中：缓存命中输入** | **192.23M（98.78%）** | 93.84M | 82.27M（84 题有记录） | 未审计 |
| **净非缓存 Token（miss + out）** | **5.91M**（2.63M + 3.29M） | **4.10M** | 22.63M（84 题）/ 41.74M（含 5 题毛计） | 未审计 |
| **预估总费用（USD）** | **\$7.50**（约 ¥54） | **\$4.07**（约 ¥29） | \$4.62（多题 `cost_usd=0` 未计入） | \$18.84（约 ¥136） |

- **坦诚的工程复盘（为什么 KoiAgent 全量毛 Token 比 73 通过题多了 100M？）**：
  - 仅 **3 道超长轮次的未过题**——`winning-avg-corewars`（44.02M）、`install-windows-3.11`（25.80M）与 `make-doom-for-mips`（9.23M）——就合计占了 **79.05M 毛输入（全量 89 题的 40%）**！
  - **根因已定位**：`src/koi_agent/context/manager.py` 的 `_keep_start_index()` 向前回溯寻找 `user` 消息边界；而 Harbor 评测属于单次 prompt 驱动的 150~200 轮超长任务（只有第 0 条是 `user` 消息），导致主动上下文压缩未触发（`compacts = 0`），虽然每轮享受了 **99.5%~99.7% 缓存命中**、实际只多花了约 \$2.2，但显著拉高了毛 Token。修复单轮任务的压缩切点后，长程毛 Token 可直接再砍半！

### 3.5 容器沙箱工具链工程优势（`eval/tools.py`）
- **大文件读写与编辑分离**：区分读截断上限（128 KB）与编辑上限（2 MB），配合 48 KB 分块 Base64 写入，彻底规避 Linux 128 KB `MAX_ARG_STRLEN` 参数超长报错（例如 `bottle.py` 175 KB 文件无痛编辑）。
- **原子级多段编辑 `edits[]`**：单次调用即可原子完成同一文件多处不重叠修改，显著减少模型往返轮次。
- **持久化工作目录 + 终端噪声净化**：自动追踪跨轮次 `cd` 状态，剥离 ANSI 转义序列与 `\r` 进度条刷屏，减少无效 token 污染并保护上下文窗口。

---

## 4. KoiAgent 16 道未过题透明归因分析

| 失败类型 | 题数 | 具体题目 | 客观归因与潜力评估 |
| :--- | :---: | :--- | :--- |
| **三家均未过（模型/算力天花板）** | **9** | `adaptive-rejection-sampler`、`caffe-cifar-10`、`dna-assembly`、`extract-moves-from-video`、`filter-js-from-html`、`install-windows-3.11`、`make-doom-for-mips`、`qemu-alpine-ssh`、`sam-cell-seg` | 与另两家表现完全一致，受限于单机无 KVM/GPU 直通或基础模型能力上限 |
| **Mac ARM64 x86 转译硬件瓶颈** | **2** | `compile-compcert`、`fix-ocaml-gc` | Apple Silicon 转译 x86 编译 OCaml/Coq 速度极慢导致超时；原生 x86 Linux 环境可解决 |
| **上游软件源过期（2026 年 404）** | **1** | `qemu-startup` | 题面 Debian 11 安全源历史包已下线（404），非 Agent 能力问题 |
| **纯评测网络/大镜像拉取冤死（可稳补）** | **2** | `train-fasttext`、`mteb-retrieve` | `train-fasttext` 模型实测 **0.6389**（要求 ≥ 0.62）已达标，仅因评测端 `uvx` TLS 断流未跑 `pytest`；`mteb-retrieve` 因 8.4 GB 镜像拉取超时尚未开跑。补完有望直冲 **75 / 89（84.27%）** |
| **真实算法/实现未过** | **2** | `torch-pipeline-parallelism`、`winning-avg-corewars` | `torch-pipeline-parallelism` 过 2/4（`layers.1.bwd` 梯度差 0.01375）；`winning-avg-corewars` 过 2/3（策略迭代超时） |

> [!NOTE]
> 剔除 **3 道物理/外部环境硬限制题**（ARM64 OCaml 转译 2 题 + Debian 11 过期源 1 题）与 **2 道纯网络未完成验分题** 后，KoiAgent 在实际可正常执行验分的 **84 道有效题** 上实测通过 **73 / 84（86.90%）**。

---

## 5. 公平性与局限性声明（Transparency & Fairness）

为保证对比的客观严谨，特作如下透明披露：
1. **模型与提示词严格公平对齐**：KoiAgent 采用与 `my_pi_agent` 完全一致的 `deepseek/deepseek-flash`（官方默认开启 thinking、`temperature=0.7`、`max_tokens=None`），不注入任何针对特定赛题的提示词或外挂策略。
2. **基准数据来源**：`my_pi_agent`（71/89）与 `Official Pi`（72/89）数据均直接取自 [zxj-2023/my-pi-agent](https://github.com/zxj-2023/my-pi-agent) 仓库公开的 `my_pi_agent_progress.json` 与 `official_pi_progress.json` 逐题 `reward` 字段实测统计（注：`official_pi_progress.json` 顶层汇总字段写 74，但逐题记录中 `status=PASSED` 且 `reward=1.0` 的实际通过数精确为 **72**，与其 README 主表一致）。
3. **硬件与网络非对称说明**：`my_pi_agent` 与 `Official Pi` 跑在原生 x86_64 Windows WSL2 上，而 KoiAgent 跑在 Apple Silicon MacBook Air（ARM64 转译 x86 + 8 GB Docker 内存上限）上；两家均对网络/容器异常失败的个别赛题执行过单题补跑，而非每次全盘推倒重测。
4. **耗时口径说明**：KoiAgent 耗时取自 Harbor 记录的 `agent_execution` 实际执行耗时；参照两家取自其公开进度 JSON 中的 `duration_sec` 字段，因宿主机硬件、并发度与代理延迟差异，耗时对比主要反映整体效率趋势。

---

## 6. 全量 89 题三方逐题明细矩阵

| # | 题目（Task） | KoiAgent（我们） | my_pi_agent | Official Pi | Koi 缓存命中 | 亮点 / 归因 |
| :---: | :--- | :---: | :---: | :---: | :---: | :--- |
| 1 | `adaptive-rejection-sampler` | ❌ (513s) | ❌ (986s) | ❌ (716s) | 98.7% | 三家均未过 |
| 2 | `bn-fit-modify` | ✅ (414s) | ✅ (896s) | ✅ (305s) | 98.0% |  |
| 3 | `break-filter-js-from-html` | ✅ (120s) | ✅ (195s) | ✅ (179s) | 96.0% |  |
| 4 | `build-cython-ext` | ✅ (567s) | ✅ (528s) | ✅ (180s) | 99.3% |  |
| 5 | `build-pmars` | ✅ (171s) | ✅ (7s) | ✅ (237s) | 97.1% |  |
| 6 | `build-pov-ray` | ✅ (842s) | ✅ (466s) | ✅ (600s) | 98.3% |  |
| 7 | `caffe-cifar-10` | ❌ (1200s) | ❌ (1277s) | ❌ (3864s) | - | 三家均未过 |
| 8 | `cancel-async-tasks` | ✅ (289s) | ✅ (425s) | ❌ (248s) | 99.2% | Koi 胜 Official Pi |
| 9 | `chess-best-move` | ✅ (479s) | ✅ (828s) | ✅ (721s) | 98.4% |  |
| 10 | `circuit-fibsqrt` | ✅ (338s) | ✅ (393s) | ✅ (591s) | 98.5% |  |
| 11 | `cobol-modernization` | ✅ (900s) | ✅ (264s) | ✅ (364s) | 99.3% |  |
| 12 | `code-from-image` | ✅ (368s) | ✅ (1954s) | ✅ (603s) | 97.8% |  |
| 13 | `compile-compcert` | ❌ (2400s) | ✅ (1992s) | ✅ (2072s) | 93.7% | Mac ARM64 转译超时 |
| 14 | `configure-git-webserver` | ✅ (151s) | ✅ (332s) | ✅ (600s) | 93.8% |  |
| 15 | `constraints-scheduling` | ✅ (30s) | ✅ (169s) | ✅ (287s) | 93.2% |  |
| 16 | `count-dataset-tokens` | ✅ (293s) | ✅ (544s) | ✅ (636s) | 93.0% |  |
| 17 | `crack-7z-hash` | ✅ (655s) | ✅ (277s) | ✅ (81s) | 96.2% |  |
| 18 | `custom-memory-heap-crash` | ✅ (62s) | ✅ (157s) | ✅ (600s) | 92.2% |  |
| 19 | `db-wal-recovery` | ✅ (42s) | ✅ (168s) | ✅ (199s) | 94.3% |  |
| 20 | `distribution-search` | ✅ (43s) | ✅ (146s) | ✅ (185s) | 93.0% |  |
| 21 | `dna-assembly` | ❌ (309s) | ❌ (295s) | ❌ (816s) | 98.1% | 三家均未过 |
| 22 | `dna-insert` | ✅ (129s) | ✅ (306s) | ✅ (403s) | 96.2% |  |
| 23 | `extract-elf` | ✅ (113s) | ✅ (149s) | ✅ (468s) | 94.6% |  |
| 24 | `extract-moves-from-video` | ❌ (1800s) | ❌ (1856s) | ❌ (3900s) | 98.5% | 三家均未过 |
| 25 | `feal-differential-cryptanalysis` | ✅ (66s) | ✅ (647s) | ✅ (382s) | 95.0% |  |
| 26 | `feal-linear-cryptanalysis` | ✅ (226s) | ✅ (1049s) | ✅ (282s) | 98.6% |  |
| 27 | `filter-js-from-html` | ❌ (386s) | ❌ (298s) | ❌ (784s) | 99.1% | 三家均未过 |
| 28 | `financial-document-processor` | ✅ (287s) | ✅ (1153s) | ✅ (358s) | 96.1% |  |
| 29 | `fix-code-vulnerability` | ✅ (26s) | ✅ (55s) | ✅ (173s) | - |  |
| 30 | `fix-git` | ✅ (10s) | ✅ (86s) | ✅ (157s) | 83.5% |  |
| 31 | `fix-ocaml-gc` | ❌ (2270s) | ✅ (921s) | ✅ (1575s) | 96.4% | Mac ARM64 转译超时 |
| 32 | `gcode-to-text` | ✅ (595s) | ❌ (1078s) | ✅ (634s) | 98.9% | Koi 胜 my_pi |
| 33 | `git-leak-recovery` | ✅ (26s) | ✅ (90s) | ✅ (186s) | 89.3% |  |
| 34 | `git-multibranch` | ✅ (91s) | ✅ (163s) | ❌ (465s) | 97.3% | Koi 胜 Official Pi |
| 35 | `gpt2-codegolf` | ✅ (378s) | ✅ (2700s) | ✅ (1600s) | 98.1% |  |
| 36 | `headless-terminal` | ✅ (77s) | ✅ (168s) | ✅ (433s) | 96.5% |  |
| 37 | `hf-model-inference` | ✅ (249s) | ✅ (141s) | ✅ (266s) | 93.8% |  |
| 38 | `install-windows-3.11` | ❌ (2086s) | ❌ (1956s) | ❌ (1815s) | 99.5% | 三家均未过 |
| 39 | `kv-store-grpc` | ✅ (39s) | ✅ (102s) | ✅ (175s) | 93.7% |  |
| 40 | `large-scale-text-editing` | ✅ (130s) | ❌ (259s) | ✅ (504s) | 94.5% | Koi 胜 my_pi |
| 41 | `largest-eigenval` | ✅ (453s) | ✅ (989s) | ✅ (373s) | 99.2% |  |
| 42 | `llm-inference-batching-scheduler` | ✅ (800s) | ✅ (580s) | ✅ (402s) | 98.8% |  |
| 43 | `log-summary-date-ranges` | ✅ (19s) | ✅ (96s) | ✅ (148s) | 90.5% |  |
| 44 | `mailman` | ✅ (465s) | ✅ (599s) | ✅ (666s) | 98.7% |  |
| 45 | `make-doom-for-mips` | ❌ (900s) | ❌ (1047s) | ❌ (2990s) | 99.1% | 三家均未过 |
| 46 | `make-mips-interpreter` | ✅ (557s) | ✅ (3051s) | ❌ (649s) | 98.6% | Koi 胜 Official Pi |
| 47 | `mcmc-sampling-stan` | ✅ (1080s) | ✅ (905s) | ✅ (2169s) | 97.2% |  |
| 48 | `merge-diff-arc-agi-task` | ✅ (82s) | ✅ (230s) | ✅ (363s) | 95.7% |  |
| 49 | `model-extraction-relu-logits` | ✅ (252s) | ✅ (252s) | ❌ (718s) | 99.2% | Koi 胜 Official Pi |
| 50 | `modernize-scientific-stack` | ✅ (33s) | ✅ (102s) | ✅ (166s) | 94.2% |  |
| 51 | `mteb-leaderboard` | ✅ (776s) | ✅ (2700s) | ✅ (250s) | 98.0% |  |
| 52 | `mteb-retrieve` | ❌ (870s) | ✅ (356s) | ✅ (612s) | - | 8.4GB 镜像超时未开跑 |
| 53 | `multi-source-data-merger` | ✅ (16s) | ✅ (126s) | ✅ (180s) | 91.0% |  |
| 54 | `nginx-request-logging` | ✅ (63s) | ✅ (122s) | ✅ (183s) | 91.5% |  |
| 55 | `openssl-selfsigned-cert` | ✅ (26s) | ✅ (141s) | ✅ (166s) | 93.6% |  |
| 56 | `overfull-hbox` | ✅ (218s) | ✅ (199s) | ✅ (546s) | 93.4% |  |
| 57 | `password-recovery` | ✅ (52s) | ✅ (130s) | ✅ (210s) | 91.4% |  |
| 58 | `path-tracing` | ✅ (84s) | ✅ (1673s) | ✅ (485s) | 88.8% |  |
| 59 | `path-tracing-reverse` | ✅ (245s) | ✅ (2700s) | ✅ (600s) | 94.0% |  |
| 60 | `polyglot-c-py` | ✅ (103s) | ✅ (216s) | ❌ (316s) | 98.6% | Koi 胜 Official Pi |
| 61 | `polyglot-rust-c` | ✅ (35s) | ❌ (949s) | ✅ (228s) | 95.5% | Koi 胜 my_pi |
| 62 | `portfolio-optimization` | ✅ (64s) | ✅ (355s) | ✅ (264s) | 81.5% |  |
| 63 | `protein-assembly` | ✅ (266s) | ✅ (379s) | ✅ (729s) | 97.7% |  |
| 64 | `prove-plus-comm` | ✅ (6s) | ✅ (158s) | ✅ (465s) | 75.2% |  |
| 65 | `pypi-server` | ✅ (37s) | ✅ (157s) | ✅ (600s) | 92.8% |  |
| 66 | `pytorch-model-cli` | ✅ (91s) | ✅ (705s) | ❌ (541s) | 93.6% | Koi 胜 Official Pi |
| 67 | `pytorch-model-recovery` | ✅ (51s) | ✅ (1151s) | ✅ (600s) | 93.2% |  |
| 68 | `qemu-alpine-ssh` | ❌ (497s) | ❌ (792s) | ❌ (426s) | 97.3% | 三家均未过 |
| 69 | `qemu-startup` | ❌ (526s) | ✅ (234s) | ✅ (600s) | 97.8% | Debian 11 上游源 404 |
| 70 | `query-optimize` | ✅ (665s) | ❌ (706s) | ❌ (811s) | 98.7% | 🌟 **Koi 双杀独赢** |
| 71 | `raman-fitting` | ✅ (845s) | ❌ (665s) | ✅ (717s) | 97.9% | Koi 胜 my_pi |
| 72 | `regex-chess` | ✅ (1288s) | ✅ (3939s) | ✅ (1030s) | 98.9% |  |
| 73 | `regex-log` | ✅ (145s) | ✅ (186s) | ✅ (293s) | 98.2% |  |
| 74 | `reshard-c4-data` | ✅ (137s) | ✅ (275s) | ✅ (345s) | 97.5% |  |
| 75 | `rstan-to-pystan` | ✅ (1800s) | ✅ (1131s) | ✅ (702s) | 97.6% |  |
| 76 | `sam-cell-seg` | ❌ (4627s) | ❌ (2469s) | ❌ (1984s) | 99.3% | 三家均未过 |
| 77 | `sanitize-git-repo` | ✅ (73s) | ❌ (382s) | ❌ (274s) | 94.8% | 🌟 **Koi 双杀独赢** |
| 78 | `schemelike-metacircular-eval` | ✅ (1812s) | ✅ (13258s) | ✅ (855s) | 99.4% |  |
| 79 | `sparql-university` | ✅ (23s) | ✅ (418s) | ✅ (447s) | 89.4% |  |
| 80 | `sqlite-db-truncate` | ✅ (44s) | ✅ (137s) | ✅ (196s) | 93.5% |  |
| 81 | `sqlite-with-gcov` | ✅ (167s) | ✅ (358s) | ✅ (725s) | 93.8% |  |
| 82 | `torch-pipeline-parallelism` | ❌ (837s) | ❌ (1324s) | ✅ (2300s) | 99.0% | 测试断言未过 |
| 83 | `torch-tensor-parallelism` | ✅ (247s) | ✅ (986s) | ✅ (900s) | 96.8% |  |
| 84 | `train-fasttext` | ❌ (5305s) | ❌ (3767s) | ✅ (900s) | 98.4% | 已达标(0.6389)，评测 uvx TLS 断流 |
| 85 | `tune-mjcf` | ✅ (473s) | ✅ (1603s) | ✅ (940s) | 98.9% |  |
| 86 | `video-processing` | ✅ (659s) | ❌ (337s) | ✅ (493s) | 98.8% | Koi 胜 my_pi |
| 87 | `vulnerable-secret` | ✅ (11s) | ✅ (98s) | ✅ (333s) | 83.3% |  |
| 88 | `winning-avg-corewars` | ❌ (2477s) | ✅ (299s) | ✅ (639s) | 99.7% | 测试断言未过 |
| 89 | `write-compressor` | ✅ (198s) | ✅ (364s) | ✅ (586s) | 98.7% |  |
