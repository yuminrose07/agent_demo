# AI 情感陪伴秘书 v0.1 需求文档

**文档用途**：交给写代码的大模型，明确需求、规范和质量标准（可执行规格）。

**读者**：实现 v0.1 的编码 Agent / 维护者。

**与 [PLAN.md](PLAN.md) 的关系**：`PLAN.md` 描述产品愿景与多版本路线图（含 **§2.2 记忆系统**：核心/琐碎分层、加权随机保留、`memory_traces` 影子痕迹、低置信「熟悉但记不清」话术等）；**本文件约束 v0.1 的最小实现、验收与预留**。产品记忆哲学以 PLAN 为准；**实现范围**以本文 §1、§8 为准——v0.1 跑通闭环优先，完整人类式记忆逻辑可在 v0.2+ 落地。

**版本**：v0.1（初遇版）  
**状态**：待开发

---

## v0.1 一句话目标与最小闭环

**目标**：用户在 CLI 中选择人格，与 Agent 多轮对话；对话与可检索的长期片段落在本地 SQLite；**重启进程后**仍能通过近期消息 + 检索到的历史片段延续上下文。

**最小闭环**：选人格 → 多轮对话 → 数据落库 → 关闭再启动 → 继续同一会话或新会话仍能「记得」此前说过的事（通过 `messages` 与 `memory_fragments` 检索，验收见 §11）。

---

## 实现顺序建议

按下列顺序实现，便于每一步可运行、可测：

1. 数据库初始化与表迁移（`sessions` / `messages` / `memory_fragments`，以及 v0.1 选定的检索辅助结构，见 §5）。
2. `PersonaSource`：从 `config/personas/*.yaml` 加载人格列表（含 stub 人格），不写回数据库。
3. `MemoryStore`：创建会话、写入/读取消息、写入/检索 `memory_fragments`。
4. CLI：人格选择、输入循环（可先不接 LLM，回显用户输入以打通 I/O）。
5. `LLMClient`：接入 OpenAI Chat Completions；拼 `PromptBuilder` 所需消息列表。
6. `PromptBuilder` + `MemoryRetriever`：短期窗口 + 长期片段注入；完整对话闭环（user 落库早于 LLM 调用，见 §2.4）。
7. 命令 `/exit`、`/switch`、`/memories` 与状态机（§7）。
8. 补齐 pytest（单元 + mock LLM 集成）。

---

## 1. 非目标与版本边界（扩展映射）

以下 **v0.1 不做**，并在后续版本中由对应扩展点承接（便于开 issue 时对号入座）：

| 非目标 | 预计版本 / 扩展点 |
|--------|-------------------|
| 情绪分析 | v0.2+；未来在 `session` 与 `prompt_builder` 之间增加 `EmotionAnalyzer`，不改变存储主路径 |
| 事实提取 / 结构化记忆 | v0.2+；`MemoryRetriever` 的输入可扩展为「片段 + 结构化事实表」 |
| 主动分享 / 线下模式 | v0.3+；独立调度模块，与 CLI 会话循环解耦 |
| 人格演化 | v0.4+；`PersonaSource` 扩展为「静态 YAML + 覆盖层」 |
| 语音 / 多模态 | v0.5+；新 `UI` 适配层，核心仍依赖 `Message` 列表 |
| 异步任务调度 | v0.3+；不进入 v0.1 进程模型 |
| LLM 生成「记忆摘要」再入库 | v0.1 不做；v0.1 仅按 §8 规则写入原文片段；v0.2 可作为可选写入器 |
| **完整的** core/ephemeral 分流、琐事 **加权随机** 入库、预算帽与多样性合并 | v0.2+；见 PLAN §2.2「琐碎随机保留」；v0.1 见 §8 最小行为与预留 |
| **`memory_traces` 影子痕迹**（未抽中琐事的压缩痕迹） | v0.1 **可选建表**（§5.5）；未实现时不影响 MVP 验收 |
| **低置信召回话术**（「我好像记得你提过…一时想不起来」） | v0.1 **可选**；若实现须遵守 §8.3，**禁止**无依据编造细节 |
| 多用户隔离 | v0.4+；在 `sessions` 等表增加 `user_id`；v0.1 **单用户本地**（见 §12 ASSUMPTION） |

---

