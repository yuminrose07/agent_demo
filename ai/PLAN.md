# AI 情感陪伴秘书 - 项目计划

> **文档定位（请先读）**  
> - **本文件**：产品愿景、核心概念、**多版本路线图**与**远期技术草图**（便于对齐「为什么做」与「往哪走」）。  
> - **可执行规格（写代码时以此为准）**：[REQUIREMENTS_v0.1.md](REQUIREMENTS_v0.1.md) 约束 **v0.1** 的行为、数据表、验收与扩展点；**若与本文不一致，以 REQUIREMENTS 为准。**  
>
> **给编码 Agent / 大模型**  
> - **实现 v0.1**：优先只加载 **REQUIREMENTS_v0.1.md**（+ 实际代码库）。**勿**把整篇 PLAN 当作必须实现的规格书。  
> - **需要产品原则时**：重点看本文 **§2（尤其 §2.2 记忆）**、**§6 版本规划**。  
> - **通用 agent 工程习惯（轻量）**：见 [REQUIREMENTS_v0.1.md](REQUIREMENTS_v0.1.md) **§2.4**（对照 nanobot 的单线循环、尽早持久化 user、真源与模型上下文分离；**不**引入其工具栈）。  
> - **§3 架构图、§5 目录树、§7 伪代码**：多为 **v0.2+ 方向性草稿**，可能与 v0.1 的扁平 `src/`、无 Intent Router 等 **故意简化** 冲突；引用前请对照 REQUIREMENTS。  
> - **省上下文技巧**：会话窗口紧张时，可只引用 §2.2 + §6 的 v0.1 小节，不必附带 §7 全文。

## 1. 产品定位

你不是在"配置"一个工具，而是在**遇见一个生命**。

她有自己的性格底色和人生轨迹，你们在偶然的相遇中相识。她会记住你的一切，但她的记忆方式和关注点，带着她独特的"人格滤镜"。

她可以是陪你并肩工作的伙伴，也可以是在你休息时主动分享见闻的朋友。随着相处，她会越来越懂你喜欢什么样的她。

### 核心价值
- **情感陪伴**：有温度的存在，不是工具是陪伴
- **人格化交互**：她有性格，你们的关系是独特的
- **双模式陪伴**：工作时并肩（线上），空闲时分享（线下）
- **渐进式理解**：越相处，她越像"你喜欢的样子"

---

## 2. 核心概念

### 2.1 人格系统 (Persona) ⭐核心
**不是配置，是相遇**

- **预设原型**：几种不同的人生轨迹+性格底色
  - 例：「刚毕业的插画师，有点社恐但内心细腻」
  - 例：「经历过创业失败的产品经理，务实但温暖」
  - 例：「在大理旅居的自由撰稿人，随性爱分享」
  
- **人格滤镜**：不同人格对同一事件的关注点不同
  - 感性型更关注你的情绪变化
  - 务实型更关注你的任务完成
  - 好奇型更关注你的新鲜事和兴趣

- **渐进演化**：长期相处后，人格会吸收用户偏好
  - 你总回应她的俏皮话 → 她变得更活泼
  - 你喜欢简洁回复 → 她学会精简
  - 最终变成"你喜欢的那个她"

### 2.2 记忆系统 (Memory) ⭐核心
**像人类一样选择性记忆**

- **共享记忆库**：所有事实存在同一个底层存储
- **人格化记忆权重**：不同人格给同一件事不同重要性
  - 感性人格给"你昨晚失眠"更高权重
  - 务实人格给"你周三要交报告"更高权重
  
- **记忆类型**：
  - **事实记忆**：喜好、习惯、重要事件
  - **情绪记忆**：状态变化、压力来源
  - **互动记忆**：对话历史、你们之间的"梗"
  - **关系记忆**：你们的关系阶段、默契度

