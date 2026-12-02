import Foundation
import CLLaMA

/// 006：无第二个模型的 prompt-lookup 草稿。算法与 llama.cpp common_ngram_simple_draft 同源。
public enum NgramDrafter {
    public static let ngramSize = 3
    public static let maxDraft = 8

    /// history 不含 sampled；返回 history 中已出现过、紧跟在匹配 pattern 后的 draft token。
    public static func draft(history: [llama_token], sampled: llama_token,
                             ngramSize: Int = ngramSize, maxDraft: Int = maxDraft) -> [llama_token] {
        let n = ngramSize
        let curLen = history.count
        guard n > 1, maxDraft >= n, curLen > n + maxDraft + 1 else { return [] }

        var pattern = Array(history[(curLen - n + 1)..<curLen])
        pattern.append(sampled)

        var matchPos = -1
        for j in stride(from: curLen - n - 1, through: 1, by: -1) {
            guard j + pattern.count <= curLen else { continue }
            if Array(history[j..<(j + pattern.count)]) == pattern {
                matchPos = j
                break
            }
        }
        guard matchPos > 0 else { return [] }

        let copyMax = min(maxDraft, curLen - (matchPos + n))
        guard copyMax >= n else { return [] }
        return Array(history[(matchPos + n)..<(matchPos + n + copyMax)])
    }
}