## 2. 架构与扩展点

### 2.1 分层（v0.1）

- **CLI**：解析命令、展示列表、驱动读写循环。
- **Session / chat loop**：维护当前 `session_id`、`persona_id`、调用下游。
- **PersonaSource**：只读加载人格定义（v0.1 实现类：`YamlPersonaSource`）。
- **MemoryStore**：会话与消息的持久化；长期片段的增删查（与检索实现协作）。
- **MemoryRetriever**：根据当前用户输入检索相关片段字符串列表（v0.1：`KeywordMemoryRetriever` 或基于 **SQLite FTS5** 的实现；v0.2 可替换为 `EmbeddingMemoryRetriever`，**接口保持不变**）。
- **PromptBuilder**：组装发往 LLM 的 `List[Message]`（system、可选 memory 上下文、history、user）。
- **LLMClient**：`chat(messages) -> assistant_text`（v0.1 同步；v0.2 可增加 `chat_stream` **不改变**原方法签名语义）。

记忆两条线：**会话消息**（全量轮次）与 **长期片段**（用于跨会话、跨轮次的粗检索）分离，避免以后上向量时推翻会话模型。

**与 PLAN 记忆哲学对齐（实现约束摘要）**：

- **禁止**把「越久未访问」作为**全局**遗忘主规则；重要信息应长期可检索（v0.2+ 用 `tier=core` 等落实）。
- **琐事**将来采用 **加权随机 + 预算**，不是均匀 `random()`；写入与召回策略宜收敛到可单测的 **策略模块**（v0.1 可为空实现或单一默认策略）。
- **影子痕迹**与 **低置信话术** 见 §5.5、§8.3；首版可不实现，但 **PromptBuilder / 检索结果类型** 应能扩展「置信度 / 命中来源」而不推翻调用链。

### 2.2 稳定接口（文字契约）

v0.1 每个接口只需一个实现类，但 **方法名与职责** 固定，后续替换实现时保持调用方不变。

| 接口职责 | v0.1 实现 | 未来替换 |
|----------|-----------|----------|
| `PersonaSource.list_personas() -> list[Persona]` | 扫描 YAML | DB / 远程配置 |
| `PersonaSource.get(persona_id) -> Persona` | YAML | 同上 |
| `MemoryRetriever.search(persona_id, query, limit) -> list[str]` | FTS5 或 LIKE | 向量检索；返回类型可演进为「文本 + 置信度 + 来源（fragment/trace）」**dataclass**，v0.1 可用 `list[str]` |
| `MemoryWritePolicy`（可选抽象） | v0.1 可用「每轮 user 全文入库」的默认实现 | 接入分层、加权抽样、trace 写入（PLAN §2.2） |
| `LLMClient.chat(messages) -> str` | OpenAI | 流式另增方法或适配器 |

目录 **v0.1 保持扁平** `src/*.py` 即可；后续若拆分，建议迁移为 `src/memory/retrieval.py`、`src/personas/loader.py` 等，**不强制**首版分包。

### 2.3 模块依赖示意

```mermaid
flowchart LR
  subgraph v01 [v0.1 MVP]
    CLI[CLI]
    Session[SessionLoop]
    PersonaYAML[PersonaSource YAML]
    MsgStore[MemoryStore SQLite]
    Retriever[MemoryRetriever FTS_or_LIKE]
    Prompt[PromptBuilder]
    LLM[LLMClient]
  end
  CLI --> Session
  Session --> PersonaYAML
  Session --> MsgStore
  Session --> Retriever
  Session --> Prompt
  Prompt --> LLM
  LLM --> Session
```

### 2.4 通用 Agent 习惯（借鉴 nanobot，v0.1 轻量落地）

以下提炼自开源项目 **nanobot**（小核心 agent 循环、会话与上下文分工、模板化配置思路），**不是**引入 nanobot 依赖或照搬其通道/MCP/工具栈。v0.1 只采纳与「单会话 CLI + LLM」直接相关的几条，降低心智负担。

