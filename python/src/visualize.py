from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns


def visualize_player_metrics(per_set_df: pd.DataFrame, pictures_dir: Path) -> None:
    sns.set(style="whitegrid")
    # 配置中文字体，优先微软雅黑/黑体
    try:
        plt.rcParams["font.family"] = ["Microsoft YaHei", "SimHei", "Arial Unicode MS", "DejaVu Sans"]
        plt.rcParams["axes.unicode_minus"] = False
    except Exception:
        pass
    pictures_dir.mkdir(parents=True, exist_ok=True)

    metrics = [
        ("errors", "失误"),
        ("attempts", "尝试"),
        ("total", "总计"),
        ("eff", "效率"),
    ]

    if "player" not in per_set_df.columns:
        print("[viz] 未找到列: player; 可视化跳过。现有列:" , list(per_set_df.columns))
        return
    # 先做聚合：按 (player,set) 汇总求和/均值，避免同一球员在多表重复导致 NaN
    num_cols = [c for c in ["errors", "attempts", "total", "eff"] if c in per_set_df.columns]
    df_num = per_set_df.copy()
    for c in num_cols:
        df_num[c] = pd.to_numeric(df_num[c], errors="coerce")
    agg = df_num.groupby(["player", "set"], dropna=False).agg({
        "errors": "sum",
        "attempts": "sum",
        "total": "sum",
        "eff": "mean",
    }).reset_index()

    players = [p for p in agg["player"].dropna().unique() if str(p).strip()]
    print(f"[viz] 将为 {len(players)} 名球员生成图片")
    for player in players:
        pdf = agg[agg["player"] == player].copy()
        if pdf.empty:
            continue
        # x 轴：set
        x = pdf.get("set", pd.Series(["" for _ in range(len(pdf))]))
        for col, zh in metrics:
            if col not in pdf.columns:
                continue
            y = pd.to_numeric(pdf[col], errors="coerce")
            if y.notna().sum() == 0:
                continue
            fig, ax = plt.subplots(figsize=(6, 4), dpi=150)
            sns.barplot(x=x, y=y, ax=ax, color="#1f77b4")
            ax.set_title(f"{player} - {zh}")
            ax.set_xlabel("局次")
            ax.set_ylabel(zh)
            # 若值过小，设置更合适的 y 轴范围
            try:
                ymin, ymax = float(y.min()), float(y.max())
                if ymax - ymin < 0.5:
                    ax.set_ylim(0, max(1.0, ymax * 1.2 + 1))
            except Exception:
                pass
            plt.tight_layout()
            safe_name = str(player).replace("/", "_").replace("\\", "_")
            out_path = pictures_dir / f"{safe_name}_{zh}.jpg"
            fig.savefig(out_path, format="jpg")
            plt.close(fig)


