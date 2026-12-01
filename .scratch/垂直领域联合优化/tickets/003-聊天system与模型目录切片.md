# 003 聊天 system 与模型目录切片

**Blocked by**: 001

## 目标

让聊天模型在 App 里真正使用训练时的固定 system；工具/翻译仍走各自 system，互不污染。

## 涉及层

- [ ] 数据层：模型目录增加 v2 chat 文件名/量化/能力标签
- [ ] 逻辑层：`ChatProfile` 固定 system；`requestMessages` 按模型名 + 任务类型注入
- [ ] UI层：模型选择项显示“聊天版/工具版”；日志显示当前 system 类型
- [ ] 测试：单测覆盖 chat/tool/translate 三种请求的 system 选择

## 验收标准

- 选择 `sft34-chat-v2` 时，普通聊天请求带固定 chat system；工具请求带工具 system；翻译/摘要不带 chat system。
- `enable_thinking=false` 与训练一致；不出现“system 被当正文续写”。
- 同一句“请介绍一下杭州”在 App 内至少 3 句；同一句“加日历”仍能发 tool_call。
- 关闭 chat 模型或回退旧模型时行为不变（回滚开关）。
- Swift 单测覆盖 system 选择矩阵。

## 验证/回滚

- 验证：单测 + 真机/模拟器 3 条聊天 + 2 条工具 + 2 条翻译。
- 回滚：模型目录回退到 SFT17/SFT3B；system 注入按模型名关闭。