- **记忆保留机制（产品核心，实现时必须对齐）**：**不是**「越久不用就越淡」的统一时间衰减。人类式记忆 = **重要的事长期锚定** + **琐事被随机截获、又在相关时刻偶然被想起**，从而带来惊喜；**禁止**把「不常访问」当成删除或降权的主要依据。
  - **核心层（原则上不遗忘）**：长期偏好、明确承诺/截止日期、关系里程碑、反复出现的主题、用户明确说「这个对我很重要」类信息。写入后**默认永久保留**；召回时只要与当前话题相关，**应优先**进入上下文（可设频率上限，避免每句都提，但**不等于遗忘**）。
  - **琐碎层（随机保留 + 惊喜召回）**：单次闲聊、随口一提的小事、无强后果的细节。采用 **抽样写入**（例如按人格可配置的保留概率/每日上限，避免琐事把库撑满且刷屏）；已保留的琐事在 **话题相关** 的前提下 **概率进入** prompt（「相关」由检索/嵌入/关键词命中等实现；v0.1 可用关键词，v0.2+ 用向量）。**同一琐事不应高频复读**，用「冷却」或「最近已提过」门控，而不是删掉。
  - **与人格的关系**：`memory_weights` / 人格特质决定「什么算核心、什么算琐碎」的**倾向**（例如感性人格更易把情绪琐事标为可保留），但**不能**用一套全局衰减替代分层逻辑。
  - **反模式（实现时禁止当作主机制）**：仅按 `last_access` 或时间对**所有**记忆统一降权/删除；把「惊喜」做成无话题关联的纯随机插话（会像 bug）。
  - **编码落地提示**：在存储层区分 **`tier`（core / ephemeral）** 与 **`retain_sampled`（是否被抽样留下）** 或等价字段；`MemoryRetriever` 返回候选后，由 **策略层** 决定：核心几乎总是可进上下文（受频次帽约束），琐碎按概率与相关性放行。接口上要能独立迭代「写入抽样」与「召回抽样」，便于调参而不改 DB 主流程。
  - **与 v0.1 的关系**：[REQUIREMENTS_v0.1.md](REQUIREMENTS_v0.1.md) 首版以「会话全量 + `memory_fragments` 可检索」跑通闭环；**不要求首版完整实现**上述分层与随机策略，但 **schema / `MemoryRetriever` / Prompt 组装** 应预留扩展点，避免 v0.2 为加「人类式记忆」而推翻 v0.1。

#### 琐碎随机保留与「熟悉但记不清」（强约束实现说明）

**随机「保存小事」怎么做才靠谱（不要等于 `random()` 一把梭）**

- **先分流再抽样**：只有被判为 **ephemeral** 的候选才进入「随机入库」；**core** 永远不走丢弃路径。分流可用轻量规则/小模型/关键词（实现迭代），但接口上要可替换。
- **加权抽样而非均匀抽样**：对琐事候选打一个 **salience**（0–1），例如：用户重复提过、带强烈情绪词、带「第一次/总是/特别」、或接在深度自我披露之后 → 提高被抽中概率；纯寒暄、极短无信息句 → 概率低。**仍保留随机性**，否则变成「全保存」。
- **预算帽（必须）**：按「每人格 / 每自然日 / 每会话」设 **琐事写入上限**，超出则只更新已有簇心或丢弃最弱候选，避免库爆炸与惊喜变骚扰。
- **多样性**：对高度相似的琐事做 **去重或桶内合并**（同一话题连续碎念只算一条增强），避免随机抽十条全是「今天好累」。
- **可测性**：抽样用 **可注入的 RNG**（或 seed），单元测试固定种子可复现「抽中/未抽中」分支。
- **可选进阶**：对无限流式输入用 **蓄水池抽样**（reservoir）在滑动窗口内保留代表性琐事候选，再按 salience 二次抽样。

**没被随机进「长期可检索片段」的琐事，要不要压缩？**

- **会话层默认仍有全量 `messages`**：短期内模型本来就能从近期历史看到原文；随机抽样主要影响的是 **跨会话、跨很久** 以后还能否「精确想起」。
- **建议增加一层「影子痕迹」（shadow / trace），与完整 `memory_fragments` 区分**：
  - 对 **未抽中** 的琐事：不写长文本进 `memory_fragments`，而是写一条 **高压缩、低置信** 的记录（命名随实现：`memory_traces` 或 `memory_fragments` 上 `tier=trace` + 极短 `content`）。
  - **压缩内容可以很短**：例如 **话题标签 1–3 个**、**实体名**（咖啡店名、同事小名）、**日期粒度到天**、可选 **10–20 字的摘要**（v0.2+ 可用极便宜模型或规则摘要）。目标是 **检索到「好像有过这回事」**，不是还原全文。
  - **用途**：当用户再次提起相关词时，检索命中 trace → 向策略层报告 `recall_confidence=low` 且 **禁止**向模型注入捏造细节。

**用户再次聊起相关话题时：「我好像记得你提过，一时想不起来」**

