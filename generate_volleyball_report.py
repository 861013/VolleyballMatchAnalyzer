import argparse
import math
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt


def find_translated_csvs(xlsx_path: Path) -> List[Path]:
    data_dir = xlsx_path.parent / "data"
    if not data_dir.exists():
        return []
    files = [p for p in data_dir.glob(f"{xlsx_path.stem}_*_翻译.csv")]  # 多sheet
    # 若不存在按通配符再回退扫描全部翻译产物
    if not files:
        files = [p for p in data_dir.glob("*_翻译.csv")] 
    return sorted(files)


def load_concat_csv(csv_paths: List[Path]) -> pd.DataFrame:
    frames: List[pd.DataFrame] = []
    for p in csv_paths:
        try:
            df = pd.read_csv(p, encoding="utf-8-sig")
            df["__来源文件__"] = p.name
            frames.append(df)
        except Exception:
            continue
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def normalize_columns(df: pd.DataFrame, default_team: Optional[str] = None) -> pd.DataFrame:
    if df.empty:
        return df

    # 去空白与统一小写用于匹配（保留原列另存一份）
    original_to_norm: Dict[str, str] = {}
    for c in df.columns:
        norm = str(c).strip().lower().replace(" ", "")
        norm = norm.replace("%", "％")  # 全角百分号以避免误删
        original_to_norm[c] = norm

    df_norm = df.copy()
    df_norm.columns = [original_to_norm[c] for c in df.columns]

    # 关键字段的可能命名集合（中文翻译后常见形式）
    candidates = {
        "set_no": ["局", "set", "set局"],
        "team": ["球队", "队伍", "team", "球队/对手", "对手", "主队", "客队"],
        "player": ["球员姓名", "球员", "姓名", "球员name", "playername"],
        "category": ["类别", "统计类别", "分类"],
    }

    # 尝试/失误/效率：尽可能穷举翻译后列名
    attempt_like = [
        "尝试", "出手", "进攻尝试", "发球尝试", "拦网尝试", "一传尝试", "接发尝试",
        "attempt", "attempts", "ta", "出手(ta)"
    ]
    error_like = [
        "失误", "进攻失误", "发球失误", "一传失误", "re", "se", "e", "失误(e)"
    ]
    eff_like = [
        "效率", "效率％", "效率％(h%)", "h%", "效率(h%)", "效率 %", "h％"
    ]

    # 建立映射：找到最匹配的列
    def match_one(possible: List[str]) -> Optional[str]:
        for key in possible:
            k = key.strip().lower().replace(" ", "")
            k = k.replace("%", "％")
            for col in df_norm.columns:
                if k in col:
                    return col
        return None

    col_set = match_one(candidates["set_no"]) or "局"
    col_team = match_one(candidates["team"]) or "球队"
    col_player = match_one(candidates["player"]) or "球员姓名"

    # 可能存在多个 attempts/errors/eff 列，合并求总/择优
    attempt_cols = [c for c in df_norm.columns if any(k in c for k in [s.strip().lower().replace(" ", "").replace("%", "％") for s in attempt_like])]
    error_cols = [c for c in df_norm.columns if any(k in c for k in [s.strip().lower().replace(" ", "").replace("%", "％") for s in error_like])]
    eff_cols = [c for c in df_norm.columns if any(k in c for k in [s.strip().lower().replace(" ", "").replace("%", "％") for s in eff_like])]

    # 数值化
    def to_num(s):
        if pd.isna(s):
            return np.nan
        t = str(s).strip().replace("％", "%")
        # 百分比
        if t.endswith("%"):
            try:
                return float(t[:-1]) / 100.0
            except Exception:
                return np.nan
        try:
            return float(t)
        except Exception:
            return np.nan

    # 创建标准列
    out = pd.DataFrame({})
    for c in [col_set, col_team, col_player]:
        if c in df_norm.columns:
            out[c] = df_norm[c]
        else:
            out[c] = np.nan

    # 合并尝试/失误
    out["__尝试__"] = 0.0
    for c in attempt_cols:
        out["__尝试__"] = out["__尝试__"] + df_norm[c].map(to_num)

    out["__失误__"] = 0.0
    for c in error_cols:
        out["__失误__"] = out["__失误__"] + df_norm[c].map(to_num)

    # 效率：若多列，取非空列的均值；若没有，后续用得分/出手近似（若存在）
    eff_vals = []
    for c in eff_cols:
        eff_vals.append(df_norm[c].map(to_num))
    if eff_vals:
        eff_stack = pd.concat(eff_vals, axis=1)
        out["__效率__"] = eff_stack.mean(axis=1, skipna=True)
    else:
        out["__效率__"] = np.nan

    # 统一列名
    out = out.rename(columns={
        col_set: "局",
        col_team: "球队",
        col_player: "球员",
    })

    # 局序号转为数值序
    def to_set_no(x):
        if pd.isna(x):
            return np.nan
        s = str(x).strip()
        for token in ["第", "局", "set", "SET", "Set"]:
            s = s.replace(token, "")
        try:
            return int(float(s))
        except Exception:
            return np.nan

    out["局"] = out["局"].map(to_set_no)

    # 若缺失球队信息且提供了默认球队，则填充
    if "球队" in out.columns and (out["球队"].isna().all() or (out["球队"].astype(str).str.strip()=="").all()):
        if default_team:
            out["球队"] = default_team

    return out