| nanobot 思路 | ai-secretary v0.1 落地方式 |
|--------------|---------------------------|
| **Agent 循环**：收消息 → 拼上下文 → 调 LLM → 落库回复 | 由 `Session` 驱动：`save_message(user)` → `PromptBuilder` → `LLMClient.chat` → `save_message(assistant)`；**无**工具子循环、无多通道 |
| **用户消息尽早持久化**（避免进程中断丢用户句） | 在调用 `LLMClient.chat` **之前**将本轮 **user** 写入 `messages`（并可在策略中先 `flush`/commit）；assistant 成功返回后再写入 assistant 行 |
| **持久会话 vs 模型上下文**（真源与喂给模型的列表可分离） | **`messages` 表为真源**；组装给模型的列表可截断（§8.2 最近 N 条）、可重排，但**不得**因截断而丢失已提交的 user/assistant 落库边界 |
| **配置/文档分层**（如 `SOUL` / `USER` / 工具说明分离） | v0.1：`config/personas/*.yaml` = 人格与语气；可选 `config/app.yaml` = 运行时参数；运维与 ASSUMPTION 放 **README**，不强制单独 `AGENTS.md` |
| **行为原则**（执行诚实、不装懂） | 与 §8.3、人格 `system_prompt` 一致：低置信记忆不编造；API/网络错误给用户可读说明（§9.2） |

**v0.1 明确不采纳**（避免 scope 膨胀）：nanobot 的 MessageBus、多通道、工具迭代上限、skills/cron、MCP、流式与 mid-turn 注入等——若需类似能力，在 v0.2+ 按扩展点引入。

---

## 3. 功能范围（MVP 摘要）

1. **人格系统**：从 YAML 加载；**至少** 1 个完整人格 + 1 个 **stub** 人格（用于会话隔离验收），见 §6。
2. **CLI 对话**：交互式聊天；支持选择人格、多轮对话、§7 命令。
3. **记忆存储**：`messages` 全量保存；`memory_fragments` 按 §8 写入。
4. **记忆召回**：**相关记忆检索** — v0.1 使用 **关键词 / SQLite FTS5（推荐）**；**非**向量语义检索（v0.2）。检索结果注入 prompt（§8）。

---

## 4. 目录结构

```
ai-secretary/
├── requirements.txt          # 依赖
├── config/
│   ├── app.yaml              # 可选：db_path、model、recent_limit 等（首版可为最小键集）
│   └── personas/
│       ├── xiaoyu.yaml       # 完整默认人格：林小雨
│       ├── stub.yaml         # 最小 stub 人格（验收「会话隔离」）
│       └── README.md         # 人格配置说明
├── data/                     # 数据目录（gitignore）
│   └── .gitkeep
├── src/
│   ├── __init__.py
│   ├── main.py               # CLI 入口
│   ├── config_loader.py      # 配置加载（含可选 app.yaml）
│   ├── persona.py            # Persona 数据类 + PersonaSource
│   ├── memory.py             # MemoryStore + MemoryRetriever
│   ├── prompt_builder.py     # 组装 LLM 消息（可与 memory 合并若保持单一文件职责清晰即可）
│   ├── llm.py                # LLM 封装
│   └── database.py           # 数据库与 schema
└── tests/
    ├── __init__.py
    ├── test_persona.py
    ├── test_memory.py
    └── test_integration.py   # 端到端（mock LLM）
```

说明：`prompt_builder.py` 可与 `memory.py` 合并，但 **PromptBuilder 的职责**（组装消息）须在代码中清晰，便于 v0.2 加情绪中间层。

---

## 5. 数据模型

### 5.1 v0.1 定稿：人格不落库（方案 A）

- v0.1 **仅**从 YAML 加载人格；`sessions.persona_id` / `memory_fragments.persona_id` 存 YAML 中的 `id` 字符串。
- **不**维护 `personas` 表、**不**使用指向 `personas` 的外键，避免「启动时必须同步 DB」与 MVP 耦合。
- v0.2 若需 DB 人格，可新增 `personas` 表与迁移脚本，并将 `PersonaSource` 换为 DB 实现。

### 5.2 数据库表（v0.1）

