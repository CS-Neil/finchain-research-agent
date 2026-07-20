# FinSight × FinChain 新功能实现说明

本文档记录当前分支相对原始 FinSight 仓库新增和补齐的功能，重点面向“金融 AI 行业研究智能体”项目展示、后续开发和面试讲解。

当前增强分为两条主线：

1. 补齐公司研究与行业研究在 Web 端的配置和执行链路。
2. 增加可追溯、可比较、可评测的 FinChain 行业研究证据层。

> 本项目用于研究和工程演示，样例数据不代表真实投资结论，也不构成投资建议。

## 1. 功能总览

| 模块 | 当前实现 |
|---|---|
| Web 研究类型 | 支持“公司研究 / 行业研究”切换 |
| 行业任务生成 | 行业类型自动加载行业专用采集与分析提示词 |
| 证据存储 | 使用 SQLite 保存来源、原文、发布时间、抓取时间和置信度 |
| 指标抽取 | 使用 YAML Schema 定义指标、别名和合法单位 |
| 产业链关系 | 保存带证据引用的主体—关系—客体三元组 |
| 研究快照 | 固化某一时点纳入研究的证据、指标和关系集合 |
| 周期变化 | 比较两期快照，输出新增证据、指标变化和关系变化 |
| 产业链图谱 | 支持上下游查询、最短路径、中心度、Mermaid/JSON 导出 |
| 质量评测 | 计算指标与关系抽取的 Precision、Recall、F1 和引用完整率 |
| FinSight 集成 | 可将现有 Memory 中的采集结果自动同步到 FinChain 证据库 |

## 2. 系统架构

```mermaid
flowchart LR
    A[Web 界面 / CLI 配置] --> B{研究类型}
    B -->|financial_company| C[公司研究提示词与模板]
    B -->|financial_industry| D[行业研究提示词与模板]
    C --> E[Data Collector / Analyzer / Report Generator]
    D --> E
    E --> F[FinSight Memory]
    F -->|可选自动同步| G[FinChain Evidence Store]
    G --> H[Schema 指标抽取]
    G --> I[产业链关系图谱]
    G --> J[研究快照与周期 Diff]
    H --> K[质量评测]
    I --> K
```

原有 FinSight 多智能体负责搜索、采集、分析和成文；FinChain 不替换原流程，而是在其下方增加证据持久化、结构化抽取、版本比较和评测能力。

## 3. Web 公司/行业研究类型

### 3.1 页面行为

系统配置页新增“研究类型”选择：

| 研究类型 | 内部值 | 股票代码 | 报告模板 | 大纲模板 |
|---|---|---|---|---|
| 公司研究 | `financial_company` | 必填 | `src/template/report_template.docx` | `src/template/company_outline.md` |
| 行业研究 | `financial_industry` | 可选 | `src/template/report_template_yulan.docx` | `src/template/industry_outline_zh.md` |

具体行为：

- 切换研究类型时自动更新默认模板路径。
- 用户已经填写自定义模板路径时，不会被类型切换强制覆盖。
- 行业研究将“目标公司”改为“目标行业/研究主题”。
- 行业模式取消股票代码必填校验。
- 已保存配置列表展示公司/行业类型标签。
- 中英文界面均已补充相应文案。

### 3.2 后端配置与执行

后端 `SystemConfig` 新增：

```python
target_type: Literal["financial_company", "financial_industry"] = "financial_company"
stock_code: str = ""
```

执行时会将 `target_type` 传入 FinSight `Config`，由不同 Agent 加载对应提示词。仅公司研究且股票代码非空时，研究目标才会拼接 ticker；行业研究不会出现空的 `(ticker: )`。

旧版保存配置未包含 `target_type` 时，默认按公司研究加载，保证向后兼容。

主要实现文件：

- `demo/frontend/src/pages/ConfigPage.jsx`
- `demo/frontend/src/i18n/translations.js`
- `demo/backend/app.py`

## 4. 行业研究任务自动生成

原仓库已经包含行业研究提示词，但存在两个接线问题：

1. `financial_industry` 被统一路由到通用 `financial` 提示词。
2. 行业采集提示词名为 `generate_industry_collect_task`，而代码调用的是 `generate_collect_task`。

当前实现统一了路由和键名：

| `target_type` | Memory 加载的提示词类型 |
|---|---|
| `financial_industry` | `financial_industry` |
| `industry` | `financial_industry`，兼容旧配置 |
| `financial_company` | `financial` |
| 其他非金融类型 | `general` |

行业任务提示词覆盖：

