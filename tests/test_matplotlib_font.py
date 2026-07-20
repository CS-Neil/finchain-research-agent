from types import SimpleNamespace

from src.utils.matplotlib_font import (
    install_seaborn_font_guard,
    rewrite_chart_font_references,
)


def test_rewrite_chart_font_references_replaces_platform_specific_fonts():
    code = """
plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei']
sns.set_style({'font.family': 'KaiTi'})
"""

    rewritten = rewrite_chart_font_references(code, "Arial Unicode MS")

    assert "SimHei" not in rewritten
    assert "KaiTi" not in rewritten
    assert rewritten.count("Arial Unicode MS") == 3


def test_seaborn_font_guard_restores_chinese_font_after_style_reset():
    matplotlib_module = SimpleNamespace(rcParams={})

    def reset_style(*args, **kwargs):
        matplotlib_module.rcParams["font.sans-serif"] = ["Arial"]

    seaborn_module = SimpleNamespace(set_style=reset_style, set_theme=reset_style)
    install_seaborn_font_guard(
        seaborn_module,
        matplotlib_module,
        "Arial Unicode MS",
    )

    seaborn_module.set_style("whitegrid")

    assert matplotlib_module.rcParams["font.family"] == "sans-serif"
    assert matplotlib_module.rcParams["font.sans-serif"] == ["Arial Unicode MS"]
    assert matplotlib_module.rcParams["axes.unicode_minus"] is False