```sql
-- 对话会话表
sessions (
    id TEXT PRIMARY KEY,      -- uuid
    persona_id TEXT NOT NULL, -- 对应 YAML 的 id，无外键
    started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 消息表
messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('user', 'assistant', 'system')),
    content TEXT NOT NULL,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (session_id) REFERENCES sessions(id)
);

-- 记忆片段表（v0.1：关键词 / FTS 检索；embedding 与分层字段预留）
memory_fragments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    persona_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    content TEXT NOT NULL,
    embedding BLOB,            -- v0.1 恒为 NULL；v0.2+ 使用
    tier TEXT,                 -- v0.1 可全 NULL；将来 'core' | 'ephemeral' | 'trace'（与 PLAN 一致；亦可用单独 trace 表）
    salience REAL,             -- v0.1 可 NULL；琐事加权抽样用，见 PLAN §2.2
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (session_id) REFERENCES sessions(id)
);
```

### 5.3 检索与 FTS（v0.1）

- **推荐**：为 `memory_fragments.content` 建立 **FTS5** 虚拟表（或与 `content` 同步的 fts 表），`MemoryRetriever` 对用户当前输入 **分词**（v0.1 可简化为：按非字母数字中文边界切分 + 去停用词可选）后做 FTS 查询，`LIMIT` 取 top-k。
- **可接受简化**：若首版赶工，可用 `LIKE '%子串%'`；须保证验收 §11 中「咖啡」类用例在实现上 **可稳定命中**（即用户原句写入 `memory_fragments` 后，查询「喝什么」能通过分词命中「咖啡」相关片段，或文档明确 **验收查询句须含可命中关键词** —— v0.1 采用：**用户说「我喜欢咖啡」入库后，问句「我平时喝什么」须通过 FTS/分词命中「咖啡」**，若中文分词过简，允许实现用 **二元语法或整句 LIKE 作为 fallback**，并在 §12 ASSUMPTION 写明）。

### 5.4 Python 类（最小 sketch）

```python
@dataclass
class Persona:
    id: str
    name: str
    system_prompt: str
    traits: List[str]

@dataclass
class Message:
    role: str  # 'user' | 'assistant' | 'system'
    content: str
    timestamp: Optional[datetime] = None

class MemoryStore:
    def __init__(self, db_path: str): ...
    def create_session(self, persona_id: str) -> str: ...
    def save_message(self, session_id: str, role: str, content: str) -> None: ...
    def get_recent_messages(self, session_id: str, limit: int = 10) -> List[Message]: ...
    def add_memory_fragment(
        self,
        persona_id: str,
        session_id: str,
        content: str,
        tier: Optional[str] = None,
        salience: Optional[float] = None,
    ) -> None: ...
    def add_memory_trace(self, persona_id: str, session_id: str, content: str) -> None: ...  # v0.1 可选；无表则 no-op 或 NotImplemented
    def close(self) -> None: ...

class MemoryRetriever:
    def search(self, persona_id: str, query: str, limit: int = 5) -> List[str]: ...

class LLMClient:
    def __init__(self, api_key: str, model: str = "gpt-4o-mini"): ...
    def chat(self, messages: List[Message]) -> str: ...
```

`search_memories` 若挂在 `MemoryStore` 上，须委托给 `MemoryRetriever`，避免 v0.2 替换检索时改动会话逻辑。

### 5.5 `memory_traces`（可选，与 PLAN「影子痕迹」对齐）

v0.1 **不要求**实现琐事抽样与 trace 写入；若已实现 PLAN 中的「未抽中琐事 → 高压缩低置信痕迹」，可使用下表。**未建此表** 不影响 §11 MVP 验收。

```sql
memory_traces (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    persona_id TEXT NOT NULL,
    session_id TEXT NOT NULL,
    content TEXT NOT NULL,     -- 极短：标签/实体/十几字摘要等，非对话全文
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (session_id) REFERENCES sessions(id)
);
```

- **检索**：`MemoryRetriever` 扩展为同时检索 `memory_fragments` 与 `memory_traces`（或 v0.1 仅检索 fragments，trace 留 TODO）。
- **语义**：命中 trace 表示 **「熟悉但无全文」**，供 §8.3 低置信话术使用，**不得**把 trace 当作可引用的确切原话。

---

## 6. 人格配置格式

### 6.1 完整人格：`config/personas/xiaoyu.yaml`

```yaml
id: xiaoyu
name: 林小雨
system_prompt: |
  你是林小雨，一个刚工作两年的插画师，性格温柔细腻，有点社恐但内心丰富。

  你的说话特点：
  - 喜欢用"..."表达停顿和思考
  - 会记住对方提过的小细节，偶尔自然提起
  - 不主动追问隐私，对方愿意说你才听
  - 安慰人的时候不居高临下，而是"我懂这种感觉"

  你现在正在和一个刚认识的朋友聊天，保持友好但不过分热情。
traits:
  - 感性
  - 细腻
  - 社恐
  - 观察力强
```

