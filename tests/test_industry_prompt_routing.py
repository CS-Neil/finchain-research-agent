from types import SimpleNamespace

import pytest

from src.memory import Memory


@pytest.mark.parametrize("target_type", ["financial_industry", "industry"])
def test_industry_target_uses_industry_memory_prompts(tmp_path, target_type):
    config = SimpleNamespace(
        working_dir=str(tmp_path),
        config={"target_type": target_type},
    )

    memory = Memory(config=config)

    assert memory.prompt_loader.report_type == "financial_industry"
    collect_prompt = memory.prompt_loader.get_prompt(
        "generate_collect_task",
        query="AI 算力产业链",
        existing_tasks="None",
        max_num=5,
    )
    analysis_prompt = memory.prompt_loader.get_prompt(
        "generate_task",
        query="AI 算力产业链",
        existing_tasks="None",
        max_num=5,
    )

    assert "Industry Research Data Planner" in collect_prompt
    assert "AI 算力产业链" in collect_prompt
    assert "Industry Research Specialist" in analysis_prompt
    assert "AI 算力产业链" in analysis_prompt


def test_company_target_keeps_financial_memory_prompts(tmp_path):
    config = SimpleNamespace(
        working_dir=str(tmp_path),
        config={"target_type": "financial_company"},
    )

    memory = Memory(config=config)

    assert memory.prompt_loader.report_type == "financial"
    assert memory.prompt_loader.get_prompt("generate_collect_task")
