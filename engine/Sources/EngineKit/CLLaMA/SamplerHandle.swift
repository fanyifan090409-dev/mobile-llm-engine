import CLLaMA

// llama_sampler 链所有权封装：penalties → [grammar] →（temp → top_p → dist | greedy）（chain 接管子采样器，只 free chain 本体）
internal final class SamplerHandle {
    // llama_sampler 在头文件里有完整定义（非不透明类型），导入为 UnsafeMutablePointer
    let sampler: UnsafeMutablePointer<llama_sampler>

    private init(sampler: UnsafeMutablePointer<llama_sampler>) {
        self.sampler = sampler
    }

    static func chain(vocab: OpaquePointer, temperature: Float, topP: Float = 0.9,
                      seed: UInt32 = 42, grammar: String? = nil) throws -> SamplerHandle {
        let sparams = llama_sampler_chain_default_params()
        guard let chain = llama_sampler_chain_init(sparams) else {
            throw CLLaMAError.samplerInitFailed
        }
        // 重复惩罚必须排在温度/核采样/贪心之前（先压 logits 再约束），否则退化成复读机时采样不出 EOS
        llama_sampler_chain_add(chain, llama_sampler_init_penalties(llama_vocab_n_tokens(vocab), 64, 1.1, 0, 0))
        // grammar 必须排在链尾选择器之前；先裁掉非法 token 再归一化分布/取最大值
        if let grammar {
            let g = grammar.withCString { g in
                "root".withCString { root in
                    llama_sampler_init_grammar(vocab, g, root)
                }
            }
            guard let g else {
                llama_sampler_free(chain)
                throw CLLaMAError.grammarInitFailed
            }
            llama_sampler_chain_add(chain, g)
        }
        // temp<=0 走真贪心：旧链 temp(0)+top_p(0.9)+dist 的输出等于「penalties/grammar 之后的 argmax」，
        // 但每 token 要付全词表 expf + 分桶排序 + 再一遍 softmax。greedy 单趟取最大值，无 RNG、不写 p。
        // grammar 掩码在链内先于 greedy 生效，等价于「约束后贪心」；penalties 也必须保持在最前
        if temperature <= 0 {
            llama_sampler_chain_add(chain, llama_sampler_init_greedy())
        } else {
            llama_sampler_chain_add(chain, llama_sampler_init_temp(temperature))
            llama_sampler_chain_add(chain, llama_sampler_init_top_p(topP, 1))
            llama_sampler_chain_add(chain, llama_sampler_init_dist(seed))
        }
        return SamplerHandle(sampler: chain)
    }

    // idx=-1：对最后一个输出的 logits 采样
    func sample(_ ctx: ContextHandle) -> llama_token {
        llama_sampler_sample(sampler, ctx.ctx, -1)
    }

    // 006：对 batch 的第 idx 个 logits 采样
    func sample(_ ctx: ContextHandle, at index: Int32) -> llama_token {
        llama_sampler_sample(sampler, ctx.ctx, index)
    }

    // 006：把已接受的历史 token 喂给 penalties 链，重建一轮 sampler 状态
    func accept(_ token: llama_token) {
        llama_sampler_accept(sampler, token)
    }

    deinit {
        llama_sampler_free(sampler)
    }
}
