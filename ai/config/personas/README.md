# 人格配置（YAML）

- 程序启动时加载本目录下**全部** `.yaml` 文件。
- 列表展示：`name` + 一行简介（取自 `traits` 首项，若无则 `system_prompt` 第一行非空行）。
- 人格**不落库**；`sessions.persona_id` / `memory_fragments.persona_id` 存 YAML 中的 `id`。