### 6.2 Stub 人格：`config/personas/stub.yaml`

用于 **会话隔离** 测试；仅需最短字段、可辨识的 `id`：

```yaml
id: stub
name: Stub
system_prompt: "你是用于测试的极简人格，回答尽量简短。"
traits: []
```

### 6.3 要求

- 程序启动时从 `config/personas/` 加载 **全部** YAML；列表展示 `name` 与一行简介（可由 `traits` 或 `system_prompt` 首行衍生，实现自定，需在 README 说明）。
- **不**将人格写入 SQLite。
- 若启用 §8.3 低置信话术：可在 `system_prompt` 中鼓励 **真诚的不确定**（熟悉感 + 不编造细节），具体禁令仍以 §8.3 策略提示为准。

---

## 7. CLI 交互与状态机

### 7.1 示例交互

```
$ python -m src.main

AI 情感陪伴秘书 v0.1
====================

请选择人格：
1. 林小雨 - 刚工作两年的插画师，温柔细腻
2. Stub - 测试用人格
> 1

[正在加载林小雨的记忆...]

你好呀，我是小雨... 很高兴认识你。
今天想聊点什么？

小雨> 我今天有点累
听起来你今天有点累... 是工作太忙了吗？还是心里有压力？

小雨> /exit
好的，那我先不打扰你了... 想聊的时候随时找我。
[会话已保存]
```

### 7.2 命令

| 输入 | 行为 |
|------|------|
| 普通文本 | 作为 user 消息：**先**将 user 写入 `messages`（§2.4）→ 检索记忆 → 组装 prompt → LLM → 将 assistant 写入 `messages` → 按 §8 写入 `memory_fragments` |
| `/exit` | 结束当前 `session`（**不**删除数据），退出程序或回到人格选择（实现二选一，**须在 README 写明**；推荐：**退出进程**，下次启动新建 session） |
| `/switch` | **关闭当前 session**（持久化已完成写入）；立即回到人格选择；用户选新人格后 **新建** `session_id` |
| `/memories` | 打印当前 `persona_id` 下近期 `memory_fragments`（如最近 20 条）或调试摘要；**不参与** LLM |

### 7.3 状态机（约定）

- **人格已选、session 进行中**：所有对话绑定当前 `session_id` 与 `persona_id`。
- **`/switch`**：当前 session 不再追加消息；新人格对应 **新** `session_id`。
- **`/exit`**：优雅退出前确保已 flush 消息（与 stub LLM 测试一致）。

---

## 8. 记忆策略（v0.1）

### 8.1 产品原则（与 PLAN.md §2.2 一致，编码须理解）

以下原则 **v0.1 起即生效于文档与接口设计**；**不要求**首版实现全部分层与抽样逻辑（见 §1 非目标），**禁止**在文档或代码注释中把「人类式记忆」简化成**仅按时间衰减的全局遗忘**。

- **核心 vs 琐碎**：重要偏好、里程碑、用户强调「很重要」等属 **core**（v0.2+ 强制长期保留）；随口琐事属 **ephemeral**，将来用 **加权随机 + 预算帽 + 去重** 入库（PLAN「琐碎随机保留」），**不是**均匀随机。
- **未被抽入 `memory_fragments` 的琐事**：对话全文仍在 **`messages`** 的近期窗口内可见；跨很久以后依赖 PLAN 的 **`memory_traces`（影子痕迹）** — 极短、低置信，用于「好像有过」而非还原原文（§5.5）。
- **反模式**：无话题关联的纯随机插话；对**所有**记忆只做 `last_access` 时间降权并删除。

### 8.2 v0.1 最小实现（验收基线）

