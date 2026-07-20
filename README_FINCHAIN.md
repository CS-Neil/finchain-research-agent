# FinChain Research Agent MVP

FinChain 是在 FinSight 上增加的一组可独立测试的行业研究能力，目标是让研究结论具有可追溯证据、时间版本和可量化评测。

当前实现包括：

- SQLite point-in-time 证据库：保存来源、原文片段、发布时间、抓取时间和置信度。
- Schema 驱动的指标抽取：提供确定性基线，并验证 LLM 返回的结构化候选。
- 研究快照与变化追踪：比较两期证据、指标和产业链关系，生成 Markdown 周报。
- 产业链图谱：查询上下游、最短路径、中心度，并导出 Mermaid 或 JSON。
- 评测框架：计算指标和关系抽取的 Precision、Recall、F1，以及引用完整率。
- FinSight Memory 适配器：将现有 `Memory.data` 中的搜索、网页和工具结果写入证据库。

## 快速开始

初始化数据库：

```bash
python -m src.finchain.cli --db outputs/finchain.db init
```

导入附带的合成样例：

```bash
python -m src.finchain.cli \
  --db outputs/finchain.db \
  --schema configs/finchain_ai_compute.yaml \
  ingest examples/finchain/sample_evidence.jsonl
```

创建研究快照：

```bash
python -m src.finchain.cli --db outputs/finchain.db snapshot "2026-W30"
```

新增一周数据后创建第二个快照，并用命令输出周度变化：

```bash
python -m src.finchain.cli --db outputs/finchain.db diff <上期snapshot_id> <本期snapshot_id>
```

导出产业链图：

```bash
python -m src.finchain.cli --db outputs/finchain.db graph --format mermaid
```

## 接入现有 FinSight 流程

在 FinSight 采集完成后，把 Memory 中的结果同步到证据库：

```python
from src.finchain import EvidenceStore, FinSightMemoryAdapter

store = EvidenceStore("outputs/finchain.db")
adapter = FinSightMemoryAdapter(store)
records = adapter.ingest(memory, entity="英伟达")
```

也可以直接使用 `my_config_finchain_ai_compute.yaml` 运行 FinSight。该配置会启用 `Memory.add_data` 的自动同步，每个搜索结果、网页原文和结构化工具结果都会写入当前研究输出目录下的 `finchain.db`。

对于 LLM 抽取出的指标和关系，使用 workspace 验证后写入：

```python
from src.finchain import FinChainWorkspace, MetricSchema

schema = MetricSchema.from_yaml("configs/finchain_ai_compute.yaml")
workspace = FinChainWorkspace("outputs/finchain.db", schema=schema)

workspace.ingest_structured_bundle({
    "evidence": {
        "title": "公告标题",
        "url": "https://example.com/filing",
        "excerpt": "公告中的原文片段",
        "entity": "公司名",
    },
    "metrics": [{
        "entity": "公司名",
        "metric_name": "capex",
        "value": 100,
        "unit": "亿元",
        "period": "2025年",
        "confidence": 0.9,
    }],
    "relations": [{
        "subject": "公司名",
        "predicate": "供应",
        "object": "产品名",
        "confidence": 0.9,
    }],
})
```

## 数据设计

证据、指标和关系均使用内容哈希生成稳定 ID。指标和产业链关系必须带 `evidence_id`，从而可以回到原始来源。快照只记录当期纳入研究的 ID 集合，因此不会因后续更新数据库而改变。

生产使用时建议：

- `published_at` 保存来源公开时间，`observed_at` 保存系统抓取时间。
- 不确定的信息降低 `confidence`，不要直接删除。
- 同一指标保留多来源观测，周报比较时选择发布时间最新的观测。
- 样例数据仅用于演示，不代表真实公司数据或投资建议。
