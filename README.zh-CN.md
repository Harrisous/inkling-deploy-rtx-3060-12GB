[English](README.md) · **简体中文**

# 在 RTX 3060 12 GB 上部署 Inkling 2 Mini

这是 Thinking Machines Lab 的 [Inkling 2 Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini)（26.4B 参数，
循环式 MoE）在单张 12 GB NVIDIA 显卡上的开箱即用部署：由 [Strata](https://github.com/Niko1221/Strata) 引擎配合
**DFlash 2 drafter** 提供兼容 OpenAI 和 Anthropic 的 API。

Strata 0.2.23 在 RTX 3060 上默认只能以每秒 40 个 token、不带 drafter 的方式运行这个模型。本仓库把短 prompt 提到约
87 tok/s，对话在 16K token 以内时保持在 70 左右。做法是重新划分这 12 GiB 显存在 expert 权重、drafter 和
对话记忆（K/V）之间的分配，再加两个很小的引擎补丁。

## 结果

以下是测试机上的解码速度（tokens/s）。测试机是一张接在 PCIe x4 链路上的 RTX 3060 12 GB，[详见下文](#测试机)。
每次只发一个请求，关闭思考，temperature 为 0。短 prompt 生成 256 个 token，每个数字是 3 轮的中位数。
最后三列是模型读完对应长度的文档之后的解码速度。

| 配置 | code | chat | count | json | **均值** | 4.6K 之后 | 13.5K 之后 | 27K 之后 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Strata 0.2.23 出厂默认 | 39.7 | 40.7 | 41.2 | 40.4 | **40.5** | 38.4 | 15.9 | 7.8 |
| 官方镜像 + 调优参数（`docker-compose.stock.yml`） | 69.1 | 60.0 | 129.1 | 74.6 | **83.2** | 67.2 | 69.0 | 18.7 |
| **补丁版引擎（`docker-compose.yml`，默认）** | 71.4 | 63.6 | 134.9 | 78.8 | **87.1** | 73.6 | 69.1 | 41.3 |
| 补丁版引擎，短 prompt 变体 | 76.3 | 62.6 | 136.5 | 80.2 | **88.9** | 73.6 | 57.0 | 33.1 |

- 默认配置在短 prompt 上是出厂速度的 2.2 倍，13.5K token 之后是 4.3 倍，27K 之后是 5.3 倍。
- “count”（从 1 数到 150）是最容易预测的文本，代表 drafter 的最好情况；“chat”（自由散文）代表最差情况。
  真实任务介于两者之间。
- 所有配置读取 prompt 的速度都是每秒 700 到 800 个 token：13.5K token 的文档第一次读要 18 秒，命中缓存后 0.05 秒。
- 不同轮次之间数字大约波动 1 tok/s，code 这一项最多波动 3。
- 在此之前，别人公开的这个模型在真实 RTX 3060 12 GB 上的最好成绩是 45 到 67 tok/s
  （见[前人方案调研](docs/prior-art.md)，以及其中说明的局限）。
- 这并不是在这张卡上运行该模型的最快方式。一个 llama.cpp 分支配合 2-bit GGUF 在这台机器上的解码速度约为
  116 tok/s，但有代价：见[与其他运行方式的比较](#与其他运行方式的比较)。

用 `./scripts/bench-all.sh` 可以复现（约 12 分钟）。原始结果在 [`bench/results/`](bench/results)。

## 快速开始

需要：一张 12 GB 的 NVIDIA 显卡（在 RTX 3060 上调优）、580 或更新的驱动、装好
[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
的 Docker、约 20 GB 空闲内存，首次构建约需 40 GB 磁盘（之后占 17 GB）。

```bash
git clone git@github.com:Harrisous/inkling-deploy-rtx-3060-12GB.git
cd inkling-deploy-rtx-3060-12GB
./scripts/init-env.sh          # 生成 .env：你的 uid/gid 和一个随机 API key
docker compose up -d           # 首次：编译引擎（约 10 分钟）并下载模型（11.7 GB）
docker compose logs -f         # 等到出现 "Serving on port 8080"
./scripts/smoke.py             # 聊天、流式、思考、工具调用、图片、长上下文：共 10 项检查
```

服务监听 `http://127.0.0.1:8090`（仅本机可访问）。用 `docker compose down` 停止，模型保留在 `./data` 里。

**不想编译？** `docker compose -f docker-compose.stock.yml up -d` 直接使用 Strata 官方镜像和不需要补丁的那部分设置，
速度略低（见上表），本页其余内容同样适用。

### 调用

```bash
API_KEY=$(sed -n 's/^API_KEY=//p' .env)
curl -s http://127.0.0.1:8090/v1/chat/completions \
  -H "Authorization: Bearer $API_KEY" -H "Content-Type: application/json" \
  -d '{"model": "inkling-2-mini-sq-10", "messages": [{"role": "user", "content": "Hello!"}], "max_tokens": 200}'
```

| | |
| --- | --- |
| OpenAI 兼容的 base URL | `http://127.0.0.1:8090/v1` |
| Anthropic 兼容的 base URL（Claude Code 等） | `http://127.0.0.1:8090` |
| 模型名 | `inkling-2-mini-sq-10` |
| API key | `.env` 里的 `API_KEY` 一行 |

关于这个模型，model card 和 Strata 的说明里有几点值得知道：

- **务必传 `max_tokens`。** 模型有可能陷入很长的推理循环。
- **不指定时默认以 “low” 级别思考。** `"reasoning_effort": "none"` 会直接作答，本页的速度数字都用它；
  `"low"`、`"medium"`、`"high"` 会先思考，并在 `reasoning_content` 里返回思考内容。
- **采样默认 temperature 为 1.0**，这是 model card 给的值。需要可复现的回答时传 `"temperature": 0`。
- **支持图片**（`image_url` 内容块）。图片在 CPU 上读取，显存全部留给模型：每张图几秒钟。
- **一次处理一个请求。** 多出来的请求会排队，不会被拒绝。

## 脚本

| 脚本 | 作用 |
| --- | --- |
| `scripts/init-env.sh` | 由 `.env.example` 生成 `.env`（`--force` 重新生成并保留原来的 key） |
| `scripts/status.sh` | 查看运行中的引擎把东西放在了哪里：experts、对话记忆、drafter、剩余显存 |
| `scripts/smoke.py` | 对运行中的服务做 10 项功能检查 |
| `scripts/bench.py` | 本页所有数字背后的速度测试（`--check` 跑 6 道正确性自检题） |
| `scripts/bench-all.sh` | 依次启动、测量、停止上表里的每一种配置 |
| `scripts/summarize.py` | 把 `bench/results/*.json` 汇总成上面的表 |
| `scripts/build-engine.sh` | 手动构建补丁版引擎镜像（首次 `up` 时 compose 会自动构建） |

这些脚本只依赖一台干净 Ubuntu 自带的东西：bash、python3 和 Docker。

## 为什么出厂默认在这张卡上慢

Inkling 2 Mini 的每个 token 要经过 48 次层访问，每次从 128 个 expert 里选 8 个。Strata 的思路是把最常用的 expert
放在显存里，其余的在 CPU 上算。一张 12 GiB 的卡要装下五样东西，而它们装不全：

| 内容 | 大小 | 不在显卡上的后果 |
| --- | ---: | --- |
| 稠密主干（trunk） | 1.7 GiB | （必须在显卡上） |
| 全部 3,072 个 expert | 8.0 GiB | 冷门的在 CPU 上算：损失很小 |
| Drafter（DFlash 2）及其需要的查找表 | 0.85 GiB | 没有 drafter：速度减半 |
| 对话记忆（K/V），32K token | FP8 下 0.5 GiB | 每个 token 都要经 PCIe 读取：长 prompt 很慢 |
| 工作缓冲区 | 约 1 GiB | （必须在显卡上） |

Strata 0.2.23 的处理偏保守，而在这张卡上，它的每个选择都选到了不利的一边：

1. **它的规划器把 374 个 expert 放进内存，却让 1 GiB 显存闲着。** 按我们对其算法的理解，“所有 expert 都放进显存”
   这个方案只差它自己估算值的 0.01 GB 没通过，于是退回到一个带大量固定预留的方案。
2. **引擎随后拒绝加载 drafter**，因为加载它会把 expert 挤出显卡
   （`DFlash 2 not loaded: it would move part of the model off the card`）。启动器的自检探测测出 1.00x，
   于是把 drafter 关掉。结果：40 tok/s。
3. **强制打开 drafter 后短 prompt 有 82 tok/s，但是**引擎为它预留了过多显存，对话记忆一点都留不在显卡上。
   这台机器的显卡接在 PCIe 4.0 **x4** 链路上，读完 4.6K token 的 prompt 之后解码速度掉到 25 tok/s。

修正办法就是每次都选另一边：加载 drafter，把最热的 88% 的 expert 留在显卡上，再把被多预留的显存
让给一个 16K token 的对话记忆窗口。

## 各项设置的作用

`docker-compose.yml` 把下列设置传给 Strata，都可以在 `.env` 里覆盖。

| 设置 | 作用 | 没有它时 |
| --- | --- | --- |
| `MODEL=SQ-10` | Strata 为 12 GiB 显卡制作的 10.47 GB 模型包 | - |
| `KV=fp8` | 对话记忆用 8 位浮点保存：每个 token 16 KiB 而不是 32 | 显卡上只放得下一半的窗口 |
| `DRAFTING=dflash2` | 告诉启动器需要 drafter，于是它跳过启动探测 | 探测的结论是“关闭” |
| `draft=on` | 即使部分 expert 因此落到内存，引擎也加载 DFlash 2，并在长 prompt 上继续使用它 | 40 tok/s |
| `vram-experts-gb=7.22` | 7.22 GiB 的 expert（3,072 个里的 2,701 个）放在显卡上：这是引擎在这张卡上与 drafter 共存时能放的上限 | 启动器自己那个更小的方案 |
| `ram-experts-gb=off` | 去掉启动器设的内存上限（0.81 GiB，是按它自己的方案算的），所有不在显卡上的 expert 都放在锁页内存里 | 超出上限的 expert 要从文件读；完全没有内存层（`=0`）时短 prompt 实测 74 而不是 82 tok/s |
| `STRATA_INK_VERIFY_SHARED_KV=1` | 原版引擎自带的可选项：校验步骤对内存中那部分对话记忆只读一次，而不是每行读一次；引擎启动时会自检结果逐位一致 | 超出窗口后 31 而不是 54 tok/s |
| `STRATA_INK_KV_WS_RESERVE_MIB=1245` | **补丁 1。** 引擎为“对话记忆之后才分配的东西”预留多少显存。出厂值：带 drafter 时 1,728 MiB，显卡上因此剩 0 个 token 的对话记忆。改成 1,245 后显卡上有 16,128 个 token，并剩 260 MiB 空闲 | 4.6K prompt 之后 25 到 34 tok/s |
| `STRATA_INK_DFLASH2_CTX_COST_START=window` | **补丁 2。** drafter 会随上下文变长而收窄窗口，到约 24.8K token 时完全停用，前提是假设对话记忆在内存里。设为 `window` 后，这个代价从显卡上的窗口结束处才开始计 | 27K prompt 之后 19 而不是 41 tok/s |

`docker-compose.stock.yml` 没有补丁，降不了那 1,728 MiB，只能用另一种办法腾地方：少放一些 expert
（`vram-experts-gb=6.75`）。

### 变体

在 `.env` 里设置 `STRATA_SET`（对应的行在 `.env.example` 里）：

- **均衡（默认）。** 显卡上放 2,701 个 expert 和 16K token 的窗口。
- **短 prompt 优先。** 2,741 个 expert 和 9K token 的窗口：短 prompt 快约 2%，对话一旦超过窗口则慢 17% 到 20%。

多放 expert 能让所有场景都快一点；窗口更大则能让长对话保持速度。12 GiB 只能二选一。
[docs/tuning-log.md](docs/tuning-log.md) 里有全部测量数据和重新调优的步骤。

## 引擎补丁

`engine/patches/` 里是针对 Strata v0.2.23（commit `4560d037`）的两个补丁。它们都只是增加设置项：新变量一个都不设时，
补丁版引擎的放置结果与原版完全一样（已验证：expert 数量、显存账本、速度都相同）。

| 补丁 | 新增 | 改动行数 |
| --- | --- | ---: |
| `0001-inkling-cuda-opt-in-vram-reserve-overrides` | `STRATA_INK_KV_WS_RESERVE_MIB`、`STRATA_INK_HYBRID_RESERVE_MIB`、`STRATA_INK_DFLASH2_RESERVE_MIB`、`STRATA_INK_SAFETY_FLOOR_MIB`、`STRATA_INK_SCREEN_MIN_FREE_MIB`：每个变量用一个 MiB 数替换一处写死的显存预留 | +43 -4 |
| `0002-inkling-cuda-dflash2-context-cost-follows-kv-window` | `STRATA_INK_DFLASH2_CTX_COST_START`（`window` 或 token 数）和 `STRATA_INK_DFLASH2_CTX_COST_COEF` | +25 -1 |

`engine/Dockerfile` 按该 tag 克隆 Strata、校验 commit、打补丁、只为 RTX 30 架构编译 `strata-inkling`，然后用 Strata
自己的 `package_engine.py` 把它打成一个本地的、未签名的引擎包，替换官方镜像副本里那个带签名的包。
官方镜像本身不会被改动，仍可通过 `docker-compose.stock.yml` 使用。其他显卡：在 `.env` 里设 `CUDA_ARCHS="86;89"`。

Strata 发新版本时，调好的数值乃至补丁都需要重新检查：改 tag、commit 和镜像名，重新构建，再跑一遍
`./scripts/bench-all.sh`。

## 测试机

| | |
| --- | --- |
| 显卡 | NVIDIA GeForce RTX 3060 12 GB（sm_86），驱动 595.91，接在 **PCIe 4.0 x4** 链路上 |
| 处理器、内存 | AMD Ryzen 7 8845HS（8 核，AVX-512），78 GiB 内存 |
| 系统 | Ubuntu 24.04，内核 7.0，Docker 29.3，NVIDIA Container Toolkit 1.20 |
| 软件 | Strata 0.2.23，Inkling 引擎 0.1.70，模型包 `Inkling-2-Mini-SQ-10.strata`，drafter `dflash2.safetensors`（0.55 GB） |

x4 链路很关键：正是它让“放在内存里的数据”在这台机器上代价很高。显卡插在 x16 插槽上时，出厂配置在长 prompt 上
损失较小，本仓库带来的提升也会相应变小。

生成时引擎会占用 6 到 8 个 CPU 核心；无论是否空闲，容器都占用约 11 GiB 内存。

## 与其他运行方式的比较

调优之前，我们调研了别人公开的这个模型在 12 GB 显卡上的成绩（[docs/prior-art.md](docs/prior-art.md)）：
真实 RTX 3060 上最好的是 45 到 67 tok/s，都没有用上真正起作用的 drafter，也没有人在这张卡上跑过
Strata 0.2.23 + DFlash 2。

那些数字是别人在各自的 prompt 上测的，这里没有复测。之后我们在这张卡上用本仓库的基准测试实测了两条路线
（相同的 prompt，temperature 0，一次一个请求）：

| 在这张 RTX 3060 12 GB 上 | code | chat | count | json | **平均** | 4.6K 之后 | 13.5K 之后 | 27K 之后 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 本仓库（Strata，SQ-10，DFlash 2） | 71.4 | 63.6 | 134.9 | 78.8 | **87.1** | 73.6 | 69.1 | 41.3 |
| `csaben/llama.cpp` 的 `inkling-3090` 分支，2-bit GGUF，不带 drafter | 115.5 | 117.9 | 116.4 | 115.5 | **116.3** | 101.0 | 96.4 | 89.3 |
| 同一分支加上它的 DSpark drafter（自适应） | 112.3 | 115.4 | 113.1 | 112.7 | **113.4** | 99.5 | 94.1 | - |
| 主线 llama.cpp b12826，UD-Q2_K_XL，DFlash 2 | 81.0 | 56.8 | 78.1 | 77.5 | **73.4** | 66.6 | 65.8 | - |

**在这张卡上，这个分支比本仓库快**：短 prompt 快三分之一（116 对 87 tok/s），读完 4.6K 或 13.5K token 的文档之后
快 37% 到 40%，27K 之后是两倍以上。它读取 prompt 的速度也是 1.55 倍。分支的数据是在 16K token 上下文下测的，
27K 那一项来自 32K 上下文的一次运行；显卡上最多能放下 48K（64K 加载失败）。它的 drafter 在这里没有帮助：它会自己关掉。主线 llama.cpp 无论带不带 drafter 都比本仓库慢。

本仓库在三种情况下领先：

- **高度可预测的文本。** 在 “count” 上，Strata 的 drafter 达到 135 tok/s，分支是 116。
- **不思考直接回答。** 要求不思考时，Strata 会直接作答。llama.cpp（分支和主线都一样）仍然让模型先思考，
  六道一句话的校验题上思考了 45 到 205 个 token。上表中分支那一行是通过禁用思考 token 强制关闭思考测得的，
  这样生成的文本类型与 Strata 一致，但这是一种取巧的办法：六道校验题它答对 4 道，Strata 是 6 道全对
  （让分支正常思考时也是 6 道全对）。
- **图像。** 该分支不支持视觉输入。

没有比较的是回答质量。分支用的是 2-bit 量化，Strata 用的是另一种量化（SQ-10）；两者都只检查了校验题和藏在
文档里的代码。完整的表格、命令、版本以及没能跑的项目见
[docs/prior-art.md](docs/prior-art.md#measured-here-2026-11-28)。

## 质量

SQ-10 是量化版本。Strata 的 model card 测得：在它的测试 prompt 上，SQ-10 选出的下一个词与原始模型相同的比例是
92.35%（WikiText-2 上是 89.79%）；14 GB 的 SQ-15 是 96.68%，19 GB 的 SQ-20 是 100%，但后两者在 12 GB 显卡上
无法与 drafter 共存。

这里的设置会带来细小的算术差异（8 位对话记忆、冷门 expert 在 CPU 上算、drafter 的校验过程），所以贪心解码的回答
可能在几十个 token 之后与出厂配置出现分歧，Strata 自己的不同配置之间也是如此。每种配置都检查过的内容：
6 道固定题（全部 6/6 答对），以及藏在 4.6K、13.5K、27K token 文档中间的一个口令（全部找到）。
除此之外没有做更大规模的质量评测。

## 常见问题

- **`API_KEY is not set`**：先运行 `./scripts/init-env.sh`。
- **8090 端口被占用**：在 `.env` 里改 `HOST_PORT`。
- **第一次 `up` 好像卡住了**：它在编译（`docker compose build` 可以看到过程）或在下载模型
  （`docker compose logs -f` 会打印进度，下载中断后可续传）。
- **能启动但很慢**：运行 `./scripts/status.sh`。正常应看到显卡上约 2,700 个 expert、约 16,000 个 token 的对话记忆，
  以及一行 `DFlash 2 drafter on`。如果有别的程序占用显存，引擎会先缩小窗口，再减少 expert。
- **启动时显存不足，或长请求时引擎崩溃**：有别的程序在用显卡，或者设置留的余量太少。
  把 `STRATA_INK_KV_WS_RESERVE_MIB` 调大 100 或 200，或者改用 stock 的 compose 文件。
- **旧设置好像还在生效**：设置以预设（preset）的形式保存在 `./data` 里。
  `docker compose run --rm inkling strata launch --delete-preset docker` 可以清掉它，模型文件不受影响。
- **日志在哪里？** 启动器的日志用 `docker compose logs` 查看，引擎日志在
  `data/state/strata/launch/docker.engine.log`。

## 目录结构

```
docker-compose.yml         补丁版引擎（默认）
docker-compose.stock.yml   官方镜像，无需编译
.env.example               所有设置及注释
engine/                    构建引擎用的 Dockerfile 和补丁
scripts/                   初始化、状态、冒烟测试、基准测试
bench/results/             上表背后的测量数据
bench/llamacpp/            与 llama.cpp 对比测试用的脚本
docs/prior-art.md          前人方案调研
docs/tuning-log.md         每一次实验，以及如何重新调优
data/                      模型文件、预设、日志（不进 git）
```

## 致谢与许可

- [Inkling 2 Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini)：Thinking Machines Lab，Apache 2.0，
  另有[模型可接受使用政策](https://thinkingmachines.ai/model-acceptable-use-policy/)。
- [Strata](https://github.com/Niko1221/Strata)：Niko1221 及贡献者，MIT。`.strata` 模型包来自
  [strata-engine/Inkling-2-Mini-Strata](https://huggingface.co/strata-engine/Inkling-2-Mini-Strata)。
- DFlash 2 drafter 权重来自 [incoai](https://huggingface.co/incoai/Inkling-2-Mini-DFlash2)，Apache 2.0；
  Strata 中的移植由 tjm8874 完成。
- `engine/patches` 里的补丁修改的是 Strata 的源码，沿用其 MIT 许可。