def compute_metrics(df: pd.DataFrame, team_cn: str) -> Tuple[pd.DataFrame, pd.DataFrame]:
    # 仅保留有效行
    df2 = df.copy()
    df2 = df2[pd.notna(df2["局"]) & (df2["局"] > 0)]
    # 过滤比赛双方之外的噪音（若有）
    if "球队" in df2.columns and team_cn:
        # 保留包含中国或法国/对手字样的记录，若列较脏则尽量包含 team_cn
        mask = df2["球队"].astype(str).str.contains(team_cn, na=False)
        df2 = df2[mask | (~mask)]  # 若标注不全也不强删

    # 缺失尝试/失误用0填充，效率保留NaN
    df2["__尝试__"] = df2["__尝试__"].fillna(0)
    df2["__失误__"] = df2["__失误__"].fillna(0)

    # 球队-分局汇总
    team_set = (
        df2.groupby(["球队", "局"], dropna=False)[["__尝试__", "__失误__", "__效率__"]]
        .sum(numeric_only=True)
        .reset_index()
    )
    # 效率若为总和，改为均值更合理
    eff_avg = (
        df2.groupby(["球队", "局"], dropna=False)["__效率__"].mean().reset_index(name="__效率__均值")
    )
    team_set = team_set.drop(columns=["__效率__"]).merge(eff_avg, on=["球队", "局"], how="left")
    team_set = team_set.rename(columns={"__效率__均值": "效率"})
    # 失误率
    team_set["失误率"] = np.where(team_set["__尝试__"] > 0, team_set["__失误__"] / team_set["__尝试__"], np.nan)
    team_set = team_set.rename(columns={"__尝试__": "尝试", "__失误__": "失误"})

    # 球员-分局汇总
    player_set = (
        df2.groupby(["球队", "球员", "局"], dropna=False)[["__尝试__", "__失误__", "__效率__"]]
        .sum(numeric_only=True)
        .reset_index()
    )
    eff_avg_p = (
        df2.groupby(["球队", "球员", "局"], dropna=False)["__效率__"].mean().reset_index(name="__效率__均值")
    )
    player_set = player_set.drop(columns=["__效率__"]).merge(eff_avg_p, on=["球队", "球员", "局"], how="left")
    player_set = player_set.rename(columns={"__效率__均值": "效率"})
    player_set["失误率"] = np.where(player_set["__尝试__"] > 0, player_set["__失误__"] / player_set["__尝试__"], np.nan)
    player_set = player_set.rename(columns={"__尝试__": "尝试", "__失误__": "失误"})

    return team_set, player_set


def add_rolling_flags(df: pd.DataFrame, group_cols: List[str], value_col: str, window: int = 3, rel_tol: float = 0.2) -> pd.DataFrame:
    d = df.copy()
    d = d.sort_values(group_cols + ["局"])  # 按局序
    # 仅用先前历史（shift）
    d["roll_mean"] = (
        d.groupby(group_cols)[value_col]
        .apply(lambda s: s.shift(1).rolling(window=window, min_periods=1).mean())
        .reset_index(level=group_cols, drop=True)
    )
    def judge(cur, mean):
        if pd.isna(cur) or pd.isna(mean):
            return "正常"
        # 相对阈值：当前 > 均值*(1+rel_tol) 判为偏高
        return "失误偏高" if cur > mean * (1.0 + rel_tol) else "正常"

    d["判定"] = [judge(c, m) for c, m in zip(d[value_col], d["roll_mean"])]
    return d


def ensure_dirs(report_dir: Path) -> Tuple[Path, Path]:
    figs = report_dir / "figs"
    report_dir.mkdir(parents=True, exist_ok=True)
    figs.mkdir(parents=True, exist_ok=True)
    return report_dir, figs


