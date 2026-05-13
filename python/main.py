from pathlib import Path

from src.load_data import load_all_csv
from src.analyze import analyze_match_overall, analyze_per_set, compute_advanced_metrics
from src.visualize import visualize_player_metrics
from src.report import (
    write_overall_report,
    write_per_set_reports,
    write_voiceover_markdown,
)
from src.export import write_player_markdowns, export_player_docs


def ensure_dirs(base: Path) -> dict[str, Path]:
    output_dir = base / ".." / "output"
    pictures_dir = output_dir / "picture"
    word_dir = base / ".." / "word"
    output_dir.mkdir(parents=True, exist_ok=True)
    pictures_dir.mkdir(parents=True, exist_ok=True)
    word_dir.mkdir(parents=True, exist_ok=True)
    return {"output": output_dir.resolve(), "pictures": pictures_dir.resolve(), "word": word_dir.resolve()}


def main() -> None:
    base = Path(__file__).parent
    dirs = ensure_dirs(base)

    data_dir = base / ".." / "data"
    data = load_all_csv(data_dir)

    overall = analyze_match_overall(data)
    per_set = analyze_per_set(data)
    advanced = compute_advanced_metrics(data)

    # 可视化：为每名球员输出若干关键指标图片
    visualize_player_metrics(per_set, dirs["pictures"])

    # 报告
    write_overall_report(overall, dirs["output"])  # 整场
    write_per_set_reports(per_set, dirs["output"])  # 分局
    write_player_markdowns(per_set, advanced, dirs["word"])  # 按球员
    export_player_docs(per_set, advanced, dirs["word"])  # 导出 Word/PDF
    write_voiceover_markdown(overall, per_set, dirs["word"], length_min=900, length_max=950)

    print("分析完成。请查看 output/ 与 word/ 目录。")


if __name__ == "__main__":
    main()


