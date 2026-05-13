import re
from pathlib import Path
from typing import Dict, List

import pandas as pd


def build_glossary() -> Dict[str, Dict[str, str]]:
    phrase_map = {
        # 比赛/规则
        "tie-break": "决胜局",
        "fifth set": "第五局",
        "side-out": "接发直接得分",
        "net touch": "触网",
        "foot fault": "踩线违例",
        "double contact": "双击",
        "illegal back-row attack": "后排违例进攻",
        "free ball": "回传球",
        "overpass": "过网球",
        "time out": "暂停",
        "challenge": "挑战",
        "rotation": "轮转",
        "substitution": "换人",
        "line up": "首发阵容",
        # 技术动作/配合
        "quick set": "快传",
        "quick attack": "快攻",
        "slide attack": "背飞",
        "back quick": "背快",
        "pipe attack": "后排中路进攻",
        "back row attack": "后排进攻",
        "soft block": "软拦",
        "tool the block": "打手出界",
        "wipe off the block": "打手出界",
        "pancake save": "煎饼救球",
        # 位置
        "middle blocker": "副攻",
        "outside hitter": "主攻",
        "opposite hitter": "接应",
        "opposite": "接应",
        "setter": "二传",
        "libero": "自由人",
        # 统计项
        "attack error": "进攻失误",
        "attack attempt": "进攻尝试",
        "attack rate": "进攻成功率",
        "hitting percentage": "进攻效率",
        "service ace": "发球直接得分",
        "service error": "发球失误",
        "reception error": "一传失误",
        "reception": "一传",
        "assist": "助攻",
        "dig": "防守起球",
        "block": "拦网",
        "kill": "得分球",
        "ace": "发球直接得分",
        # 球场区域
        "zone 1": "1号位",
        "zone 2": "2号位",
        "zone 3": "3号位",
        "zone 4": "4号位",
        "zone 5": "5号位",
        "zone 6": "6号位",
        # 表头常见
        "player no": "球员号码",
        "player name": "球员姓名",
        "position": "位置",
        "efficiency %": "效率 %",
        "attack points": "进攻得分",
        "block points": "拦网得分",
        "serve points": "发球得分",
        "total abs": "总得分",
        "set": "局",
        "category": "类别",
    }

    word_map = {
        # 基础用语
        "serve": "发球",
        "receive": "一传",
        "pass": "一传",
        "set": "传球",
        "attack": "进攻",
        "spike": "扣球",
        "block": "拦网",
        "dig": "防守",
        "cover": "保护",
        "transition": "转换",
        "rally": "回合",
        "error": "失误",
        "errors": "失误",
        "point": "得分",
        "points": "得分",
        "score": "比分",
        "touches": "触球数",
        "attempt": "尝试",
        "attempts": "尝试",
        "successful": "成功",
        "efficiency": "效率",
        "category": "类别",
        "timeout": "暂停",
        # 位置/角色
        "setter": "二传",
        "libero": "自由人",
        "opposite": "接应",
        "hitter": "攻手",
        "middle": "副攻",
        "outside": "主攻",
        # 统计缩写
        "k": "得分(K)",
        "e": "失误(E)",
        "ta": "出手(TA)",
        "h%": "效率(H%)",
        "ast": "助攻(AST)",
        "re": "一传失误(RE)",
        "dig": "防守(DIG)",
        "blk": "拦网(BLK)",
        "sa": "发球得分(SA)",
        "se": "发球失误(SE)",
        "pts": "得分(PTS)",
        # 国家/球队
        "china": "中国",
        "france": "法国",
        "usa": "美国",
        "brazil": "巴西",
        "turkey": "土耳其",
        "italy": "意大利",
    }

    word_map_norm = {k.lower(): v for k, v in word_map.items()}
    phrase_map_norm = {k.lower(): v for k, v in phrase_map.items()}
    return {"__PHRASES__": phrase_map_norm, "__WORDS__": word_map_norm}  # type: ignore


def looks_like_person_name(token: str) -> bool:
    parts = re.split(r"[\s\-]+", token.strip())
    if 1 <= len(parts) <= 3:
        ok = 0
        for p in parts:
            if re.fullmatch(r"[A-Z][a-z]+", p):
                ok += 1
        return ok == len(parts)
    return False


def translate_text(text: str, glossary: Dict[str, Dict[str, str]]) -> str:
    if text is None or text != text:
        return text
    s = str(text)
    # 短语优先
    phrase_map = glossary["__PHRASES__"]
    for phrase in sorted(phrase_map.keys(), key=len, reverse=True):
        pattern = re.compile(rf"\b{re.escape(phrase)}\b", flags=re.IGNORECASE)
        s = pattern.sub(lambda m: f"{phrase_map[phrase]}（{m.group(0)}）", s)

    def repl_word(m: re.Match) -> str:
        word = m.group(0)
        if looks_like_person_name(word):
            return word
        lw = word.lower()
        mapped = glossary["__WORDS__"].get(lw)
        return f"{mapped}（{word}）" if mapped else word

    s = re.sub(r"[A-Za-z]+", repl_word, s)
    return s


def translate_dataframe(df: pd.DataFrame, glossary: Dict[str, Dict[str, str]]) -> pd.DataFrame:
    # 列名翻译
    new_columns: List[str] = []
    for c in df.columns:
        new_columns.append(translate_text(str(c), glossary))
    out = df.copy()
    out.columns = new_columns
    # 单元格翻译（仅对象/字符串）
    for col in out.columns:
        if pd.api.types.is_object_dtype(out[col]) or pd.api.types.is_string_dtype(out[col]):
            out[col] = out[col].map(lambda x: translate_text(x, glossary) if pd.notna(x) else x)
    return out


def process_workbook(xlsx_path: Path) -> Path:
    glossary = build_glossary()
    sheets = pd.read_excel(xlsx_path, sheet_name=None, dtype=str)
    translated_sheets = {}
    for name, df in sheets.items():
        try:
            translated_sheets[name] = translate_dataframe(df, glossary)
        except Exception:
            translated_sheets[name] = df

    out_path = xlsx_path.with_name(f"{xlsx_path.stem}_翻译副本.xlsx")
    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        for name, tdf in translated_sheets.items():
            safe_name = str(name)[:31] if name else "Sheet"
            tdf.to_excel(writer, index=False, sheet_name=safe_name)
    return out_path


def main() -> None:
    root = Path.cwd()
    xlsx_files = sorted([p for p in root.glob("*.xlsx") if not p.name.startswith("~")])
    if not xlsx_files:
        print("未找到 .xlsx 文件。")
        return
    for p in xlsx_files:
        out = process_workbook(p)
        print(f"已生成: {out.name}")


if __name__ == "__main__":
    try:
        import openpyxl  # noqa: F401
    except Exception:
        print("缺少 openpyxl，请先安装: pip install pandas openpyxl")
    main()