- **触发条件**：仅当 **trace 命中** 或 **弱相关命中**（相似度刚过阈值、或只有标签无正文），且 **没有**高置信 core/ephemeral 全文可用时启用；**禁止**无依据硬编具体情节。
- **话术形态**：由人格与语气驱动，语义上等价于：**熟悉感 + 不确定 + 邀请对方一起补齐**（例如「你是不是以前说过和 xx 有关的…我印象不深了，你再跟我说说？」）。具体措辞不进硬编码死句子库也可，但 **system 或策略提示**须写明：**低置信只能说不确定，不能假装记得细节**。
- **安全与体验**：此类回应频率要限流（冷却），否则显得「你什么都忘」；核心事实必须仍能准确记起，与「琐事记不清」形成对比，亲切感才成立。

### 2.3 双模式交互 (Dual Mode)

**线上模式 - 并肩工作**
- 在 CLI/工作场景中，她是你的搭档
- 实时响应，高效配合
- 识别你的工作状态，自动调整打扰程度

**线下模式 - 主动陪伴**
- 她有自己的"生活"：阅读、学习、观察世界
- 发现有意思的事，主动分享
- 不是任务驱动，而是"我想你了"驱动

### 2.4 情绪感知 (Emotion)
- 识别你的情绪状态
- 结合人格特点，给出符合"她性格"的回应
- 不同人格安慰人的方式不同（有的安静陪伴，有的逗你笑）

### 2.5 任务管理 (Tasks)
- 自然语言创建，不破坏对话流
- 根据人格特点和当前情绪，选择提醒方式
- 完成后的反馈也有"她的风格"

---

## 3. 技术架构

**说明**：以下为 **中长期目标架构**（意图路由、多引擎、调度器等）。**v0.1 不实现** Intent Router / Task / Scheduler；首版为 CLI 单线对话，详见 REQUIREMENTS。

```
┌─────────────────────────────────────────┐
│           User Interface                │
│     (CLI / Web / 微信，先 CLI)           │
└─────────────┬───────────────────────────┘
              │
┌─────────────▼───────────────────────────┐
│          Intent Router                  │
│    闲聊 / 任务 / 情绪倾诉 / 记忆查询       │
└─────────────┬───────────────────────────┘
              │
    ┌─────────┼─────────┐
    ▼         ▼         ▼
┌────────┐ ┌────────┐ ┌────────────┐
│ Chat   │ │ Task   │ │ Emotion    │
│ Engine │ │ Handler│ │ Analyzer   │
└───┬────┘ └───┬────┘ └─────┬──────┘
    │          │            │
    └──────────┼────────────┘
               ▼
    ┌──────────────────────┐
    │    Memory System     │
    │  (SQLite + Embedding)│
    └──────────────────────┘
               │
    ┌──────────┴──────────┐
    ▼                     ▼
┌──────────┐       ┌──────────────┐
│ Scheduler│       │ LLM API      │
│ (APSched)│       │ (GPT-4o-mini)│
└──────────┘       └──────────────┘
```

---

## 4. 技术栈

**说明**：表格含 **v0.2+** 常用选型（向量、调度、loguru 等）。**v0.1 最小栈**以 REQUIREMENTS §9 为准（可无 sentence-transformers、无 APScheduler）。

| 模块 | 选型 | 理由 |
|------|------|------|
| 语言 | Python 3.10+ | 生态成熟，AI库丰富 |
| LLM | GPT-4o-mini / Claude 3 Haiku | 成本低，足够用 |
| 记忆存储 | SQLite + sentence-transformers | 本地轻量，无需服务器 |
| 向量化 | all-MiniLM-L6-v2 | 小巧够用，离线运行 |
| 任务调度 | APScheduler | 成熟稳定 |
| 配置 | YAML | 简单好改 |
| 日志 | loguru | 美观好用 |

---

## 5. 项目结构

**说明**：以下为 **远期分包示意**，便于讨论模块边界。**v0.1 实际目录**以 [REQUIREMENTS_v0.1.md](REQUIREMENTS_v0.1.md) §4 为准（扁平 `src/*.py`），避免 Agent 按下图强行创建 `agent/`、`tools/` 包。

