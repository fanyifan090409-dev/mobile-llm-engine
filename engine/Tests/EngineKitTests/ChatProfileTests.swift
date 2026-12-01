import Testing
@testable import EngineKit

@Suite("ChatProfile system 选择矩阵")
struct ChatProfileTests {

    @Test("固定 chat system 与训练逐字一致")
    func chatSystemText() {
        let expected = "你是一个离线中文助手。回答日常问题时先直接回答，再用自然、具体的中文补充原因、例子或建议。默认说 2 到 5 句话，不要只写一句；不确定时直接说明不确定。"
        #expect(ChatProfile.chatSystemPrompt == expected)
        #expect(ChatProfile.systemPrompt(for: .chat) == expected)
    }

    @Test("工具/翻译/摘要请求不注入 chat system")
    func toolAndTranslateSkipSystem() {
        #expect(ChatProfile.systemPrompt(for: .tool) == nil)
        #expect(ChatProfile.systemPrompt(for: .translate) == nil)
    }

    @Test("多模型请求沿用领队 system")
    func multiUsesLeaderSystem() {
        #expect(ChatProfile.systemPrompt(for: .multi) == WorkerProfiles.leaderSystemPrompt)
        #expect(ChatProfile.systemPrompt(for: .multi) != ChatProfile.chatSystemPrompt)
    }

    @Test("请求类型判定：工具优先，翻译/摘要次之，其余闲聊")
    func requestKindMatrix() {
        #expect(ChatProfile.requestKind(text: "请介绍一下杭州", usesTools: false) == .chat)
        #expect(ChatProfile.requestKind(text: "加日历：明天下午三点开家长会", usesTools: true) == .tool)
        #expect(ChatProfile.requestKind(text: "翻译成英文：快递到哪了", usesTools: false) == .translate)
        #expect(ChatProfile.requestKind(text: "用三句话总结下面这段话：……", usesTools: false) == .translate)
        // 工具优先于文本线索：工具请求永远走工具 system
        #expect(ChatProfile.requestKind(text: "翻译成英文：快递到哪了", usesTools: true) == .tool)
    }

    @Test("只有 v2 聊天模型启用 chat system")
    func chatModelGate() {
        #expect(ChatProfile.isChatModel(fileName: "qwen3-1.7b-sft34-chat-v2-Q5_K_M.gguf"))
        #expect(ChatProfile.isChatModel(fileName: "qwen3-0.6b-sft34-chat-v2-Q5_K_M.gguf"))
        #expect(!ChatProfile.isChatModel(fileName: "qwen3-1.7b-sft17-Q5_K_M.gguf"))
        #expect(!ChatProfile.isChatModel(fileName: "qwen3-0.6b-sft3b-Q5_K_M.gguf"))
        #expect(!ChatProfile.isChatModel(fileName: "qwen3-1.7b-sft27-Q5_K_M.gguf"))
    }
}
