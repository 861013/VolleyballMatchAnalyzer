from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd


# 关键列名关键词（中文）
COL_NAME = {
    "player": ["球员姓名", "姓名", "Player Name", "Name", "Player"],
    "position": ["位置", "Position"],
    "errors": ["失误", "Errors", "Error"],
    "attempts": ["尝试", "出手", "Attempts", "Attempt"],
    "total": ["合计", "总计", "总得分", "总", "Total"],
    "eff": ["效率", "Efficiency"],
    "set": ["局", "set", "Set"],
    "category": ["类别", "队伍", "球队", "Category"],
}


def find_first_col(df: pd.DataFrame, keys: List[str]) -> str | None:
    for k in keys:
        for c in df.columns:
            if k in str(c):
                return c
    return None


def extract_common_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    # 取常见列（若不存在则填充）
    mapping = {name: find_first_col(df, keys) for name, keys in COL_NAME.items()}
    # 兜底：若未识别到球员列，启发式选择一个“文本占比高且非典型数值列”的列
    if mapping.get("player") is None:
        candidates = []
        for c in df.columns:
            s = df[c]
            # 跳过明显数值列名
            if any(k in str(c).lower() for k in ["point", "error", "attempt", "total", "eff", "rate", "%"]):
                continue
            # 统计非数值占比
            nonnum = s.astype(str).map(lambda x: not str(x).strip().replace('.', '', 1).isdigit()).mean()
            candidates.append((nonnum, str(c)))
        if candidates:
            candidates.sort(reverse=True)
            mapping["player"] = candidates[0][1]
    for logical, col in mapping.items():
        if col is None:
            out[logical] = np.nan
        else:
            out[logical] = out[col]
    return out[[c for c in ["player", "position", "errors", "attempts", "total", "eff", "set", "category"] if c in out.columns] + ["__sheet_type__"]]


def analyze_match_overall(data: Dict[str, pd.DataFrame]) -> Dict[str, pd.DataFrame]:
    frames = []
    for _, df in data.items():
        frames.append(extract_common_columns(df))
    all_df = pd.concat(frames, ignore_index=True)

    # 尝试识别中国/法国
    team_col = "category" if "category" in all_df.columns else None
    if team_col is None:
        all_df["team"] = "未知"
    else:
        all_df["team"] = all_df[team_col].fillna("")

    # 聚合整体
    overall = all_df.groupby("team").agg({
        "errors": "sum",
        "attempts": "sum",
        "total": "sum",
    }).reset_index()
    overall.rename(columns={"team": "球队", "errors": "总失误", "attempts": "总尝试", "total": "总计"}, inplace=True)
    return {"all": all_df, "overall": overall}


def analyze_per_set(data: Dict[str, pd.DataFrame]) -> pd.DataFrame:
    frames = []
    for _, df in data.items():
        frames.append(extract_common_columns(df))
    all_df = pd.concat(frames, ignore_index=True)
    # 规范局次
    if "set" in all_df.columns:
        all_df["set"] = all_df["set"].fillna("").astype(str)
    else:
        all_df["set"] = ""

    # 将数值列转为数值
    for col in ["errors", "attempts", "total", "eff"]:
        if col in all_df.columns:
            all_df[col] = pd.to_numeric(all_df[col], errors="coerce")

    # 根据先前表现：按球员累计移动平均
    all_df = all_df.sort_values(by=["player", "set"])  # 局内顺序
    all_df["prev_errors_ma"] = all_df.groupby("player")["errors"].transform(lambda s: s.shift().rolling(2, min_periods=1).mean())
    all_df["prev_eff_ma"] = all_df.groupby("player")["eff"].transform(lambda s: s.shift().rolling(2, min_periods=1).mean())

    # 简单失误判定：相对当局尝试与过往均值
    def judge_row(r: pd.Series) -> str:
        errors = r.get("errors", np.nan)
        attempts = r.get("attempts", np.nan)
        prev_ma = r.get("prev_errors_ma", np.nan)
        if pd.isna(errors) or pd.isna(attempts):
            return "未知"
        if attempts == 0:
            return "正常"
        err_rate = errors / max(attempts, 1)
        prev = prev_ma if not pd.isna(prev_ma) else 0
        return "失误偏高" if err_rate >= max(0.2, prev + 0.05) else "正常"

    all_df["judgement"] = all_df.apply(judge_row, axis=1)
    return all_df