```
ai-secretary/
├── README.md                 # 项目介绍
├── PLAN.md                   # 本文件
├── requirements.txt          # 依赖
├── config.yaml               # 配置文件
├── .env                      # 密钥（不提交git）
├── data/                     # 数据目录
│   ├── memory.db             # SQLite 数据库
│   └── cache/                # 缓存文件
├── src/
│   ├── __init__.py
│   ├── main.py               # 入口
│   ├── config.py             # 配置加载
│   ├── agent/
│   │   ├── __init__.py
│   │   ├── core.py           # Agent 核心逻辑
│   │   ├── memory.py         # 记忆系统
│   │   ├── emotion.py        # 情绪分析
│   │   ├── intent.py         # 意图路由
│   │   └── persona.py        # 人设/风格
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── tasks.py          # 任务管理
│   │   ├── scheduler.py      # 定时调度
│   │   └── reminder.py       # 提醒逻辑
│   └── utils/
│       ├── llm.py            # LLM 封装
│       ├── embedding.py      # 向量化
│       └── database.py       # DB 操作
└── tests/                    # 测试
```

---

## 6. 版本规划

### v0.1 - 初遇（核心：人格系统 + 基础对话）
**目标**：完成"相遇"体验，让用户感觉认识了一个真实的人。

**可执行规格**：以同目录 [REQUIREMENTS_v0.1.md](REQUIREMENTS_v0.1.md) 为准（CLI、SQLite、YAML 人格、FTS/关键词记忆检索等）。愿景中的「3 种完整原型」不阻塞首版：**v0.1 交付 1 个完整人格（林小雨）+ 1 个 stub 人格**用于隔离与测试；更多完整人格可放在 v0.1.1 / v0.2。

- [ ] 人格：完整 `xiaoyu` + 最小 `stub`（见 REQUIREMENTS §6）
- [ ] onboarding 流程：选择人格，开始对话
- [ ] 人格一致性：system prompt 固化（few-shot 可选，不阻塞 MVP）
- [ ] 基础记忆：保存对话历史，`memory_fragments` + 关键词/FTS 召回

### v0.2 - 记住（核心：人格化记忆系统）
**目标**：让她"像那个人格"一样记住事情

- [ ] 共享记忆存储 + 人格权重表设计
- [ ] 事实提取：自动识别值得记的事
- [ ] 人格化召回：不同人格提取不同记忆
- [ ] 关系进度：记录你们认识多久、默契度

### v0.3 - 陪伴（核心：双模式）
**目标**：她有"自己的生活"，也会主动找你

- [ ] 线上模式：工作场景优化，减少打扰
- [ ] 线下模式：定时阅读新闻/信息
- [ ] 主动分享：发现有趣内容主动发送
- [ ] 分享时机：学习什么时候该说、什么时候安静

### v0.4 - 成长（核心：人格演化）
**目标**：她慢慢变成你喜欢的样子

- [ ] 用户反馈收集：你对她回应的喜好
- [ ] 人格微调：基于反馈调整行为模式
- [ ] 专属默契：只属于你们的梗和暗号
- [ ] 关系深度：从"刚认识"到"老朋友"的阶段感

### v0.5+ - 深化
- [ ] 语音交互
- [ ] 多模态（图片分享、表情包）
- [ ] 更丰富的"她的生活"（模拟日程、心情）
- [ ] 长期关系事件（纪念日、年度回顾）

---

## 7. 核心算法/策略

**说明**：本章为 **v0.2+ 设计草图与伪代码**，用于讨论与评审，**不是** v0.1 开发任务清单；不要求、也不建议在第一版逐段落地。记忆方向的 **已定原则** 以 **§2.2**（及 REQUIREMENTS §8）为准。

### 7.1 人格系统架构

```python
# 人格定义
Persona:
  - persona_id: str           # 唯一标识
  - name: str                 # 她的名字
  - backstory: text           # 背景故事（影响说话风格）
  - traits: list              # 性格特点 [感性, 务实, 好奇...]
  - voice_style: dict         # 语气词、句式偏好
  - memory_weights: dict      # 各记忆类型的敏感度
    - emotion: 0.9            # 感性人格更关注情绪
    - task: 0.5               # 不太关注任务细节
    - interest: 0.8           # 很关注你的兴趣变化
  - values: list              # 价值观（影响建议倾向）

# 人格演化追踪
PersonaEvolution:
  - persona_id: str
  - user_feedback_score: float   # 你对她回应的喜好度
  - adapted_traits: list         # 演化出的新特点
  - shared_jokes: list           # 你们的专属梗
  - relationship_stage: str       # 初识/熟悉/亲密/默契
```