def plot_team_bars(team_set: pd.DataFrame, report_dir: Path, figs_dir: Path) -> List[str]:
    saved: List[str] = []
    if team_set.empty:
        return saved
    # 准备数据
    data = team_set.sort_values(["局", "球队"])  
    sets = sorted(data["局"].dropna().unique())
    teams = list(data["球队"].dropna().unique())
    # 三类图：尝试、失误、效率
    metrics = [
        ("尝试", "team_attempts_by_set.png", "每局尝试"),
        ("失误", "team_errors_by_set.png", "每局失误"),
        ("效率", "team_efficiency_by_set.png", "每局效率(%)"),
    ]
    for col, fname, title in metrics:
        fig, ax = plt.subplots(figsize=(10, 4))
        width = 0.8 / max(1, len(teams))
        x = np.arange(len(sets))
        for i, t in enumerate(teams):
            sub = data[data["球队"] == t]
            y = []
            for s in sets:
                v = sub[sub["局"] == s][col]
                if v.empty:
                    y.append(np.nan)
                else:
                    val = v.values[0]
                    if col == "效率" and pd.notna(val):
                        val = val * 100.0
                    y.append(val)
            ax.bar(x + (i - (len(teams)-1)/2) * width, y, width=width, label=str(t))
        ax.set_title(title)
        ax.set_xticks(x)
        ax.set_xticklabels([str(int(s)) for s in sets])
        ax.grid(axis="y", linestyle=":", alpha=0.4)
        ax.legend()
        plt.tight_layout()
        out_path = figs_dir / fname
        try:
            fig.savefig(out_path, dpi=150)
            saved.append(str(out_path.relative_to(report_dir)))
        finally:
            plt.close(fig)
    return saved


def plot_team_combo(team_set: pd.DataFrame, report_dir: Path, figs_dir: Path) -> List[str]:
    saved: List[str] = []
    if team_set.empty:
        return saved
    sets = sorted(team_set["局"].dropna().unique())
    for team, sub in team_set.groupby("球队"):
        sub = sub.sort_values("局")
        x = np.arange(len(sets))
        attempts = [float(sub[sub["局"] == s]["尝试"].values[0]) if not sub[sub["局"] == s].empty else np.nan for s in sets]
        errors = [float(sub[sub["局"] == s]["失误"].values[0]) if not sub[sub["局"] == s].empty else np.nan for s in sets]
        eff = [float(sub[sub["局"] == s]["效率"].values[0]) * 100.0 if (not sub[sub["局"] == s].empty and pd.notna(sub[sub["局"] == s]["效率"].values[0])) else np.nan for s in sets]

        fig, ax1 = plt.subplots(figsize=(10, 4))
        width = 0.35
        ax2 = ax1.twinx()

        ax1.bar(x - width/2, attempts, width=width, color="#4C78A8", label="尝试")
        ax1.bar(x + width/2, errors, width=width, color="#F58518", label="失误")
        ax2.plot(x, eff, color="#54A24B", marker="o", linewidth=2, label="效率(%)")

        ax1.set_xlabel("局")
        ax1.set_ylabel("次数")
        ax2.set_ylabel("效率(%)")
        ax1.set_xticks(x)
        ax1.set_xticklabels([str(int(s)) for s in sets])
        ax1.set_title(f"{team} 分局尝试/失误 vs 效率(%)")
        ax1.grid(axis="y", linestyle=":", alpha=0.4)

        # 合并图例
        h1, l1 = ax1.get_legend_handles_labels()
        h2, l2 = ax2.get_legend_handles_labels()
        ax1.legend(h1 + h2, l1 + l2, loc="upper left")

        plt.tight_layout()
        safe_team = str(team).replace("/", "_")
        out_path = figs_dir / f"team_combo_{safe_team}.png"
        try:
            fig.savefig(out_path, dpi=150)
            saved.append(str(out_path.relative_to(report_dir)))
        finally:
            plt.close(fig)
    return saved


