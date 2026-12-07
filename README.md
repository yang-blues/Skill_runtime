# Agent Harness

一个面向个人学习与架构探索的、模块化、可扩展的 Agent 基础框架。

> 本项目是一个**持续迭代的开源学习与实践项目**，不是成熟的生产级企业框架。

## 目录

- [项目简介](#项目简介)
- [设计目标与核心理念](#设计目标与核心理念)
- [整体架构](#整体架构)
- [核心模块介绍](#核心模块介绍)
- [核心设计特点](#核心设计特点)
- [项目目录结构](#项目目录结构)
- [快速开始](#快速开始)
- [配置说明](#配置说明)
- [开发与扩展指南](#开发与扩展指南)
- [当前开发状态](#当前开发状态)
- [贡献指南](#贡献指南)
- [许可证](#许可证)

## 项目简介

这个项目的目标不是实现一个「能调用大模型和工具」的 Agent，而是探索如何构建一个具有清晰职责边界、可扩展运行时、可控工具执行能力和持久化工作流能力的 **Agent Harness（Agent 基础框架）**。

它主要用于：

- 学习和探索 Agent Harness 的架构设计与模块划分方式。
- 理解 Agent Runtime 的职责边界，以及运行时逻辑与业务决策逻辑如何分离。
- 实践 Skill 管理、上下文构建、工具执行治理、中间件扩展和工作流状态持久化。
- 提供一个可以阅读、理解、修改和扩展的代码基线。

当前以**单用户、本地运行**为主要设计目标，暂时不以多租户、企业级分布式部署为目标。

## 设计目标与核心理念

### 模块化与职责分离

Agent 的不同能力被拆分为职责明确的模块：决策编排、上下文组织、Skill 管理、工具执行、风险治理、状态持久化各自独立，通过定义良好的接口协作，避免业务逻辑、运行时逻辑和基础设施逻辑相互耦合。

模块化不等于过度拆分，也不意味着采用微服务。项目优先选择简单、清晰、可维护的单体结构：模块之间以对象注入和数据结构传递协作，而不是靠跨进程通信。

### 静态组件与动态数据分离

Graph 创建时只初始化长期不变的组件：模型绑定、工具集、策略注册表、上下文构建器、中间件管理器。而 Skill Catalog、已加载 Skill 及其上下文属于每次节点执行时从状态中读取的动态数据。这样，Skill 目录变化或会话状态变化都不需要重新编译 Graph。

### 执行可靠性与风险治理是两个独立维度

「工具执行是否可靠」和「工具是否允许执行」是两类不同问题，项目用两套独立的配置、注册表和执行链来表达：前者关注超时、重试、退避与异常归一化；后者关注风险等级、启用状态与人工确认。二者不互相替代，也不合并成单一策略对象。

### 安全默认与渐进扩展

未配置风险策略的工具默认拒绝执行；敏感工具默认不允许自动重试；恢复中断时只接受明确的批准值。框架只提供必要的基础机制和少量默认处理器，不预置大量中间件，把具体策略留给扩展者定义。

## 整体架构

下图根据源码中的实际组装与调用关系绘制。实线表示运行期调用或数据流，虚线表示配置注入，以及尚未接入主链路或属于未来扩展的关系。

```mermaid
flowchart TB
    subgraph S0["Infrastructure / 应用入口"]
        APP["main.py<br/>FastAPI lifespan<br/>资源初始化与 Graph 编译"]
        POOL["infrastructure/checkpointer.py<br/>连接池与 Checkpointer 工厂"]
        DB[("外部持久化存储<br/>Checkpoint 数据表")]
    end

    subgraph S1["Agent 决策层"]
        GRAPH["agent/graph.py<br/>StateGraph 组装与编译"]
        AGENT["agent 节点<br/>上下文构建 + 模型决策"]
        TNODE["tools 节点<br/>ToolNode 与调用包装"]
        STATE["agent/state.py<br/>AgentState 与 reducer"]
    end

    subgraph S2["Context Builder"]
        CB["ContextBuilder<br/>生成 ContextSnapshot"]
        PROMPT["agent/prompts.py<br/>系统提示模板"]
        CATALOG["Skill Catalog<br/>动态目录文本"]
    end

    subgraph S3["Skill Runtime"]
        LOADER["SkillLoader<br/>发现 / 元数据解析 / 加载"]
        REG["SkillRegistry<br/>内存注册表"]
        IO["ResourceReader / ScriptRunner<br/>资源读取与脚本执行"]
        DISK[("skills/ 目录<br/>SKILL.md / references / scripts")]
    end

    subgraph S4["Tool Runtime 执行可靠性"]
        TOOLS["agent/tools.py<br/>Skill 生命周期工具集"]
        TCFG["ToolPolicy 配置"]
        TREG["ToolPolicyRegistry"]
        WRAP["ToolMiddlewareWrapper<br/>统一包装工具调用"]
        INT["ToolInterceptor<br/>超时 / 重试 / 退避 / 异常"]
    end

    subgraph S5["Middleware 扩展机制"]
        MGR["ToolMiddlewareManager<br/>顺序调度与短路"]
        PROTO["Before / After 协议<br/>Context / Decision / Result"]
    end

    subgraph S6["Tool Risk Governance"]
        RCFG["ToolRiskPolicy 配置<br/>等级 / 启用 / 审批"]
        RREG["ToolRiskPolicyRegistry<br/>初始化后冻结"]
        RMW["ToolRiskPolicyMiddleware<br/>默认前置处理器"]
    end

    subgraph S7["Checkpoint Persistence"]
        CKPT["Checkpointer<br/>注入 Graph"]
        THREAD["会话隔离<br/>thread_id"]
        RESUME["工作流中断与恢复<br/>interrupt + Command resume"]
    end

    subgraph S8["独立子系统 / 未来扩展（未接入主链路）"]
        APPR["runtime/approval/<br/>审批记录模型与存储抽象"]
        FUTURE["graph / node 级 Middleware<br/>占位目录"]
    end

    APP -->|"lifespan 初始化"| POOL
    POOL -->|"构造"| CKPT
    CKPT -->|"注入"| GRAPH
    CKPT --> DB
    THREAD -->|"标识会话"| CKPT
    RESUME -->|"依赖"| CKPT

    GRAPH -->|"add_node"| AGENT
    GRAPH -->|"add_node"| TNODE
    AGENT -->|"tools_condition 分支"| TNODE
    TNODE -->|"结果回传"| AGENT
    AGENT -->|"读写"| STATE
    STATE -->|"整状态持久化"| CKPT

    AGENT -->|"每轮 build state"| CB
    CATALOG -->|"注入快照字段"| CB
    CB -->|"上下文快照"| PROMPT
    PROMPT -->|"渲染后调用模型"| AGENT

    LOADER -->|"扫描"| DISK
    LOADER --> REG
    REG -->|"提供元数据"| CATALOG
    IO --> DISK
    TOOLS -->|"load / unload / reload / refresh"| LOADER
    TOOLS -->|"read_resource / run_script"| IO
    TOOLS -->|"绑定为工具"| TNODE

    TNODE -->|"wrap_tool_call"| WRAP
    WRAP -->|"1. Before"| MGR
    MGR -->|"按序执行"| PROTO
    MGR -->|"调用默认处理器"| RMW
    RCFG -.->|"初始化"| RREG
    RMW -->|"查询策略"| RREG
    RMW -->|"REQUIRE_APPROVAL 触发审批"| RESUME
    WRAP -->|"2. 放行后"| INT
    TCFG -.->|"初始化"| TREG
    TREG -->|"提供执行策略"| INT
    INT -->|"3. 执行原始工具"| TOOLS
    WRAP -->|"4. After"| MGR
    WRAP -->|"返回结果"| TNODE

    APPR -.->|"尚未接入"| WRAP
    FUTURE -.->|"占位"| MGR
```

读图补充：

- `DENY` 决策会直接返回错误结果，不再进入拦截器；图中只画出 `REQUIRE_APPROVAL` 这条需要暂停与恢复的分支。
- Checkpoint 持久化的是整个 Graph State，不只保存对话消息。
- `runtime/approval/` 与 `graph/`、`node/` 级 Middleware 目录以虚线表示：前者已实现但未接入主链路，后者目前只是占位。

## 核心模块介绍

### 应用入口与 Infrastructure

[`main.py`](main.py) 通过应用生命周期钩子完成资源初始化，并把编译好的 Graph 挂载到应用状态上。[`infrastructure/checkpointer.py`](infrastructure/checkpointer.py) 负责创建连接池、构造 Checkpointer、执行初始化迁移，并在退出时释放资源。把资源生命周期收拢到基础设施层，是为了让 Graph 组装代码只关心「拿到一个 Checkpointer」，而不关心连接如何创建和关闭。

### Agent 决策层

[`agent/graph.py`](agent/graph.py) 是运行时组件的集中组装点：创建 Skill 运行时组件、工具集、上下文构建器、两套策略注册表和中间件管理器，然后定义 `agent` 与 `tools` 两个节点及其条件边，最后编译为带 Checkpointer 的 Graph。[`agent/state.py`](agent/state.py) 定义状态结构与合并规则，[`agent/prompts.py`](agent/prompts.py) 定义系统提示模板，[`agent/tools.py`](agent/tools.py) 定义暴露给模型的工具，[`agent/tool_config.py`](agent/tool_config.py) 集中声明两类策略配置。

### Skill Runtime

Skill 不是一段提示词，而是一种可被动态发现、加载、读取和执行的能力扩展机制，位于 [`runtime/skill/`](runtime/skill/)、[`runtime/resource_reader.py`](runtime/resource_reader.py) 和 [`runtime/script_runner.py`](runtime/script_runner.py)。

- **发现与注册**：扫描 Skill 目录，解析 `SKILL.md` 的 YAML Frontmatter，成功后原子替换内存注册表，避免扫描失败留下不完整状态。
- **生命周期管理**：会话内的加载、卸载、重新加载，以及运行时的目录刷新，分别作用于「会话上下文」和「注册表」两个不同层次。
- **资源读取与脚本执行**：按需读取参考资料、执行内置脚本，并对相对路径、路径穿越、脚本类型、执行超时与输出长度做约束。
- **Catalog 与动态上下文**：从当前注册表动态生成能力目录，作为上下文快照的一部分注入提示。

Skill 的管理能力与 Agent 核心决策逻辑相互分离，后续扩展更多 Skill 能力不需要改动决策节点。

### Context Builder

[`runtime/context/context_builder.py`](runtime/context/context_builder.py) 根据当前状态组织一次模型请求所需的全部信息，产出不可变的 [`ContextSnapshot`](runtime/context/context_snapshot.py)：对话消息、已加载 Skill 名称、已加载 Skill 完整指令、当前可用 Skill 目录。上下文组织逻辑集中在此处，不散落在 Agent 节点中；快照使用不可变数据结构，避免下游意外修改本轮上下文。

### Tool Runtime

工具执行不是简单地把函数绑定给模型。[`runtime/tool/`](runtime/tool/) 提供统一执行管理：

- [`tool_policy.py`](runtime/tool/tool_policy.py) 与 [`tool_registy.py`](runtime/tool/tool_registy.py)：执行策略模型与注册表，初始化时校验「工具与策略完全匹配」。
- [`interceptor.py`](runtime/tool/interceptor.py)：超时控制、白名单异常重试、指数退避加随机抖动、异常归一化为错误结果。
- [`tool_middleware_wrapper.py`](runtime/tool/tool_middleware_wrapper.py) 与 [`tool_node_factory.py`](runtime/tool/tool_node_factory.py)：把治理链和执行链组合进工具节点。

执行可靠性策略与风险治理策略在这里是两个独立维度，各自有配置、注册表与执行阶段。

### Middleware 扩展机制

[`runtime/middleware/tool/`](runtime/middleware/tool/) 提供工具级中间件的最小机制：`Before` / `After` 协议、中间件上下文、治理决策、结果对象，以及负责顺序调度与短路的 Manager。具体处理器与统一调度机制分离，项目只内置一个默认前置处理器，不预置大量中间件。

> Graph 级、Node 级中间件属于未来扩展方向，当前对应目录仅为空占位，尚未实现。

### Tool Risk Governance

[`policies/tool_risk.py`](runtime/middleware/tool/policies/tool_risk.py) 定义风险等级、启用状态、是否需要人工确认，以及初始化后冻结的注册表；[`ToolRiskPolicyMiddleware`](runtime/middleware/tool/processors/tool_risk_policy/middleware.py) 是默认的 `Before` 处理器。每个工具拥有独立策略：禁用工具直接拒绝，需要确认的工具在执行前暂停并等待恢复，**未配置风险策略的工具一律拒绝执行**。

审批暂停与恢复依赖 Graph 的中断机制和 Checkpointer：只有恢复值为明确批准时才继续，其他值都视为拒绝。

### Checkpoint Persistence

Graph 编译时注入 Checkpointer，会话状态按 `thread_id` 隔离并持久化，应用重启后可恢复；工作流中断（审批）状态同样可持久化并在重启后继续。持久化的是包含 `messages`、`loaded_skills`、`skill_context` 在内的整个 Graph State。

> 这里保存的是**短期工作流状态**，不是长期记忆模块；当前未实现跨会话记忆、长期记忆或自动记忆提取。

### 独立审批记录子系统

[`runtime/approval/`](runtime/approval/) 定义了审批请求与记录模型、存储接口协议、幂等与状态机管理逻辑，并提供一个基于 Redis 的存储实现。**该子系统目前已实现，但尚未接入 Graph 主链路**；主链路的人工审批由前述中断机制完成，二者不要混淆。

## 核心设计特点

1. **Skill 作为运行时能力而非提示词**：能力目录动态构建、会话内可装卸可刷新、资源与脚本按需执行，管理逻辑独立于决策逻辑。
2. **上下文构建与决策解耦**：Agent 节点只负责「取快照 → 调用模型 → 写回消息」，上下文如何组织完全由构建器决定。
3. **统一的工具调用链**：`Before Middleware → Interceptor → 原始工具 → After Middleware`，治理判断、执行可靠性、结果处理各居其位。
4. **两套策略互不耦合**：执行策略决定是否重试与超时，风险策略决定是否允许执行与是否需要人工确认。
5. **安全默认**：未配置风险策略、被禁用、未获批准的工具都不会执行；重试只针对白名单异常，敏感工具不自动重试。
6. **状态与工作流一起持久化**：会话隔离、重启恢复、中断恢复共用同一套 Checkpoint 机制。
7. **扩展点收窄**：新增能力主要落在「新增 Skill」「新增工具级中间件」「调整策略配置」三处，不需要改动 Graph 编排。

## 项目目录结构

仅列出有助于理解架构的核心目录与文件，测试与临时文件未展开。

```text
.
├── main.py                          # 应用入口：生命周期内初始化资源并编译 Graph
├── agent/                           # Agent 决策层：编排、状态、提示、工具与策略配置
│   ├── graph.py                     # 运行时组件组装点与 Graph 编译
│   ├── state.py                     # AgentState 与状态合并规则
│   ├── prompts.py                   # 系统提示模板，消费上下文快照
│   ├── tools.py                     # 暴露给模型的 Skill 生命周期工具
│   └── tool_config.py               # 执行策略与风险策略的集中配置
├── runtime/                         # 运行时能力层，与决策逻辑分离
│   ├── skill/                       # Skill 发现、元数据、注册表与 Catalog
│   ├── context/                     # 上下文快照与构建器
│   ├── tool/                        # 工具策略、拦截器、中间件包装与工具节点工厂
│   ├── middleware/
│   │   ├── tool/                    # Before/After 协议、上下文、决策、结果、调度管理器
│   │   │   ├── policies/           # 风险策略模型与注册表
│   │   │   └── processors/         # 默认前置处理器
│   │   ├── graph/                   # 占位：Graph 级中间件（未来扩展）
│   │   └── node/                    # 占位：Node 级中间件（未来扩展）
│   ├── approval/                    # 独立审批记录子系统，尚未接入主链路
│   ├── resource_reader.py           # Skill 参考资料读取
│   └── script_runner.py             # Skill 脚本执行
├── infrastructure/                  # 基础设施层：Checkpoint 资源生命周期
│   └── checkpointer.py
├── llm_model/                       # 模型实例初始化
├── skills/                          # 磁盘上的 Skill 资产与格式规范
│   └── README.md                    # Skill 目录与 SKILL.md 格式说明
└── tests/                           # 各模块的单元测试与端到端测试
```

## 快速开始

### 环境准备

> ⚠️ **待补充**：仓库当前没有 `requirements.txt` / `pyproject.toml`，依赖版本尚未锁定。以下命令依据源码中的 import 整理，供本地环境准备参考。

```bash
pip install fastapi uvicorn python-dotenv PyYAML \
    langchain langchain-openai langgraph langgraph-checkpoint-postgres \
    "psycopg[binary]" psycopg-pool
```

此外需要一个可访问的持久化存储实例，以及一个兼容的模型服务端点与凭据。仅在使用 `runtime/approval/backends/redis_store.py` 时才需要 `redis` 依赖。

### 配置

在仓库根目录创建 `.env`（该文件已被 `.gitignore` 忽略，请勿提交）。变量名与含义见[配置说明](#配置说明)：

```dotenv
QWEN_KEY=
QWEN_BASE_URL=
POSTGRES_URI=
LANGGRAPH_STRICT_MSGPACK=
```

### 启动

```bash
uvicorn main:app --reload
```

启动日志出现应用启动完成后，`lifespan` 已完成连接池创建、Checkpoint 初始化与 Graph 编译。在 Linux / 容器环境中可直接使用 `uvicorn main:app`，并按部署需要指定监听地址。

### 当前交互方式

[`main.py`](main.py) 目前只负责应用生命周期与 Graph 编译，**未定义任何 HTTP 路由**。编译后的 Graph 存放在 `app.state.graph`，交互通过 Graph 的 `ainvoke`、`aget_state`、`aget_state_history` 以及 `Command(resume=...)` 完成；调用时需要提供形如 `config={"configurable": {"thread_id": "..."}}` 的会话标识。可参考 [`tests/test_fastapi_postgres_checkpointer.py`](tests/test_fastapi_postgres_checkpointer.py) 中的端到端用例了解完整调用方式。

### 平台限制

在 Windows 上，若不使用 `--reload`，异步数据库驱动与默认事件循环不兼容，`lifespan` 中的连接初始化会超时。开发阶段请使用 `--reload`；Linux / 容器中不存在这一限制。

## 配置说明

| 变量名 | 读取位置 | 是否必需 | 说明 |
| --- | --- | --- | --- |
| `POSTGRES_URI` | [`main.py`](main.py) | 必需 | Checkpoint 持久化存储的连接串；缺失时应用在启动阶段直接报错 |
| `QWEN_KEY` | [`llm_model/all_llm.py`](llm_model/all_llm.py) | 必需 | 模型服务凭据 |
| `QWEN_BASE_URL` | [`llm_model/all_llm.py`](llm_model/all_llm.py) | 必需 | 模型服务地址 |
| `LANGGRAPH_STRICT_MSGPACK` | 现有本地配置中存在 | 可选 | 项目代码未直接读取，由运行时框架解释；语义以运行时文档为准 |

补充：

- 请勿把凭据、连接串写入 README 或提交到仓库；`.env` 已被忽略。
- 仓库暂无 `.env.example` 模板（待补充）。
- 两类工具策略不是环境变量，集中声明在 [`agent/tool_config.py`](agent/tool_config.py) 的 `TOOL_POLICY_CONFIG` 与 `TOOL_RISK_POLICY_CONFIG`。
- Skill 根目录当前在 [`agent/graph.py`](agent/graph.py) 中以代码内常量指定，**尚未提供配置项**；迁移到其他环境时需要相应调整，配置化属于待完善项。

## 开发与扩展指南

### 新增 Skill

在 `skills/` 下新建一个子目录，包含 `SKILL.md`，可选包含 `references/` 与 `scripts/`。完整格式规范见 [`skills/README.md`](skills/README.md)。最小示例：

```markdown
---
name: demo-skill
description: "用于演示的最小 Skill。"
---

# 演示 Skill

这里是正文指令。
```

`name` 需全局唯一，`description` 会直接进入 Catalog 供模型判断是否加载。新增后可通过 `refresh_skills` 触发重新扫描，无需重启应用。

### 新增工具级 Middleware

实现 `Before` 或 `After` 协议：提供字符串 `name` 属性，以及 `before(context)` 或 `after(context, result)` 方法，分别返回 `ToolMiddlewareDecision` 与 `ToolMiddlewareResult`。然后在 [`agent/graph.py`](agent/graph.py) 组装 `ToolMiddlewareManager` 时注册（示例中 `risk_registry` 表示按现有组装流程初始化好的风险策略注册表）：

```python
from runtime.middleware.tool.decision import ToolMiddlewareDecision


class AuditMiddleware:
    @property
    def name(self) -> str:
        return "audit"

    def before(self, context) -> ToolMiddlewareDecision:
        return ToolMiddlewareDecision.allow()


manager = ToolMiddlewareManager(
    before_middlewares=[ToolRiskPolicyMiddleware(risk_registry), AuditMiddleware()],
)
```

Manager 按注册顺序执行，遇到非 `ALLOW` 决策立即短路；`After` 链的上一环输出会传给下一环。

### 调整工具策略

在 [`agent/tool_config.py`](agent/tool_config.py) 中维护工具名称与策略的映射。两个注册表在初始化时都会校验「工具与策略完全匹配」，缺失或多余策略会导致启动失败；风险策略注册表在初始化成功后冻结，避免运行期被意外改写。

### 扩展审批存储

[`runtime/approval/store.py`](runtime/approval/store.py) 定义了存储接口协议，实现 `create_if_absent`、`get_by_id`、`get_by_idempotency_key`、`transition_status` 即可替换后端。仓库内已有 Redis 实现和测试用的内存实现。注意该子系统尚未接入主链路。

### 运行测试

```bash
python -m unittest discover -s tests
pytest tests
```

`tests/` 覆盖各模块的单元与端到端行为；测试套件的当前同步状态见[当前开发状态](#当前开发状态)。

## 当前开发状态

以下状态均依据当前仓库源码整理。

| 能力 | 状态 | 说明 |
| --- | --- | --- |
| Skill 发现、注册、加载、卸载、重载与目录刷新 | 已实现 | 含 Frontmatter 解析、注册表原子替换与动态 Catalog |
| Skill 资源读取与脚本执行 | 已实现 | 含路径穿越防护、脚本类型限制、超时与输出长度限制 |
| Context Builder 与不可变上下文快照 | 已实现 | 上下文组织集中在独立模块 |
| 工具执行策略注册与拦截 | 已实现 | 超时、重试、指数退避加随机抖动、异常归一化 |
| 工具级 Middleware 机制 | 已实现 | Before / After 协议、Context / Decision / Result、Manager 调度 |
| 工具风险治理与人工审批 | 已实现 | 风险等级、启用状态、审批中断与恢复、未配置策略拒绝执行 |
| Graph 编排与 Checkpoint 持久化 | 已实现 | 整状态持久化、`thread_id` 隔离、重启恢复、中断恢复 |
| 应用生命周期与连接池管理 | 已实现 | 启动初始化、退出释放 |
| 独立审批记录子系统 | 已实现但未接入主链路 | 模型、存储协议、管理器与 Redis 后端可独立使用 |
| 依赖清单与 `.env.example` | 待补充 | 仓库暂无版本锁定文件与配置模板 |
| Skill 根目录配置化 | 待完善 | 当前为代码内常量 |
| HTTP 路由 / 对外接口 | 待完善 | 当前入口只完成初始化与 Graph 编译 |
| 部分早期测试断言 | 待完善 | 随接口演进尚未全部同步 |
| Graph / Node 级 Middleware | 计划中 | 目录仅为占位，尚未实现 |
| 长期记忆模块 | 计划中 | 与 Checkpoint 的短期工作流状态明确区分 |
| 审批子系统接入主链路与审批界面 | 计划中 | 尚未实现 |
| 权限模块 | 计划中 | 当前为占位文件 |

明确不在当前目标内：多租户、企业级分布式部署。

## 贡献指南

仓库目前**尚未建立完整的贡献流程**，也没有 `CONTRIBUTING.md`。如果你希望参与，建议：

- 先在 issue 中讨论设计动机与影响范围，尤其是涉及模块边界的改动。
- 保持既有职责划分：决策逻辑、运行时能力、基础设施不要相互渗透。
- 新增能力尽量通过既有扩展点实现（Skill、工具级中间件、策略配置），并补充对应测试。
- 不要提交 `.env`、凭据或个人本机路径；新增 Skill 请遵循 [`skills/README.md`](skills/README.md) 的格式规范。
- 对尚未实现的功能请使用「计划中」表述，不要在文档或注释中描述为已实现。

## 许可证

> ⚠️ **待你确认**：仓库当前没有 `LICENSE` 文件，也未声明任何许可证。

请维护者选择合适的开源许可证（例如 MIT、Apache-2.0 或 GPL-3.0），在仓库根目录添加 `LICENSE` 后再对外声明。在此之前，本项目不对使用、修改与分发权限作出任何承诺。
