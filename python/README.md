# 项目说明

本项目用于分析 `../data` 文件夹下导出的女排比赛 CSV 数据，产出：
- 整场比赛（中国 vs 法国）分析报告
- 每局（set 1-4）逐名球员的表现分析（考虑对手、局数、先前表现）
- 高级指标：发球质量、接发质量、拦网参与度、二传到位率
- 可视化 JPG 图片，命名：`运动员姓名_某项数据分析.jpg`
- 详细 Markdown 报告与 900-950 字中文视频配音文稿
- 按球员生成独立 Markdown，并导出 Word（可选 PDF）

输出目录：
- `../output/`：图文分析
- `../output/picture/`：所有 JPG 图片
- `../word/`：Markdown 文档、配音文稿与按球员的 docx/pdf

## 快速开始
```bash
# 在 python 目录下
pip install -r requirements.txt
python main.py
```

## 数据约定
- CSV 列名已为中文（可能附带原英文，如 `球员姓名（Player Name）`）。
- 脚本对列名采用“包含关键词”匹配，适配不同工作表（scoring/attack/block/serve/reception/dig/set）。
- 若数据中包含 `类别` 或类似字段用于区分球队，将据此识别中国/法国。

## 参考
- 赛事背景参考：`https://en.volleyballworld.com/volleyball/competitions/women-world-championship/schedule/22446/#boxscore`

## 运行结果
- 运行结束后，请查看 `../output/` 与 `../word/` 目录。