def plot_summary_combo(
    team_set: pd.DataFrame,
    team_order: Optional[List[str]],
    report_dir: Path,
    figs_dir: Path,
) -> Optional[str]:
    if team_set.empty:
        return None
    data = team_set.sort_values(["局", "球队"])  
    sets = sorted(data["局"].dropna().unique())
    teams = team_order or list(data["球队"].dropna().unique())
    if len(teams) < 2:
        return None

    # 准备矩阵
    attempts_a, attempts_b = [], []
    errors_a, errors_b = [], []
    eff_a, eff_b = [], []

    def get_val(sub, s, col):
        v = sub[sub["局"] == s][col]
        if v.empty:
            return np.nan
        val = v.values[0]
        if col == "效率" and pd.notna(val):
            val = val * 100.0
        return float(val) if pd.notna(val) else np.nan

    sub_a = data[data["球队"] == teams[0]]
    sub_b = data[data["球队"] == teams[1]]
    for s in sets:
        attempts_a.append(get_val(sub_a, s, "尝试"))
        attempts_b.append(get_val(sub_b, s, "尝试"))
        errors_a.append(get_val(sub_a, s, "失误"))
        errors_b.append(get_val(sub_b, s, "失误"))
        eff_a.append(get_val(sub_a, s, "效率"))
        eff_b.append(get_val(sub_b, s, "效率"))

    fig, ax1 = plt.subplots(figsize=(11, 4.5))
    x = np.arange(len(sets))

    # 堆叠柱：尝试
    bar_a = ax1.bar(x, attempts_a, color="#4C78A8", label=f"尝试-{teams[0]}")
    bar_b = ax1.bar(x, attempts_b, bottom=attempts_a, color="#72B7B2", label=f"尝试-{teams[1]}")

    # 折线：失误（同轴）
    ax1.plot(x, errors_a, color="#F58518", marker="o", linewidth=2, label=f"失误-{teams[0]}")
    ax1.plot(x, errors_b, color="#E45756", marker="o", linewidth=2, label=f"失误-{teams[1]}")

    # 次轴：效率(%)
    ax2 = ax1.twinx()
    ax2.plot(x, eff_a, color="#54A24B", marker="s", linestyle="--", linewidth=2, label=f"效率%-{teams[0]}")
    ax2.plot(x, eff_b, color="#B279A2", marker="s", linestyle="--", linewidth=2, label=f"效率%-{teams[1]}")

    ax1.set_xlabel("局")
    ax1.set_ylabel("次数（尝试/失误）")
    ax2.set_ylabel("效率(%)")
    ax1.set_xticks(x)
    ax1.set_xticklabels([str(int(s)) for s in sets])
    ax1.set_title("分局汇总：尝试(堆叠柱) + 失误(折线) + 效率(次轴折线)")
    ax1.grid(axis="y", linestyle=":", alpha=0.4)

    # 合并图例
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, ncol=3, loc="upper left")

    plt.tight_layout()
    out_path = figs_dir / "summary_combo.png"
    try:
        fig.savefig(out_path, dpi=150)
        return str(out_path.relative_to(report_dir))
    finally:
        plt.close(fig)

def plot_player_bars(player_set: pd.DataFrame, team_a: str, report_dir: Path, figs_dir: Path) -> List[str]:
    saved: List[str] = []
    players = (
        player_set[player_set["球队"].astype(str).str.contains(team_a, na=False)]["球员"].dropna().unique()
    )
    for p in players:
        sub = player_set[(player_set["球员"] == p) & (player_set["球队"].astype(str).str.contains(team_a, na=False))]
        if sub.empty:
            continue
        sub = sub.sort_values("局")
        x = sub["局"].astype(int).astype(str)
        fig, axes = plt.subplots(1, 3, figsize=(12, 3))
        # 尝试
        axes[0].bar(x, sub["尝试"], color="#4C78A8")
        axes[0].set_title(f"{p} 每局尝试")
        # 失误
        axes[1].bar(x, sub["失误"], color="#F58518")
        axes[1].set_title(f"{p} 每局失误")
        # 效率（百分比显示）
        eff_pct = sub["效率"] * 100.0
        axes[2].bar(x, eff_pct, color="#54A24B")
        axes[2].set_title(f"{p} 每局效率(%)")
        for ax in axes:
            ax.grid(axis="y", linestyle=":", alpha=0.4)
        plt.tight_layout()
        out_path = figs_dir / f"player_{p}_bars.png"
        try:
            fig.savefig(out_path, dpi=150)
            saved.append(str(out_path.relative_to(report_dir)))
        finally:
            plt.close(fig)
    return saved


