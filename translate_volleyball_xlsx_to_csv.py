import re
import sys
from pathlib import Path
from typing import Dict, List

import pandas as pd


def build_glossary() -> Dict[str, str]:
    # 术语优先匹配的多词短语（长到短）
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
        # 统计项（英文全称）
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
        # 球场区域（zone 1-6）
        "zone 1": "1号位",
        "zone 2": "2号位",
        "zone 3": "3号位",
        "zone 4": "4号位",
        "zone 5": "5号位",
        "zone 6": "6号位",
        # 表头/统计列（来自截图）
        "player no": "球员号码",
        "player name": "球员姓名",
        "position": "位置",
        "efficiency %": "效率 %",  # 保留百分号
        "attack points": "进攻得分",
        "block points": "拦网得分",
        "serve points": "发球得分",
        "total abs": "总得分",
        "set": "局",
        "category": "类别",
    }

    # 单词级别映射（小写键）
    word_map = {
        # 基础比赛用语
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
        "challenge": "挑战",

        # 位置/角色
        "setter": "二传",
        "libero": "自由人",
        "opposite": "接应",
        "hitter": "攻手",
        "middle": "副攻",
        "outside": "主攻",

        # 常见统计缩写（保持缩写但可翻译列名）
        "k": "得分(Ｋ)",  # kill
        "e": "失误(E)",   # error
        "ta": "出手(TA)",
        "h%": "效率(H%)",
        "ast": "助攻(AST)",
        "re": "一传失误(RE)",
        "dig": "防守(DIG)",
        "blk": "拦网(BLK)",
        "sa": "发球得分(SA)",
        "se": "发球失误(SE)",
        "pts": "得分(PTS)",

        # 国家/球队常见名词
        "china": "中国",
        "usa": "美国",
        "united states": "美国",
        "brazil": "巴西",
        "turkey": "土耳其",
        "italy": "意大利",
        "serbia": "塞尔维亚",
        "japan": "日本",
        "korea": "韩国",
        "thailand": "泰国",
        "poland": "波兰",
        "netherlands": "荷兰",
        "germany": "德国",
        "france": "法国",
        "canada": "加拿大",
        "dominican": "多米尼加",
        "rep": "共和国",

        # 其他常见词
        "home": "主场",
        "away": "客场",
        "win": "胜",
        "loss": "负",
        "total": "合计",
        "average": "平均",
        "team": "球队",
        "player": "球员",
        "coach": "教练",
        "match": "比赛",
        "set": "局",
        "sets": "局",
        "date": "日期",
        "opponent": "对手",
    }

    # 合并成一个字典，短语另存
    # 返回时我们单独保留 phrase_map
    word_map_norm = {k.lower(): v for k, v in word_map.items()}
    phrase_map_norm = {k.lower(): v for k, v in phrase_map.items()}
    return {"__PHRASES__": phrase_map_norm, "__WORDS__": word_map_norm}  # type: ignore


def looks_like_person_name(token: str) -> bool:
    # 简单人名启发式：1-3 个英文词，每个首字母大写，其余小写
    parts = re.split(r"[\s\-]+", token.strip())
    if 1 <= len(parts) <= 3:
        ok = 0
        for p in parts:
            if re.fullmatch(r"[A-Z][a-z]+", p):
                ok += 1
        return ok == len(parts)
    return False


def translate_text(text: str, glossary: Dict[str, Dict[str, str]]) -> str:
    if not text:
        return text

    s = str(text)

    # 先替换多词短语（长到短，单次 pass 使用正则边界）
    phrase_map = glossary["__PHRASES__"]
    # 为避免单词内替换，使用 \b 边界并忽略大小写
    for phrase in sorted(phrase_map.keys(), key=len, reverse=True):
        pattern = re.compile(rf"\b{re.escape(phrase)}\b", flags=re.IGNORECASE)
        s = pattern.sub(lambda m: f"{phrase_map[phrase]}（{m.group(0)}）", s)

    # 将剩余英文词逐个翻译，但跳过看似人名的片段
    def repl_word(m: re.Match) -> str:
        word = m.group(0)
        if looks_like_person_name(word):
            return word  # 人名保留
        lw = word.lower()
        mapped = glossary["__WORDS__"].get(lw)
        return f"{mapped}（{word}）" if mapped else word

    # 仅对纯英文单词进行替换（忽略 % 符号，仅保留为单位）
    s = re.sub(r"[A-Za-z]+", repl_word, s)
    return s


def translate_dataframe(df: pd.DataFrame, glossary: Dict[str, Dict[str, str]]) -> pd.DataFrame:
    # 翻译列名
    new_columns: List[str] = []
    for c in df.columns:
        new_columns.append(translate_text(str(c), glossary))
    df = df.copy()
    df.columns = new_columns

    # 翻译单元格（仅 object / string）
    for col in df.columns:
        if pd.api.types.is_object_dtype(df[col]) or pd.api.types.is_string_dtype(df[col]):
            df[col] = df[col].map(lambda x: translate_text(x, glossary) if pd.notna(x) else x)
    return df


def process_workbook(xlsx_path: Path) -> None:
    glossary = build_glossary()
    try:
        sheets = pd.read_excel(xlsx_path, sheet_name=None, dtype=str)
    except Exception as exc:
        print(f"读取失败: {xlsx_path.name}: {exc}")
        return

    for sheet_name, df in sheets.items():
        try:
            translated = translate_dataframe(df, glossary)
            safe_sheet = re.sub(r"[^\w\u4e00-\u9fa5]+", "_", str(sheet_name)).strip("_") or "Sheet"
            out_name = f"{xlsx_path.stem}_{safe_sheet}_翻译.csv"
            data_dir = xlsx_path.parent / "data"
            data_dir.mkdir(parents=True, exist_ok=True)
            out_path = data_dir / out_name
            # 使用 utf-8-sig 以便中文在 Excel 下直接可读
            translated.to_csv(out_path, index=False, encoding="utf-8-sig")
            print(f"已生成: {out_path.name}")
        except Exception as exc:
            print(f"导出失败: {xlsx_path.name} / {sheet_name}: {exc}")


def main() -> None:
    cwd = Path.cwd()
    xlsx_files = sorted([p for p in cwd.glob("*.xlsx") if not p.name.startswith("~")])
    if not xlsx_files:
        print("未找到 .xlsx 文件。")
        return
    for p in xlsx_files:
        process_workbook(p)


if __name__ == "__main__":
    # 加载必要依赖提示
    try:
        import openpyxl  # noqa: F401
    except Exception:
        print("缺少 openpyxl，请先安装: pip install pandas openpyxl", file=sys.stderr)
    main()


