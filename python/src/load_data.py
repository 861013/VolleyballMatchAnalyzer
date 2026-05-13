from __future__ import annotations

from pathlib import Path
from typing import Dict, List

import pandas as pd


def _normalize_columns(columns: List[str]) -> List[str]:
    normalized = []
    for c in columns:
        # 去掉中文括号和其中英文，仅保留左侧中文优先；若无中文，则保留原列名
        # 例如："球员姓名（Player Name）" -> "球员姓名"
        name = str(c)
        if "（" in name and "）" in name:
            name = name.split("（", 1)[0].strip()
        normalized.append(name)
    return normalized


def _add_sheet_type_from_filename(path: Path) -> str:
    stem = path.stem
    # 约定：文件名形如：女排数据分析表_attack_翻译.csv
    for key in ["scoring", "attack", "block", "serve", "reception", "dig", "set"]:
        if f"_{key}_" in stem:
            return key
    return "unknown"


def load_all_csv(data_dir: Path) -> Dict[str, pd.DataFrame]:
    frames: Dict[str, pd.DataFrame] = {}
    if not data_dir.exists():
        raise FileNotFoundError(f"数据目录不存在: {data_dir}")

    for p in sorted(data_dir.glob("*.csv")):
        # 先不指定表头读取，随后自动定位真正的表头行
        try:
            df_raw = pd.read_csv(p, header=None, encoding="utf-8-sig")
        except UnicodeDecodeError:
            df_raw = pd.read_csv(p, header=None, encoding="gbk", errors="ignore")

        # 查找表头行：包含“球员姓名/Player Name/Position/Attempts”等关键词之一
        header_idx = None
        keywords = ["球员姓名", "Player Name", "位置", "Position", "Attempts", "Total", "效率", "Efficiency"]
        for i in range(min(len(df_raw), 10)):
            row_vals = " ".join([str(x) for x in df_raw.iloc[i].tolist()])
            if any(k in row_vals for k in keywords):
                header_idx = i
                break
        if header_idx is None:
            header_idx = 0

        df = pd.read_csv(p, header=header_idx, encoding="utf-8-sig")
        if df.columns.to_list() and str(df.columns[0]).startswith("Unnamed"):
            # 再尝试 gbk
            try:
                df = pd.read_csv(p, header=header_idx, encoding="gbk", errors="ignore")
            except Exception:
                pass

        df = df.copy()
        df.columns = _normalize_columns([str(c) for c in df.columns])
        df["__sheet_type__"] = _add_sheet_type_from_filename(p)
        frames[p.name] = df
    return frames