def gen_markdown_report(
    report_path: Path,
    team_set: pd.DataFrame,
    player_set_flags: pd.DataFrame,
    team_a: str,
    team_b: str,
    player_figs: List[str],
    team_figs: List[str],
    combo_figs: List[str],
    summary_combo: Optional[str],
):
    lines: List[str] = []
    lines.append(f"# 中国队 vs {team_b} 比赛复盘（自动生成）")
    lines.append("")
    # 整体概览
    overall = team_set.groupby("球队", as_index=False)[["尝试", "失误"]].sum()
    # 取效率均值
    eff_overall = team_set.groupby("球队")["效率"].mean().reset_index(name="效率均值")
    overall = overall.merge(eff_overall, on="球队", how="left")

    def fmt_pct(x):
        if pd.isna(x):
            return "—"
        return f"{x*100:.1f}%"

    lines.append("## 整体数据对比")
    for _, r in overall.iterrows():
        lines.append(f"- {r['球队']}: 尝试 {int(r['尝试'])}，失误 {int(r['失误'])}，效率 {fmt_pct(r['效率均值'])}")
    lines.append("")

    # 分局节奏
    lines.append("## 分局节奏与关键变量")
    by_set = team_set.sort_values(["局", "球队"])  
    for set_no in sorted(by_set["局"].dropna().unique()):
        sub = by_set[by_set["局"] == set_no]
        if sub.empty:
            continue
        lines.append(f"### 第{int(set_no)}局")
        for _, r in sub.iterrows():
            lines.append(
                f"- {r['球队']}: 尝试 {int(r['尝试'])}，失误 {int(r['失误'])}，效率 {fmt_pct(r['效率'])}；失误率 {fmt_pct(r['失误率'])}"
            )
        lines.append("")

    # 判定提示（球员层级）
    lines.append("## 球员阶段性判定（滚动均值对比）")
    flag_sub = player_set_flags[player_set_flags["球队"].astype(str).str.contains(team_a, na=False)]
    flag_sub = flag_sub.sort_values(["球员", "局"])  
    for player, g in flag_sub.groupby("球员"):
        if g.empty:
            continue
        tips = []
        for _, r in g.iterrows():
            if r["判定"] == "失误偏高":
                tips.append(f"第{int(r['局'])}局失误率偏高(当前 {fmt_pct(r['失误率'])}，参考均值 {fmt_pct(r['roll_mean'])})")
        if tips:
            lines.append(f"- {player}: " + "；".join(tips))
    lines.append("")

    # 图表清单（队伍对比 + 球员）
    if team_figs:
        lines.append("## 队伍对比图")
        for fig_rel in team_figs:
            lines.append(f"![]({fig_rel})")
        lines.append("")

    if combo_figs:
        lines.append("## 队伍组合图（柱：尝试/失误；折线：效率%）")
        for fig_rel in combo_figs:
            lines.append(f"![]({fig_rel})")
        lines.append("")

    if summary_combo:
        lines.append("## 单张汇总：堆叠尝试柱 + 失误折线 + 次轴效率折线")
        lines.append(f"![]({summary_combo})")
        lines.append("")

    if player_figs:
        lines.append("## 图表")
        for fig_rel in player_figs:
            lines.append(f"![]({fig_rel})")
        lines.append("")

    # 战术与情境说明（模板化叙述段落，可配合手工修订）
    lines.append("## 战术情境与原因分析（辅助解说模板）")
    lines.append("- 开局阶段：侧重传防稳定性，双方试探为主；随着发球质量与拦防针对性提升，进攻效率与非受迫性失误成为比分走向的关键变量。")
    lines.append("- 中后段：当自由人将一传稳定控制至理想区域，二传节奏受控，副攻中路威胁拉开外线通道，外线下球率显著提升。")
    lines.append("- 若出现阶段性‘失误偏高’，需结合对手发球强度、拦防站位和转换攻速度判断是否为战术资源配置所致，避免将短期波动简单归因于个人状态。")
    lines.append("- 跨局对比：当降低高风险线路、优化出手选择后，多名主力在第2-3局通常可见效率回升迹象。")
    lines.append("")

    # 训练建议（模板）
    lines.append("## 后续训练与临场建议")
    lines.append("- 强化发接发细节：提升一传到位率，优先保障中路与快变。")
    lines.append("- 反击决策质量：减少高风险线路无效消耗，提升再组织后的有效进攻比例。")
    lines.append("- 拦防再组织：提高触手质量与二次防守协同，压缩对手二次选择窗口。")
    lines.append("")

    # 分镜脚本模板（可直接用于视频剪辑）
    lines.append("## 分镜脚本模板（可按需调整旁白与镜头）")
    lines.append("1. 开场：比分与对阵信息（3-5秒），配快节奏音乐；字幕：‘强发球—高防强度—快速转换’特征点。")
    lines.append("2. 整体对比：展示‘尝试/失误/效率(%)’总览（5-8秒），镜头缓推；旁白概述双方走势与关键变量。")
    lines.append("3. 分局节奏：按第1-4局逐段展示，叠加每局关键回合（每局5-8秒），配合字幕标注‘失误率↑/效率↓’等提示。")
    lines.append("4. 球员侧重点：对‘失误偏高’提示的球员回合做放大（8-12秒），对照其后续调整带来的效率回升。")
    lines.append("5. 战术串联：二传节奏与副攻中路牵制的片段合辑（6-10秒），强调一传到位—快变—外线单人拦网的链路。")
    lines.append("6. 收束与建议：叠加训练要点字幕（5-8秒），落幅‘发接发细节/反击决策/拦防再组织’三条。")
    lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")