- 市场规模、TAM/SAM/SOM、历史增速和未来 CAGR。
- 上游、中游、下游产业链结构。
- 市场份额、CR3/CR5、主要参与者和竞争象限。
- 政策监管、行业标准和合规约束。
- 技术趋势、商业模式、进入壁垒和替代风险。
- 一级市场融资、并购和资本投入。
- 未来 3—5 年趋势、催化剂和风险。

所有调用以下方法的流程现在都会获得行业专用任务：

```python
await memory.generate_collect_tasks(...)
await memory.generate_analyze_tasks(...)
```

主要实现文件：

- `src/memory/variable_memory.py`
- `src/memory/prompts/financial_industry_prompts.yaml`
- `tests/test_industry_prompt_routing.py`

## 5. FinChain 可追溯证据层

### 5.1 核心数据模型

FinChain 定义四类不可变领域对象：

- `EvidenceRecord`：来源标题、URL、原文片段、实体、来源类型、发布时间、抓取时间、置信度。
- `MetricObservation`：实体、指标、数值、单位、期间、置信度及对应 `evidence_id`。
- `IndustryRelation`：主体、关系、客体、有效时间、置信度及对应 `evidence_id`。
- `ResearchSnapshot`：某一研究时点采用的证据、指标和关系 ID 集合。

证据、指标和关系使用内容哈希生成稳定 ID，重复导入相同内容不会产生随机的新标识。指标和关系必须携带 `evidence_id`，从结构化结论可以回到原始证据。

### 5.2 SQLite 存储

`EvidenceStore` 自动初始化以下数据表：

- `evidence`
- `metrics`
- `relations`
- `snapshots`
- `snapshot_items`

数据库启用外键约束和 WAL 模式，并为实体、发布时间、指标键及关系节点建立索引。该实现不依赖独立数据库服务，适合本地项目演示和单机研究工作流。

### 5.3 FinSight Memory 自动同步

在配置中启用 FinChain：

```yaml
finchain:
  enabled: true
  db_path: "finchain.db"
  metric_schema: "configs/finchain_ai_compute.yaml"
  entity: "AI算力产业链"
  metric_entity: null
  extract_metrics: true
```

启用后，FinSight 调用 `Memory.add_data()` 保存搜索结果、网页内容或结构化工具结果时，会额外通过 `FinSightMemoryAdapter` 写入证据库。

该功能默认关闭；关闭时不改变原 FinSight Memory 行为。同步失败只记录警告，不中断原有报告生成流程。

## 6. Schema 驱动的指标抽取

指标 Schema 使用 YAML 定义：

```yaml
metrics:
  - name: capex
    aliases: [资本开支, 资本性支出, CAPEX, capital expenditure]
    allowed_units: [亿元, 万元, 亿美元, 百万美元, 万美元, 元]
    description: 资本开支
```

当前 AI 算力产业链样例覆盖：

- 营业收入
- AI 收入占比
- 资本开支
- 在手订单
- 产能与产能利用率
- 客户集中度
- 毛利率
- 产品价格/ASP

`MetricExtractor` 提供确定性抽取基线，并可校验 LLM 返回的结构化候选，包括指标名称、实体别名、数值、单位、期间和置信度。

样例 Schema：`configs/finchain_ai_compute.yaml`。

## 7. 产业链图谱

产业链关系采用有向三元组表示：

```text
公司A —供应→ GPU —应用于→ AI服务器
```

`IndustryGraph` 当前支持：

- 查询直接下游节点 `successors()`。
- 查询直接上游节点 `predecessors()`。
- 查询实体之间的最短路径 `shortest_path()`。
- 计算节点度中心性 `degree_centrality()`。
- 导出 Mermaid 或 JSON。

每条关系保留 `evidence_id`，图谱中的边能够追溯至支撑它的公告、网页或工具结果。

## 8. 研究快照与周期变化

快照不会复制整份数据，而是记录当期纳入研究的稳定 ID 集合。后续数据库增加新内容不会改变历史快照。

两期快照比较可以识别：

- 新增或移除的证据。
- 新增或移除的指标。
- 同一实体、指标、期间和单位下的数值变化。
- 新增或失效的产业链关系。

Diff 可以输出 Markdown 研究变化摘要，适合作为周报或观点更新记录。

## 9. 质量评测

`FinChainEvaluator` 支持：

- 指标抽取 Precision、Recall、F1。
- 产业链关系抽取 Precision、Recall、F1。
- 引用完整率：证据是否同时具有 URL 和原文片段。
- 参与评测的证据数量。

该评测层用于将“生成了一份报告”升级为“可以量化研究数据质量和引用质量”。

## 10. 快速运行

### 10.1 启动 Web 界面

在项目根目录启动后端：

```bash
.venv/bin/python demo/backend/app.py
```

在另一个终端启动前端：

```bash
cd demo/frontend
npm run dev -- --host 0.0.0.0
```

