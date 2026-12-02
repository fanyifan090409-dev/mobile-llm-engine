import CLLaMA

// llama_context 所有权封装：KV 上限、batch 大小、线程数在此层定
internal final class ContextHandle {
    let ctx: OpaquePointer      // llama_context *
    let memory: OpaquePointer   // llama_memory_t（KV 管理入口）
    private let modelHandle: ModelHandle   // 保证释放顺序：ctx 先于 model（Swift deinit 顺序与成员声明顺序相反）

    init(modelHandle: ModelHandle, context: Int32, batch: Int32, threads: Int32, threadsBatch: Int32) throws {
        var params = llama_context_default_params()
        params.n_ctx = UInt32(context)
        params.n_batch = UInt32(batch)
        params.n_ubatch = UInt32(batch)   // 物理 batch 上限，与逻辑 batch 一致即可
        params.n_threads = threads
        params.n_threads_batch = threadsBatch
        guard let c = llama_init_from_model(modelHandle.model, params) else {
            throw CLLaMAError.contextInitFailed
        }
        self.ctx = c
        self.memory = llama_get_memory(c)
        self.modelHandle = modelHandle
    }

    var nVocab: Int32 { llama_vocab_n_tokens(modelHandle.vocab) }

    // grammar sampler 需要词表指针；生命周期由 model 持有，ContextHandle 只借用
    var vocab: OpaquePointer { modelHandle.vocab }

    // 实际 KV 上限（可能被 llama.cpp 对齐调整，取实际值而非请求值）
    var nCtx: UInt32 { llama_n_ctx(ctx) }

    // 解码一批 token；batch_get_one 的 logits 为 NULL → 只输出最后一个 token 的 logits
    func decode(tokens: [llama_token]) throws {
        var toks = tokens
        let batch = llama_batch_get_one(&toks, Int32(toks.count))
        let rc = llama_decode(ctx, batch)
        guard rc == 0 else { throw CLLaMAError.decodeFailed(rc) }
    }

    // 最后一个 token 的 logits（-1 = 倒序第一个）；无输出时为 nil
    func lastLogits() -> UnsafeMutablePointer<Float>? {
        llama_get_logits_ith(ctx, -1)
    }

    // 下一个可写的 KV 位置（序列 0）
    var nextPosition: Int32 {
        llama_memory_seq_pos_max(memory, 0) + 1
    }

    // 006：一次 decode 多个 draft，并为每个位置保留 logits；用于投机验证。
    func decodeBatch(tokens: [llama_token], startPosition: Int32) throws {
        guard !tokens.isEmpty else { return }
        var batch = llama_batch_init(Int32(tokens.count), 0, 1)
        defer { llama_batch_free(batch) }
        batch.n_tokens = Int32(tokens.count)
        for (i, token) in tokens.enumerated() {
            batch.token[i] = token
            batch.pos[i] = startPosition + Int32(i)
            batch.n_seq_id[i] = 1
            batch.seq_id[i]![0] = 0
            batch.logits[i] = 1
        }
        let rc = llama_decode(ctx, batch)
        guard rc == 0 else { throw CLLaMAError.decodeFailed(rc) }
    }

    // 006：第 i 个 batch 位置的 logits
    func logits(at index: Int32) -> UnsafeMutablePointer<Float>? {
        llama_get_logits_ith(ctx, index)
    }

    // 清空 KV：新一轮对话/卸载前释放上下文内存
    func clearMemory() {
        llama_memory_clear(memory, true)
    }

    // 只保留 [0, position) 的 KV；用于前缀命中时丢掉上一轮 user/生成后缀。
    // 返回 false 表示 KV 不是可裁剪的连续序列，调用方应退回全量 prefill。
    @discardableResult
    func dropSuffix(from position: Int32) -> Bool {
        guard position > 0 else { return false }
        return llama_memory_seq_rm(memory, 0, position, -1)
    }

    deinit {
        llama_free(ctx)
    }
}