def gen_video_script(
    video_md_path: Path,
    team_set: pd.DataFrame,
    player_set_flags: pd.DataFrame,
    team_a: str,
    team_b: str,
) -> None:
    def fmt_pct(x):
        return "—" if pd.isna(x) else f"{x*100:.1f}%"

    # 整体
    overall = team_set.groupby("球队", as_index=False)[["尝试", "失误"]].sum()
    eff_overall = team_set.groupby("球队")["效率"].mean().reset_index(name="效率均值")
    overall = overall.merge(eff_overall, on="球队", how="left")

    def row_of(team: str) -> Tuple[Optional[int], Optional[int], Optional[float]]:
        r = overall[overall["球队"].astype(str).str.contains(team, na=False)]
        if r.empty:
            return None, None, None
        return int(r.iloc[0]["尝试"]), int(r.iloc[0]["失误"]), float(r.iloc[0]["效率均值"]) if pd.notna(r.iloc[0]["效率均值"]) else None

    a_try, a_err, a_eff = row_of(team_a)
    b_try, b_err, b_eff = row_of(team_b)

    # 分局（聚焦前四局）
    lines: List[str] = []
    lines.append("## 整体数据对比")
    lines.append("")
    lines.append(f"{team_a}：尝试 {a_try if a_try is not None else '—'}，失误 {a_err if a_err is not None else '—'}，效率 {fmt_pct(a_eff) if a_eff is not None else '—'}")
    lines.append("")
    lines.append(f"{team_b}：尝试 {b_try if b_try is not None else '—'}，失误 {b_err if b_err is not None else '—'}，效率 {fmt_pct(b_eff) if b_eff is not None else '—'}")
    lines.append("")

    lines.append("## 分局节奏与关键变量")
    by_set = team_set.sort_values(["局", "球队"])
    set_ids = [s for s in sorted(by_set["局"].dropna().unique()) if int(s) in (1,2,3,4)]
    for s in set_ids:
        sub = by_set[by_set["局"] == s]
        if sub.empty:
            continue
        arow = sub[sub["球队"].astype(str).str.contains(team_a, na=False)]
        brow = sub[sub["球队"].astype(str).str.contains(team_b, na=False)]
        if not arow.empty:
            A = int(arow.iloc[0]["尝试"]) if pd.notna(arow.iloc[0]["尝试"]) else None
            B = int(arow.iloc[0]["失误"]) if pd.notna(arow.iloc[0]["失误"]) else None
            E = float(arow.iloc[0]["效率"]) if pd.notna(arow.iloc[0]["效率"]) else None
            R = float(arow.iloc[0]["失误率"]) if pd.notna(arow.iloc[0]["失误率"]) else None
        else:
            A = B = E = R = None
        if not brow.empty:
            A2 = int(brow.iloc[0]["尝试"]) if pd.notna(brow.iloc[0]["尝试"]) else None
            B2 = int(brow.iloc[0]["失误"]) if pd.notna(brow.iloc[0]["失误"]) else None
            E2 = float(brow.iloc[0]["效率"]) if pd.notna(brow.iloc[0]["效率"]) else None
            R2 = float(brow.iloc[0]["失误率"]) if pd.notna(brow.iloc[0]["失误率"]) else None
        else:
            A2 = B2 = E2 = R2 = None

        lines.append(f"### 第{int(s)}局")
        lines.append(
            f"双方以传防稳定为主；{team_a}尝试 {A if A is not None else '—'}，失误 {B if B is not None else '—'}，效率 {fmt_pct(E) if E is not None else '—'}，失误率 {fmt_pct(R) if R is not None else '—'}；"
            f"{team_b}尝试 {A2 if A2 is not None else '—'}，失误 {B2 if B2 is not None else '—'}，效率 {fmt_pct(E2) if E2 is not None else '—'}，失误率 {fmt_pct(R2) if R2 is not None else '—'}。"
        )
        if s == 1:
            lines.append("[画中字] 关键点：开局传防稳定性与接发到位率决定首轮进攻质量")
        elif s == 2:
            lines.append(f"对手发球强度上提，{team_a}在高风险线路的出手有所收敛；主力减少直线高难度线路后效率回升。")
            lines.append("[画中字] 提示：发球落点变化/一传压力↑")
        elif s == 3:
            lines.append("二传节奏更好地串联副攻中路，外线获得单人或不成型拦网，转换攻成功率提升。")
            lines.append("[画中字] 提示：‘中路牵制→外线单人拦网’")
        elif s == 4:
            lines.append("自由人一传更稳，更多球控制在理想区域，带动快变与拔高节奏，终局阶段得分效率显著优于前两局。")
            lines.append("[画中字] 提示：‘一传到位→快变→拔高’")
        lines.append("")

    # 球员滚动判定示例
    lines.append("## 球员阶段性判定（滚动均值对比）")
    flags = player_set_flags[player_set_flags["判定"] == "失误偏高"]
    flags = flags[player_set_flags["球队"].astype(str).str.contains(team_a, na=False)]
    flags = flags.sort_values(["球员", "局"])  
    cnt = 0
    for _, r in flags.iterrows():
        if cnt >= 3:
            break
        lines.append(
            f"- {r['球员']}：第{int(r['局'])}局失误率偏高（当前 {fmt_pct(r['失误率'])}，参考均值 {fmt_pct(r['roll_mean'])}）。"
        )
        cnt += 1
    if cnt == 0:
        lines.append("- 本场未出现显著‘失误偏高’的个体提示。")
    lines.append("[画中字] 提示：‘失误率＞历史均值20%’")
    lines.append("")

    # 战术情境与建议
    lines.append("## 战术情境与原因分析（用于配合视频段落配音）")
    lines.append("强发球—高防守强度—快速转换：当自由人稳住一传至理想区域，二传可前后拉开，副攻中路快速点破形成牵制，外线获得更优单人拦网对位，效率回升可见。")
    lines.append("若阶段性‘失误偏高’，优先复盘对手发球落点与拦防站位是否发生针对性调整，再判定是否需要优化我方出手选择与分配。")
    lines.append("[画中字] 重点：‘发接发细节’ ‘二次组织质量’ ‘线路选择降低风险’")
    lines.append("")

    lines.append("## 训练与临场建议")
    lines.append("强化发接发细节与落点适配；反击球在二三号位的线路选择更理性；提升拦网触手后的二次组织质量，减少非受迫性失误。")

    video_md_path.parent.mkdir(parents=True, exist_ok=True)
    video_md_path.write_text("\n".join(lines), encoding="utf-8")

