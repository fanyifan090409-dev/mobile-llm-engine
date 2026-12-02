# 010：Qwen3.5-2B MTP 基座 A/B

- 日期：2026-12-02 11:39
- 状态：**blocked / kill**（不替换 1.7B v2，不进入分发）
- 上游：`.scratch/垂直领域联合优化/tickets/010-MTP基座AB切片.md`

## 1. 权重核验

- 来源：`https://www.modelscope.cn/models/unsloth/Qwen3.5-2B-MTP-GGUF`
- 上游：`Qwen/Qwen3.5-2B`；许可 **Apache-2.0**
- 文件：`Qwen3.5-2B-Q4_K_M.gguf`，1,329,851,808 bytes
- SHA256：`18c92228fc1498a02506f64593f7cc8cc02f406f732a217c6ba99ad1254d4f0b`（与 ModelScope 文件元数据一致）
- NextN 张量已核对：`blk.24.nextn.eh_proj.weight`、`blk.24.nextn.enorm.weight`、`blk.24.nextn.hnorm.weight`、`blk.24.nextn.shared_head_norm.weight`

权重本身满足“可加载/有 MTP 头”的数据层条件。

## 2. 阻塞点

- 本机 llama.cpp 源码（0.7.0-dev）已包含 `draft-mtp`/`llama_set_embeddings_nextn`；现有 `build/bin` 产物不含 MTP。
- 尝试新编 MTP 运行时：CMake configure 在 `vendor/CMakeLists.txt` 后阻塞在内部 pipe（Metal/CPU 两种配置都复现；本机无 Ninja）。没有可执行的 `build-mtp/bin/llama-cli`。
- EngineKit 静态库/iOS 产物没有 NextN 接口，App 也不支持 MTP；真机 A/B 无法成立。
- 因此没有 P50/P90、内存、工具/FRQ/聊天回归数据，不能声称收益。

## 3. 决策

按 ticket 的 kill 规则：**没有稳定收益证据，不替换 1.7B v2，不把 Qwen3.5-2B 加入模型目录/分发**。  
已保留 `scripts/mtp_ab_probe.py`；等 MTP 运行时构建成功后可直接跑 off/on 对照，输出 JSON 并自动给出 `candidate`/`kill`。

## 4. 复现命令（运行时可用后）

```bash
python3 scripts/mtp_ab_probe.py \
  --model train/gguf/qwen3.5-2b-mtp/Qwen3.5-2B-Q4_K_M.gguf \
  --llama-cli /path/to/llama.cpp/build-mtp/bin/llama-cli
```

验收门槛：冷机长输出 P50 解码 +20% 或 P90 明显改善；峰值内存 +≤1.2GB；工具/FRQ/聊天不低于 1.7B v2。否则保持 kill。

## 5. 产物

- `scripts/mtp_ab_probe.py`
- `train/eval/private/mtp_ab_20261202.json`（blocked + 权重元数据）
- 权重目录 README（私有、不入 git）