def _first(df: pd.DataFrame, keys: list[str]) -> str | None:
    return find_first_col(df, keys)


def compute_advanced_metrics(data: Dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows: list[pd.DataFrame] = []

    for _, df in data.items():
        t = "unknown"
        if "__sheet_type__" in df.columns:
            try:
                t = str(df["__sheet_type__"].iloc[0])
            except Exception:
                t = "unknown"
        base = extract_common_columns(df)
        player_col = "player" if "player" in base.columns else None
        set_col = "set" if "set" in base.columns else None
        if player_col is None:
            continue

        g = base.copy()
        g["set"] = g.get("set", "")

        # 依据不同表类型推导指标
        if t == "serve":
            # 发球：发球得分、失误、尝试
            point_col = find_first_col(df, ["发球得分", "得分"])
            err_col = find_first_col(df, ["失误"])
            att_col = find_first_col(df, ["尝试", "总计", "总"])
            g["发球得分"] = pd.to_numeric(df.get(point_col, 0), errors="coerce") if point_col else 0
            g["发球失误"] = pd.to_numeric(df.get(err_col, 0), errors="coerce") if err_col else 0
            g["发球尝试"] = pd.to_numeric(df.get(att_col, 0), errors="coerce") if att_col else 0
            g["发球质量"] = (g["发球得分"].fillna(0) - 0.5 * g["发球失误"].fillna(0)) / (g["发球尝试"].replace(0, pd.NA))

        elif t == "reception":
            # 接发球：成功、失误、尝试
            succ_col = find_first_col(df, ["成功", "一传", "到位"])
            err_col = find_first_col(df, ["失误"])
            att_col = find_first_col(df, ["尝试", "总计", "总"]) 
            g["一传成功"] = pd.to_numeric(df.get(succ_col, 0), errors="coerce") if succ_col else 0
            g["一传失误"] = pd.to_numeric(df.get(err_col, 0), errors="coerce") if err_col else 0
            g["一传尝试"] = pd.to_numeric(df.get(att_col, 0), errors="coerce") if att_col else 0
            g["接发质量"] = (g["一传成功"].fillna(0) - 0.5 * g["一传失误"].fillna(0)) / (g["一传尝试"].replace(0, pd.NA))

        elif t == "block":
            # 拦网：参与度（尝试或触球总数）
            touch_col = find_first_col(df, ["触球数", "尝试", "总计"]) 
            g["拦网参与度"] = pd.to_numeric(df.get(touch_col, 0), errors="coerce") if touch_col else 0

        elif t == "set":
            # 二传：到位率（成功/尝试）
            succ_col = find_first_col(df, ["成功", "到位"]) 
            att_col = find_first_col(df, ["尝试", "总计"]) 
            g["二传成功"] = pd.to_numeric(df.get(succ_col, 0), errors="coerce") if succ_col else 0
            g["二传尝试"] = pd.to_numeric(df.get(att_col, 0), errors="coerce") if att_col else 0
            g["二传到位率"] = g["二传成功"] / g["二传尝试"].replace(0, pd.NA)

        rows.append(g[[c for c in g.columns if c in ["player", "set", "发球质量", "接发质量", "拦网参与度", "二传到位率"]]])

    if not rows:
        return pd.DataFrame(columns=["player", "set", "发球质量", "接发质量", "拦网参与度", "二传到位率"]).dropna(how="all")

    adv = pd.concat(rows, ignore_index=True)
    # 按球员+局聚合平均值（或总和）
    agg = adv.groupby(["player", "set"], dropna=False).agg({
        "发球质量": "mean",
        "接发质量": "mean",
        "拦网参与度": "sum",
        "二传到位率": "mean",
    }).reset_index()
    return agg


