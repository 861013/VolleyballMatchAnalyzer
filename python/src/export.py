from __future__ import annotations

from pathlib import Path

import pandas as pd
from docx import Document
from docx.shared import Pt


def write_player_markdowns(per_set_df: pd.DataFrame, advanced_df: pd.DataFrame, word_dir: Path) -> None:
    word_dir.mkdir(parents=True, exist_ok=True)
    players = [p for p in per_set_df["player"].dropna().unique() if str(p).strip()]
    for player in players:
        g = per_set_df[per_set_df["player"] == player]
        a = advanced_df[advanced_df["player"] == player] if not advanced_df.empty else pd.DataFrame()
        lines = [f"## {player} 表现汇总", ""]
        if not g.empty:
            lines.append("### 分局基础数据")
            lines.append(g[[c for c in g.columns if c in ["set", "errors", "attempts", "total", "eff", "judgement"]]].to_markdown(index=False))
            lines.append("")
        if not a.empty:
            lines.append("### 高级指标")
            lines.append(a[[c for c in a.columns if c in ["set", "发球质量", "接发质量", "拦网参与度", "二传到位率"]]].to_markdown(index=False))
            lines.append("")
        (word_dir / f"{player}.md").write_text("\n".join(lines), encoding="utf-8")


def export_player_docs(per_set_df: pd.DataFrame, advanced_df: pd.DataFrame, word_dir: Path) -> None:
    # 将每位球员的 Markdown 同步导出为 Word（docx）
    players = [p for p in per_set_df["player"].dropna().unique() if str(p).strip()]
    for player in players:
        md_path = word_dir / f"{player}.md"
        docx_path = word_dir / f"{player}.docx"
        doc = Document()
        doc.styles["Normal"].font.name = "宋体"
        doc.styles["Normal"].font.size = Pt(11)
        # 简单将 Markdown 文本按段落写入（不保留复杂格式）
        for para in md_path.read_text(encoding="utf-8").splitlines():
            doc.add_paragraph(para)
        doc.save(docx_path)

    # 可选：若环境支持 docx2pdf 且系统有 Word，则尝试转 PDF
    try:
        from docx2pdf import convert

        for player in players:
            src = word_dir / f"{player}.docx"
            dst = word_dir / f"{player}.pdf"
            try:
                convert(str(src), str(dst))
            except Exception:
                pass
    except Exception:
        pass


