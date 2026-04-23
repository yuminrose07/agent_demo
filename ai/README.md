# AI 情感陪伴秘书 v0.1

本地 CLI：选择人格 → 多轮对话 → SQLite 持久化；长期记忆片段通过关键词 / FTS5（及 LIKE 回退）检索注入上下文。

可执行需求见仓库内 [REQUIREMENTS_v0.1.md](REQUIREMENTS_v0.1.md)（**实现与验收以该文档为准**）。

## 环境

- Python 3.10+
- 项目根目录下建议使用虚拟环境：`python3 -m venv .venv && source .venv/bin/activate`

```bash
pip install -r requirements.txt
cp .env.example .env
# 编辑 .env：OpenAI 填 OPENAI_API_KEY；Kimi/Moonshot 等兼容接口同样用该 key 名或按厂商说明命名后改代码/环境
```

**多模型（v0.1）**：通过 OpenAI 兼容 HTTP 接口统一接入。在 `config/app.yaml` 设置 `llm_provider: openai_compat`、`openai_base_url`（如 Moonshot `https://api.moonshot.cn/v1`）与 `model`。其它厂商后续可在 `src/providers/` 增加实现并在 `SUPPORTED_LLM_PROVIDERS` 注册。

## 运行

在项目根目录（`ai-secretary/`）：

```bash
python -m src.main
```

- 人格配置：`config/personas/*.yaml`（**不落库**）。
- 数据库路径：默认 `data/memory.db`（见 `config/app.yaml` 的 `db_path`，相对路径相对于**当前工作目录**）。
- **记忆**：同一人格下，**多次启动 / 新 `session` 仍会带上该人格近期的对话历史**（`messages` 跨会话汇总），并有 `memory_fragments` 长期检索；不同人格之间仍隔离。
- **流式输出**：`config/app.yaml` 中 `stream: true` 时逐字打印；若某网关不支持流式，可改为 `stream: false` 整段输出。

## 命令（§7）

| 输入 | 行为 |
|------|------|
| 普通文本 | 先写入本轮 user 到 `messages`，再检索、组装 prompt、调用 LLM，再写入 assistant；成功后按 §8 将本轮 user 原文写入 `memory_fragments`。 |
| `/exit` | 结束会话并**退出进程**；数据保留。下次启动会新建 `session`。 |
| `/switch` | 结束当前会话，回到人格选择；新人格对应**新** `session_id`。 |
| `/memories` | 打印当前人格下近期 `memory_fragments`（调试）；不调用 LLM。 |

## 测试

```bash
python -m pytest tests/ -v
```

集成测试使用 mock LLM，**不需要**真实 OpenAI 密钥（§10.2）。

## ASSUMPTION 与边界

与 REQUIREMENTS **§1 非目标**、**§12 ASSUMPTION** 一致；摘要：

- v0.1 不做情绪分析、事实结构化提取、向量记忆、`memory_traces` 必选、低置信话术必选等。
- 单用户本地；开场白**不写入** `messages`；首次见面与「再次选同一人格」文案不同，见 `main._opening_greeting`。
- API 失败时：打印错误，**不**写入本轮 assistant，**不**写入 `memory_fragments`。

完整列表以 [REQUIREMENTS_v0.1.md](REQUIREMENTS_v0.1.md) §12 为准。
