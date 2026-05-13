# VolleyballMatchAnalyzer

中国女排比赛数据分析工具，用于自动分析比赛数据并生成详细报告。

## 功能特性

- **数据加载**: 支持加载多个维度的女排比赛CSV数据（进攻、拦网、防守、接发球、得分、发球、二传）
- **比赛分析**: 分析整场比赛及每局的球员表现
- **高级指标计算**: 发球质量、接发质量、拦网参与度、二传到位率
- **可视化输出**: 为每位球员生成关键指标图表（JPG格式）
- **报告生成**: 自动生成Markdown报告、Word文档和视频配音文稿

## 项目结构

```
VolleyballMatchAnalyzer/
├── data/              # 比赛CSV数据文件
├── output/            # 分析输出目录
│   └── picture/       # 可视化图片
├── word/              # Word/PDF报告
└── python/            # Python源代码
    ├── src/           # 核心模块
    ├── main.py        # 主程序入口
    └── requirements.txt
```

## 快速开始

```bash
# 安装依赖
cd python
pip install -r requirements.txt

# 运行分析
python main.py
```

## 输出内容

- `output/overall_report.md` - 整场比赛分析报告
- `output/per_set_report.md` - 每局分析报告
- `output/picture/` - 球员指标可视化图表
- `word/` - 各球员独立报告（Markdown/Word/PDF）及视频配音文稿

## 技术栈

- Python 3.12+
- pandas - 数据处理
- matplotlib/seaborn - 数据可视化
- python-docx - Word文档生成
- docx2pdf - PDF导出

## 数据格式

支持包含以下字段的CSV数据：
- 球员姓名、球队、比赛局数
- 各类技术统计（尝试次数、成功次数、失误次数等）

## 参考

赛事数据参考：[FIVB Women's World Championship](https://en.volleyballworld.com/)