def main():
    parser = argparse.ArgumentParser(description="生成排球比赛复盘报告（中文）")
    parser.add_argument("--xlsx", default="女排数据分析表.xlsx", help="原始xlsx文件名（用于定位 data/ 下翻译后的CSV）")
    parser.add_argument("--team_a", default="中国", help="我方球队中文名关键字")
    parser.add_argument("--team_b", default="法国", help="对手球队中文名关键字")
    parser.add_argument("--window", type=int, default=3, help="滚动均值窗口（按局）")
    parser.add_argument("--rel_tol", type=float, default=0.2, help="失误率相对阈值（20%=0.2）")
    parser.add_argument("--out", default="reports/中国vs法国_比赛复盘.md", help="输出Markdown路径")
    parser.add_argument("--combo", action="store_true", help="生成队伍双轴组合图")
    parser.add_argument("--ppt", default="output/中国vs法国_复盘.pptx", help="可选：导出PPT路径（需要python-pptx）")
    args = parser.parse_args()

    root = Path.cwd()
    xlsx_path = root / args.xlsx
    csvs = find_translated_csvs(xlsx_path)
    if not csvs:
        print("未找到翻译后的CSV，请先运行 translate_volleyball_xlsx_to_csv.py")
        return

    df_raw = load_concat_csv(csvs)
    if df_raw.empty:
        print("未能读取到有效数据")
        return

    df_norm = normalize_columns(df_raw, default_team=args.team_a)
    if df_norm.empty:
        print("数据规范化失败")
        return

    team_set, player_set = compute_metrics(df_norm, team_cn=args.team_a)

    # 添加滚动判定（球员层级的失误率）
    player_flags = add_rolling_flags(
        player_set, group_cols=["球队", "球员"], value_col="失误率", window=args.window, rel_tol=args.rel_tol
    )

    # 输出目录
    report_path = Path(args.out)
    report_dir, figs_dir = ensure_dirs(report_path.parent)

    # 画图（队伍对比 + 球员）
    team_figs = plot_team_bars(team_set, report_dir, figs_dir)
    combo_figs: List[str] = []
    if args.combo:
        combo_figs = plot_team_combo(team_set, report_dir, figs_dir)
    summary_combo: Optional[str] = None
    if args.combo:
        summary_combo = plot_summary_combo(team_set, [args.team_a, args.team_b], report_dir, figs_dir)
    figs = plot_player_bars(player_set, args.team_a, report_dir, figs_dir)

    # 生成Markdown
    gen_markdown_report(
        report_path,
        team_set,
        player_flags,
        args.team_a,
        args.team_b,
        figs,
        team_figs,
        combo_figs,
        summary_combo,
    )

    # 可选PPT导出
    if args.ppt:
        try:
            from pptx import Presentation
            from pptx.util import Inches, Pt
            from pptx.enum.text import PP_ALIGN
        except Exception:
            print("未安装 python-pptx，跳过PPT导出。可先执行: pip install python-pptx")
        else:
            prs = Presentation()
            # 标题页
            title_slide_layout = prs.slide_layouts[0]
            slide = prs.slides.add_slide(title_slide_layout)
            slide.shapes.title.text = f"{args.team_a} vs {args.team_b} 比赛复盘"
            slide.placeholders[1].text = "自动生成报告与图表"

            # 队伍组合图
            for fig_rel in combo_figs or team_figs:
                slide = prs.slides.add_slide(prs.slide_layouts[5])  # 空白
                left, top = Inches(0.5), Inches(0.8)
                pic_path = (report_dir / fig_rel).as_posix()
                slide.shapes.add_picture(pic_path, left, top, width=Inches(9))

            # 单张汇总图（如有）
            if summary_combo:
                slide = prs.slides.add_slide(prs.slide_layouts[5])
                left, top = Inches(0.5), Inches(0.8)
                pic_path = (report_dir / summary_combo).as_posix()
                slide.shapes.add_picture(pic_path, left, top, width=Inches(9))

            # 球员图示例（取前3个）
            for fig_rel in figs[:3]:
                slide = prs.slides.add_slide(prs.slide_layouts[5])
                left, top = Inches(0.5), Inches(0.8)
                pic_path = (report_dir / fig_rel).as_posix()
                slide.shapes.add_picture(pic_path, left, top, width=Inches(9))

            # 每局一页：左图右表
            sets_sorted = sorted(team_set["局"].dropna().unique())
            for s in sets_sorted:
                slide = prs.slides.add_slide(prs.slide_layouts[5])
                left_img, top_img = Inches(0.5), Inches(0.7)
                # 简单生成当局小图：每队尝试柱 + 次轴效率折线（即时绘制到文件）
                fig, axl = plt.subplots(figsize=(6, 3.8))
                sub = team_set[team_set["局"] == s].sort_values("球队")
                teams_local = list(sub["球队"].values)
                x = np.arange(len(teams_local))
                attempts = sub["尝试"].tolist()
                effp = (sub["效率"] * 100.0).tolist()
                axr = axl.twinx()
                axl.bar(x, attempts, color="#4C78A8")
                axr.plot(x, effp, color="#54A24B", marker="o", linewidth=2)
                axl.set_title(f"第{int(s)}局 尝试与效率(%)")
                axl.set_xticks(x)
                axl.set_xticklabels([str(t) for t in teams_local], rotation=15)
                axl.set_ylabel("尝试次数")
                axr.set_ylabel("效率(%)")
                axl.grid(axis="y", linestyle=":", alpha=0.4)
                per_set_img = figs_dir / f"set_{int(s)}_mini.png"
                try:
                    fig.tight_layout()
                    fig.savefig(per_set_img, dpi=140)
                finally:
                    plt.close(fig)
                slide.shapes.add_picture(per_set_img.as_posix(), left_img, top_img, width=Inches(6.4))

                # 右侧表格：球队/尝试/失误/效率/失误率
                left_tbl, top_tbl = Inches(7.1), Inches(0.7)
                rows, cols = 1 + len(sub), 5
                tbl = slide.shapes.add_table(rows, cols, left_tbl, top_tbl, Inches(2.9), Inches(3.8)).table
                headers = ["球队", "尝试", "失误", "效率%", "失误率%"]
                for j, h in enumerate(headers):
                    tbl.cell(0, j).text = h
                for i, (_, r) in enumerate(sub.iterrows(), start=1):
                    tbl.cell(i, 0).text = str(r["球队"]) if pd.notna(r["球队"]) else "—"
                    tbl.cell(i, 1).text = str(int(r["尝试"])) if pd.notna(r["尝试"]) else "—"
                    tbl.cell(i, 2).text = str(int(r["失误"])) if pd.notna(r["失误"]) else "—"
                    tbl.cell(i, 3).text = f"{float(r['效率'])*100:.1f}%" if pd.notna(r["效率"]) else "—"
                    miss_rate = r["失误率"]
                    tbl.cell(i, 4).text = f"{float(miss_rate)*100:.1f}%" if pd.notna(miss_rate) else "—"

            # 训练与分镜要点
            slide = prs.slides.add_slide(prs.slide_layouts[1])  # 标题+内容
            slide.shapes.title.text = "训练与分镜要点"
            tf = slide.placeholders[1].text_frame
            tf.text = "发接发细节；反击决策；拦防再组织"
            for p in [
                "开场比分与对阵信息，字幕展示风格特征",
                "整体对比：尝试/失误/效率(%)总览",
                "分局节奏：逐局关键回合与判定提示",
                "球员侧重：‘失误偏高’与后续调整",
            ]:
                tf.add_paragraph().text = p

            ppt_path = Path(args.ppt)
            ppt_path.parent.mkdir(parents=True, exist_ok=True)
            prs.save(ppt_path)
            print(f"已导出PPT: {ppt_path}")

    # 生成视频文稿（按需格式，保存至 output/视频文稿.md）
    video_md = Path("output/视频文稿.md")
    gen_video_script(video_md, team_set, player_flags, args.team_a, args.team_b)

    print(f"已生成报告: {report_path}")


if __name__ == "__main__":
    main()