1. **短期记忆**：当前 `session` 最近 **10** 条 `messages`（角色 user/assistant；不含 system）。数值可来自 `config/app.yaml`，默认 10。
2. **长期记忆检索**：对 **当前用户输入**，调用 `MemoryRetriever.search(persona_id, query, limit=5)`，取 **2～3** 条注入（若不足则有多少用多少）。
3. **Prompt 组装顺序**（建议）：
   - 1 条 system：`Persona.system_prompt`
   - 可选 1 条 system 或 user 前缀：**仅事实性**罗列检索片段，例如：`以下是与你过去说过的话相关的片段：\n- ...`，避免模型混淆角色
   - **最近 5 轮**对话（10 条 user/assistant 交替，不足则全取）
   - 当前 user 输入

**写入 `memory_fragments` 的时机与内容（v0.1）**：

- 每轮 **user 发完且 assistant 已生成后**：将 **本轮 user 的原文** 追加写入 `memory_fragments`（**不做**摘要、**不做**结构化提取）。**对应 PLAN**：在分层未实现前，视为「基线行为」；`tier` / `salience` 列可留 **NULL**。
- **不**将 assistant 全文默认写入片段（减少噪声）；若实现选择写入 assistant 一句短答复，须在 §12 ASSUMPTION 说明。
- **单条 content 长度上限**（建议 2000 字符）：超出截断，防止 DB 膨胀。

**不**在 v0.1 做「关键信息提取」；与 §1 非目标一致。

### 8.3 低置信「熟悉但记不清」话术（可选，与 PLAN 对齐）

当 **仅**命中 `memory_traces`（或将来扩展的弱命中 / `recall_confidence` 低于阈值）、且 **无**高置信 `memory_fragments` 全文可用时，允许模型在 **人格语气**下表达 **不确定的熟悉感**，语义上接近：「我好像听你提过和…有关的，一下子想不起来了，你再跟我说说？」。

**硬约束（实现须遵守）**：

- **禁止**编造具体情节、数字、原句；**禁止**把 trace 的压缩文字当作用户原话引用。
- **须限频**（冷却或每会话次数上限），避免显得「什么都忘」或话术重复。
- 建议在 **system 或策略提示**中显式写明上述约束（可由 `PromptBuilder` 根据检索元数据附加）。

---

## 9. 技术约束与环境

| 项目 | 选择 | 理由 |
|------|------|------|
| 语言 | Python 3.10+ | 类型提示、dataclass |
| 数据库 | SQLite | 零配置，本地优先 |
| LLM | OpenAI API (gpt-4o-mini) | 成本低，速度快 |
| 长期检索 | FTS5（推荐）或 LIKE | v0.1 无向量依赖 |
| 配置 | YAML | 易读易改 |
| 测试 | pytest | 标准选择 |

### 9.1 运行与密钥

- 入口：`python -m src.main`（工作目录为项目根）。
- 提供 `.env.example`，至少包含：`OPENAI_API_KEY=`；可选 `OPENAI_BASE_URL=`（兼容代理）。
- 推荐使用 `python-dotenv` 加载 `.env`。

### 9.2 错误处理（最低标准）

- **未设置 `OPENAI_API_KEY`**：启动或首次调用 LLM 前提示清晰错误信息，**退出码非 0**。
- **网络 / API 失败**：向用户展示简短失败原因，**不**崩溃静默；本轮可不写入 assistant（实现若写入占位句，须文档说明）。

---

## 10. 质量要求与测试策略

### 10.1 必须包含

- 首次运行自动创建数据库与 schema；人格仅来自 YAML。
- 单元测试：`test_persona.py`、`test_memory.py`；集成测试：`test_integration.py`。
- 运行：`python -m pytest tests/ -v`

### 10.2 Mock LLM 契约（集成测试）

- Mock `LLMClient.chat` 返回 **固定字符串**（例如 `"ACK"`）。
- 断言：给定若干轮用户输入后，`messages` 表行数、**最后一条 assistant 内容**、以及是否调用 LLM **n 次**。
- **不**在 CI 中依赖真实 OpenAI 密钥。

### 10.3 代码规范

- 不确定处用 `# ASSUMPTION: ...`；**同时在 §12 汇总**，README 可链到 §12。

### 10.4 小步提交（后续改动）

- 第一次提交：完成 v0.1 MVP。
- 后续：每功能点独立可运行；改需求先改本文档再改测试。

---

## 11. 验收标准（与 pytest 建议用例名）

以下须 **全部满足**；测试文件名与用例名建议保持一致，便于 Agent 实现。