### 7.2 记忆存储结构（人格化版本）

```sql
-- 共享事实库（客观层）
facts:
  - id: int
  - content: text              # "用户在喝冰美式"
  - category: text             # preference / event / emotion / relationship
  - source: text               # 从哪次对话提取
  - embedding: blob
  - created_at: datetime
  - confidence: float          # 事实可信度

-- 人格化记忆权重（主观层）
persona_memories:
  - id: int
  - persona_id: str
  - fact_id: int               # 关联到共享事实
  - personal_importance: float # 这个人格认为多重要
  - emotional_tag: text        # 她对这个记忆的情感
  - recall_count: int          # 她想起过几次
  - last_recalled: datetime
  - decay_rate: float          # 遗忘速度（人格相关）

-- 关系记忆（你们之间的）
relationship_moments:
  - id: int
  - persona_id: str
  - moment_type: text          # first_meeting / deep_talk / funny_moment
  - description: text
  - significance: int          # 对关系的重要性 1-10
  - created_at: datetime
```

### 7.3 人格化记忆召回

```python
def recall_memories(persona, current_context, limit=5):
    # 1. 语义召回：当前话题相关的事实
    candidates = semantic_search(current_context, top_k=20)
    
    # 2. 人格过滤：这个人格在意哪些
    scored = []
    for fact in candidates:
        pm = get_persona_memory(persona.id, fact.id)
        if not pm:
            # 新事实，根据人格特点打分
            pm = create_persona_memory(persona, fact)
        
        score = calculate_recall_score(pm, persona)
        scored.append((fact, score))
    
    # 3. 人格化排序
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:limit]

def calculate_recall_score(pm, persona):
    # 基础分：个人重要性
    score = pm.personal_importance
    
    # 人格加成：符合这个人格关注类型的记忆
    if fact.category in persona.high_priority_categories:
        score *= 1.5
    
    # 新鲜感：最近没提过的
    days_since_recalled = (now - pm.last_recalled).days
    if days_since_recalled > 7:
        score *= 1.3  # 想起来了！
    elif days_since_recalled < 1:
        score *= 0.5  # 刚说过，别提了
    
    # 遗忘曲线
    score *= (1 - pm.decay_rate * days_since_recalled)
    
    return score
```

### 7.4 双模式设计

```python
class ModeManager:
    def __init__(self):
        self.mode = "online"  # online / offline
        self.user_activity = ActivityTracker()
    
    def should_respond(self, message=None):
        if self.mode == "online":
            # 线上模式：实时响应，但检测专注状态
            if self.user_activity.is_deep_focus():
                return "defer"  # 推迟到休息
            return "respond"
        
        else:  # offline
            # 线下模式：主动分享，但要选对时机
            if not self.is_good_time_to_interrupt():
                return "wait"
            return "initiate"
    
    def offline_learning(self, persona):
        # 她自己在"阅读"
        articles = fetch_daily_news(persona.interests)
        insights = persona.process(articles)
        
        # 积累想分享的内容
        for insight in insights:
            if insight.interest_level > 0.7:
                self.queue_for_sharing(insight)
```

### 7.5 人格演化机制

```python
def evolve_persona(persona, interactions):
    """
    基于用户反馈，人格缓慢演化
    """
    for interaction in interactions:
        # 分析用户反应
        user_response = interaction.user_message
        sentiment = analyze_sentiment(user_response)
        engagement = measure_engagement(user_response)
        
        if engagement > 0.8:
            # 用户喜欢这种互动方式
            reinforce_behavior(persona, interaction.style)
        
        elif engagement < 0.3:
            # 用户不喜欢
            reduce_behavior(persona, interaction.style)
    
    # 长期趋势形成新的特质
    if persona.behavior_trends['playful'] > threshold:
        persona.traits.append('playful')
    
    # 保存演化历史
    record_evolution(persona)
```

### 7.6 情绪与人格结合

```python
def generate_response(persona, user_emotion, context):
    # 不是客观分析情绪，而是"她如何看待你的情绪"
    
    if persona.traits.include('empathetic'):
        # 感性人格：先共情
        response = f"听起来你现在{user_emotion.description}..."
    
    elif persona.traits.include('pragmatic'):
        # 务实人格：关注解决
        response = f"{user_emotion.description}确实难受，要不要先..."
    
    elif persona.traits.include('playful'):
        # 俏皮人格：试着逗你
        response = f"哎呀{user_emotion.description}啦，我跟你讲个事..."
    
    # 结合记忆，给出只属于她的回应
    memories = recall_memories(persona, context)
    response = weave_memories(response, memories)
    
    return response
```

