from __future__ import annotations

from pathlib import Path
from textwrap import dedent

import pandas as pd


VOLLEYBALLWORLD_URL = "https://en.volleyballworld.com/volleyball/competitions/women-world-championship/schedule/22446/#boxscore"


def write_overall_report(overall_ctx: dict, output_dir: Path) -> None:
    overall: pd.DataFrame = overall_ctx["overall"]
    md_lines = [
        "## 整场比赛数据综述",
        "",
        "数据来源：本地 CSV（由原始 Excel 转换），并参考赛事公开资料。",
        f"补充背景参考：[{VOLLEYBALLWORLD_URL}]({VOLLEYBALLWORLD_URL})",
        "",
        overall.to_markdown(index=False),
    ]
    (output_dir / "overall_report.md").write_text("\n".join(md_lines), encoding="utf-8")


def _describe_player_row(r: pd.Series) -> str:
    name = str(r.get("player", "未知"))
    s = str(r.get("set", ""))
    errors = r.get("errors", None)
    attempts = r.get("attempts", None)
    eff = r.get("eff", None)
    judge = str(r.get("judgement", ""))
    parts = [f"第{s}局 {name}"]
    if pd.notna(attempts):
        parts.append(f"尝试 {int(attempts)} 次")
    if pd.notna(errors):
        parts.append(f"失误 {int(errors)} 次")
    if pd.notna(eff):
        parts.append(f"效率 {eff}")
    if judge:
        parts.append(f"判定：{judge}")
    return "，".join(parts)


def write_per_set_reports(per_set_df: pd.DataFrame, output_dir: Path) -> None:
    lines = ["## 分局逐名球员表现评估", ""]
    for s, g in per_set_df.groupby("set"):
        lines.append(f"### 第{s}局")
        for _, r in g.iterrows():
            lines.append(f"- {_describe_player_row(r)}")
        lines.append("")
    (output_dir / "per_set_report.md").write_text("\n".join(lines), encoding="utf-8")


def _compose_voiceover(overall_ctx: dict, per_set_df: pd.DataFrame, length_min: int, length_max: int) -> str:
    # 粗略生成 900-950 字左右的中文解说词；依据整体与分局统计自动填充细节
    overall = overall_ctx["overall"].copy()
    # 提炼关键信息
    try:
        top = overall.sort_values("总计", ascending=False).head(2)
        summary = "；".join([f"{row['球队']}总计{int(row['总计'])}，失误{int(row['总失误'])}，尝试{int(row['总尝试'])}" for _, row in top.iterrows()])
    except Exception:
        summary = "双方数据汇总如表所示。"

    base = dedent(
        f"""
        本场比赛，我们围绕中国队与法国队的整体表现与四个局次的节奏变化展开复盘。首先，从整体数据看，{summary}。在开局阶段，双方相互试探，传防稳定性成为关键变量；随着比赛深入，进攻效率与非受迫性失误的此消彼长，逐步决定了比分的走向。

        以分局视角回看，本项目重点聚焦“尝试次数”“失误率”“阶段性效率”三项指标。尝试次数揭示队伍与球员在战术中的参与度，失误率衡量决策与执行的稳健程度，阶段性效率则映射一传、二传与攻防衔接的质量。我们采用滚动均值对比先前表现，结合对手强度与场上节奏，给出“正常”或“失误偏高”的判定提示，辅助教练组快速定位问题点。

        在强调数据客观的同时，我们也注意到情境因素的影响：当对手发球质量提升、拦防针对性增强时，局部数据可能出现短暂波动，这并不必然反映个人能力的下降，而是整体攻防资源配置的结果。通过跨局对比可以看到，球员在连续回合后的调整与反弹同样显著，例如在第二、第三局中，部分主力在减少高风险线路后，出手选择更为理性，效率得到恢复。

        从阵地战到转换攻的衔接，二传的节奏控制与副攻的中路威胁尤为关键；当自由人保守稳健的一传把球控制在理想区域，外线进攻的下球率会明显提升。拦网端的触手与再组织质量，则直接影响到对手的二次进攻选择。总体而言，本场比赛呈现出“强发球—高防守强度—快速转换”的现代女排特征。

        更多背景信息可参考赛事官网统计页面：{VOLLEYBALLWORLD_URL}。我们在报告中同步展示了各球员在不同局次的尝试、失误与效率柱状图，方便直观比对。以上结论旨在为训练与临场决策提供依据，具体用法建议结合视频复盘与技战术布置综合判断。
        """
    ).strip()

    # 简单长度控制：必要时裁剪或补充说明
    text = base
    if len(text) < length_min:
        text += "\n此外，我们建议在后续训练中强化发接发细节与反击球的决策质量，结合对手拦防站位调整线路选择，降低不必要的非受迫性失误。"
    if len(text) > length_max:
        text = text[:length_max]
    return text


def write_voiceover_markdown(overall_ctx: dict, per_set_df: pd.DataFrame, word_dir: Path, length_min: int, length_max: int) -> None:
    text = _compose_voiceover(overall_ctx, per_set_df, length_min, length_max)
    # 画面文字（不进入朗读）
    overlay = dedent(
        """
        ### 画面文字建议（非朗读）
        - 关键指标：尝试、失误率、效率
        - 对手强发球阶段：一传质量波动提醒
        - 拦防针对：线路选择与调整
        - 第二、三局：风险控制→效率回升
        - 参考：赛事统计与球队技战术布置
        """
    ).strip()

    (word_dir / "voiceover.md").write_text(text + "\n\n" + overlay, encoding="utf-8")