默认地址：

- Web：http://localhost:3000
- API：http://localhost:8000
- API 文档：http://localhost:8000/docs

进入“系统配置”，选择“行业研究”，填写研究主题和模型配置即可。Serper、Bocha 等搜索服务的密钥仍需通过 `.env` 配置。

### 10.2 使用行业研究示例配置

仓库提供 `my_config_finchain_ai_compute.yaml`，其中包含 AI 算力产业链研究主题、采集任务、分析任务和 FinChain 配置。

`run_report.py` 当前固定读取项目根目录的 `my_config.yaml`。使用示例时，请先将示例内容合并或另存为 `my_config.yaml`，再运行：

```bash
python run_report.py
```

如果需要生成全新的自动任务，应使用新的 `output_dir`，避免恢复模式复用之前保存在 Memory 中的任务。

### 10.3 使用 FinChain CLI

初始化证据库：

```bash
python -m src.finchain.cli --db outputs/finchain.db init
```

导入合成样例：

```bash
python -m src.finchain.cli \
  --db outputs/finchain.db \
  --schema configs/finchain_ai_compute.yaml \
  ingest examples/finchain/sample_evidence.jsonl
```

创建快照：

```bash
python -m src.finchain.cli --db outputs/finchain.db snapshot "2026-W30"
```

比较两期快照：

```bash
python -m src.finchain.cli \
  --db outputs/finchain.db \
  diff <previous_snapshot_id> <current_snapshot_id>
```

导出产业链图谱：

```bash
python -m src.finchain.cli \
  --db outputs/finchain.db \
  graph --format mermaid
```

如果已经以 editable 方式安装项目，也可以使用 `finchain` 命令代替 `python -m src.finchain.cli`。

## 11. 测试与验收

运行当前新增功能测试：

```bash
.venv/bin/pytest -q tests/finchain tests/test_industry_prompt_routing.py
```

当前覆盖：

- 数据模型校验和稳定 ID。
- SQLite 存储、查询和快照。
- Schema 指标抽取与候选验证。
- 快照差异和 Markdown 输出。
- 产业链图查询和 Mermaid 导出。
- 指标/关系/引用质量评测。
- 公司与行业 Memory 提示词路由。
- 行业采集与分析提示词格式化。

当前结果：`11 passed`。

前端生产构建命令：

```bash
cd demo/frontend
npm run build
```

## 12. 关键文件索引

```text
demo/backend/app.py                              Web 后端配置与执行路由
demo/frontend/src/pages/ConfigPage.jsx          公司/行业配置界面
demo/frontend/src/i18n/translations.js          中英文文案

src/memory/variable_memory.py                   行业提示词路由与证据自动同步
src/memory/prompts/financial_industry_prompts.yaml
                                                   行业任务生成提示词
src/agents/report_generator/prompts/financial_industry_prompts.yaml
                                                   行业报告生成提示词
src/template/industry_outline_zh.md              行业研究大纲

src/finchain/models.py                           领域模型与稳定 ID
src/finchain/store.py                            SQLite 证据存储
src/finchain/extractor.py                        Schema 指标抽取
src/finchain/graph.py                            产业链图谱
src/finchain/diff.py                             快照变化比较
src/finchain/evaluation.py                       质量评测
src/finchain/workflow.py                         FinSight/FinChain 集成层
src/finchain/cli.py                              命令行入口

configs/finchain_ai_compute.yaml                 AI 算力指标 Schema
my_config_finchain_ai_compute.yaml               行业研究示例配置
examples/finchain/sample_evidence.jsonl          合成证据样例
tests/finchain/                                  FinChain 单元测试
tests/test_industry_prompt_routing.py            行业路由回归测试
```

## 13. 当前边界与下一步

当前已经实现底层行业任务自动生成，但 Web“任务配置”页仍以手动录入和保存任务为主，尚未提供“调用 LLM 自动生成任务”的按钮。

其他边界：

- 行业结构化数据工具目前偏宏观指标，细分市场份额、融资和公司图谱仍主要依赖网络搜索。
- FinSight 自动同步负责把采集结果转成证据；复杂产业链关系仍需要通过结构化 bundle 或后续关系抽取 Agent 写入。
- 评测框架已经具备，但真实项目仍需建设人工标注的 gold dataset。
- 完整报告运行依赖有效的 LLM、Embedding、VLM 和搜索 API 密钥。

建议后续依次实现：

1. Web 一键生成行业采集任务和分析任务。
2. 证据引用浏览器：从报告结论跳转至原文片段。
3. 周报 Dashboard：展示指标变化、关系变化和观点变化。
4. 面向 AI 算力产业链扩展公司别名、指标 Schema 和关系抽取规则。