| ID | 场景 | 建议用例名 | 验证要点 |
|----|------|------------|----------|
| AC1 | 人格加载 | `test_cli_or_persona_lists_all_yaml_personas` | 启动或调用 `PersonaSource`，至少包含 `xiaoyu` 与 `stub` |
| AC2 | 记忆存储 | `test_messages_persist_across_runs` | 写入 ≥5 轮后重启（新进程或新 `MemoryStore` 实例），同一 `session_id` 或按产品定义的「继续上次会话」可读历史（v0.1 若仅支持按 session_id 继续，须在 README 说明；**最低**要求：库内可查回此前写入的 `messages`） |
| AC3 | 记忆召回 | `test_memory_fragment_retrievable_for_prompt` | 用户说过含「咖啡」的语句并已入库；之后查询触发检索，**返回片段列表中含该事实**（不要求 LLM 一定复述，**检索层**须命中） |
| AC4 | 会话隔离 | `test_persona_a_memory_not_returned_for_persona_b` | `persona_id=stub` 与 `xiaoyu` 各写一条 fragment，互相 `search` 不得交叉泄漏 |
| AC5 | 持久化 | `test_sqlite_file_survives_restart` | 删除进程/重开 DB 连接后数据仍在 |
| AC6 | 单元与集成 | `pytest tests/` 全绿 | 含 mock LLM |

**Given-When-Then 示例（AC3）**：

- **Given**：`persona_id=xiaoyu` 的 session 中用户曾说「我喜欢喝美式咖啡」并已落库至 `memory_fragments`  
- **When**：`MemoryRetriever.search("xiaoyu", "我平时喝什么咖啡", limit=5)`  
- **Then**：返回列表中至少一项包含「咖啡」或「美式」等与该事实一致的子串

---

## 12. ASSUMPTION 汇总（审计用）

| 编号 | 假设内容 |
|------|----------|
| A1 | 单用户本地使用，无 `user_id`；数据目录仅当前用户可访问。 |
| A2 | v0.1 长期检索为 FTS5 或 LIKE，**非** embedding；精度问题接受，v0.2 由 `EmbeddingMemoryRetriever` 替换。 |
| A3 | 人格仅 YAML，**无** DB `personas` 表；v0.2 迁移时可引入表与同步逻辑。 |
| A4 | `memory_fragments` 默认只存 **user** 原文；assistant 是否入库见 §8，若偏离须在此表更新说明。 |
| A5 | LLM 为同步调用；流式为 v0.2。 |
| A6 | v0.1 默认 **每轮 user 句入 `memory_fragments`**，**未**实现 PLAN 中的琐事加权抽样与 `memory_traces` 时，「记不清」话术可不启用；启用则须满足 §8.3。 |
| A7 | `memory_fragments.tier` / `salience` 在 v0.1 可为 **NULL**；v0.2+ 与 `MemoryWritePolicy` 对齐 PLAN。 |
| A8 | 每轮在调用 LLM **前**持久化本轮 **user** `messages` 行，降低中断丢句风险（§2.4）。 |

---

## 13. 交付物清单

```
requirements.txt
.env.example
config/app.yaml                 # 可选；若省略则代码内默认值须与 §8 一致
config/personas/xiaoyu.yaml
config/personas/stub.yaml
config/personas/README.md
src/main.py 及各模块
tests/*.py（pytest 全通过）
README.md（运行方式、命令、ASSUMPTION 链接）
```

---

## 附录 A：与 PLAN.md 后续能力对照

| PLAN 能力 | v0.1 承接方式 |
|-----------|----------------|
| 意图路由 | 未引入；CLI 命令硬编码 |
| 情绪 / 事实提取 | 非目标；扩展点见 §2 |
| 向量记忆 | `embedding` 列预留；`MemoryRetriever` 替换 |
| 人格演化 | `PersonaSource` 替换为可写回源 |
| 人类式记忆（core/ephemeral、加权随机、trace、低置信话术） | §8 原则 + §5 列/表预留；完整逻辑 v0.2+ |
| nanobot 式多通道 / 工具循环 / skills | 非目标；§2.4 仅借鉴会话与持久化习惯 |

---

**编写日期**：2026-04-21  
**最后更新**：2026-04-23  
**版本**：v0.1（已同步 PLAN 记忆机制原则与预留；§2.4 nanobot 轻量对照）