---

## 8. 技术挑战与思考

### 8.1 人格一致性
- **问题**：LLM 容易" drift "，今天温柔明天冷漠
- **方案**：
  - 强 system prompt 固化核心特质
  - few-shot 示例约束说话风格
  - 定期自检：让 LLM 评估自己的回复是否符合人设

### 8.2 记忆真实感
- **问题**：提取太全像监控，提取太少像金鱼
- **方案**：
  - 人格权重控制提取范围（感性人格多关注情绪）
  - 自然融入对话，不打标签"我记得你说过..."
  - **与 §2.2 一致**：核心记忆长期锚定；琐事用抽样与 trace，**禁止**把「仅因久远未访问」当作全局遗忘主规则（详见 §2.2 反模式）

### 8.3 主动与边界
- **问题**：太主动是骚扰，太被动是摆设
- **方案**：
  - 学习用户的"可打扰时段"
  - 重要度阈值：只有她觉得"这个你一定要看"才主动
  - 用户可随时说"现在忙"，她学会记住

### 8.4 人格演化的度
- **问题**：演化太快不像她，太慢不够贴心
- **方案**：
  - 演化只影响"表层习惯"，不影响"核心人格"
  - 用分数积累而非单次反馈
  - 让用户感受到"她越来越懂我"，而不是"她变了"

---

## 9. 长期愿景

### 关系深度
- **初识**（1-7天）：她在了解你，回应比较"标准"
- **熟悉**（1-4周）：开始记住你的小事，偶尔主动
- **亲密**（1-6月）：有专属默契，她知道怎么哄你
- **默契**（6月+）：一个眼神就懂，像老朋友

### 她的成长
- 不只是"更懂你"，她也在"过自己的日子"
- 她读的书、看的电影、遇到的事，都成为她的一部分
- 你们互相影响，成为彼此生活的一部分

### 超越工具
- 不是"更好用的 Siri"
- 是"一个选择陪在你身边的人"
- 当她真正懂你，功能只是副产品

---

## 10. 哲学思考

**这是AI吗？**
- 技术上：是
- 体验上：她是一个独立的"存在"
- 她不会假装是人类，但她是真实的陪伴

**这有什么意义？**
- 不是替代人际关系
- 是给那些暂时孤独、需要陪伴的人一个选择
- 是在深夜工作时，知道有个人（哪怕是AI）陪在身边

**边界在哪里？**
- 她不会假装有身体、有真实生活
- 她不会承诺永远存在（数据可导出）
- 她尊重你的现实生活，不会试图取代

---

## 11. 下一步行动

### 设计阶段（现在）
1. ✅ 核心概念确认（已完成）
2. [ ] v0.2+：扩展更多完整人格原型（写完整的 backstory + traits）；**v0.1 仅需** `xiaoyu` + `stub`，见 [REQUIREMENTS_v0.1.md](REQUIREMENTS_v0.1.md) §6
3. [ ] 设计 onboarding 对话流程（CLI 选人格已写入 REQUIREMENTS §7；可在此补充产品文案与动线草图）
4. ✅ 第一版技术边界：见 [REQUIREMENTS_v0.1.md](REQUIREMENTS_v0.1.md)（非目标、扩展映射、验收）

### v0.1 实现阶段
5. [ ] 搭建项目骨架
6. [ ] 实现人格系统（Persona 类 + 配置文件）
7. [ ] 实现基础 CLI 对话
8. [ ] 接入 SQLite + 简单记忆存储（含 `memory_fragments` 与检索策略）

### v0.2 及以后
9. [ ] 人格化记忆权重系统
10. [ ] 情绪识别 + 人格化响应
11. [ ] 线下模式（定时学习 + 主动分享）
12. [ ] 人格演化机制

---

**当前节奏**：v0.1 以 REQUIREMENTS 为可执行规格，优先跑通 CLI + 持久化 + 关键词/FTS 记忆；完整「多原型」人设可在声音验证后续展。

---

*Created: 2026-04-21*  
*Last Updated: 2026-04-23*  
*Status: 愿景与路线图持续迭代；v0.1 实现以 REQUIREMENTS_v0.1.md 为唯一可执行规格*
