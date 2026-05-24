# Patent Generator

从 Zemax `.zmx` 文件自动生成中国发明专利申请书，支持多实施例、光学图表和 Word 文档输出。

## 环境要求

- Python 3.10+
- [Zemax OpticStudio 2024 R1+](https://www.zemax.com/)（仅图表生成需要，需有效授权）
- Windows（ZOS-API 仅支持 Windows）

**Python 依赖：**

```
pip install pythonnet==3.0.3 python-docx matplotlib pillow numpy
```

## 快速开始

### 纯文本输出（无需 Zemax）

```bash
python -m patent_generator.main zmx_file/example.zmx
```

输出专利说明书和权利要求书全文到标准输出。

### 多实施例

```bash
python -m patent_generator.main \
    zmx_file/emb1.zmx \
    zmx_file/emb2.zmx \
    zmx_file/emb3.zmx \
    -o output/patent.txt
```

多个 `.zmx` 文件的透镜结构必须一致（相同的玻璃材料和光焦度分布），参数（曲率半径、厚度）可以不同。

### 生成 Word 文档

```bash
python -m patent_generator.main \
    zmx_file/emb1.zmx \
    zmx_file/emb2.zmx \
    -o output/patent.docx
```

自动检测 `.docx` 后缀、启用图表生成，输出格式化的 Word 文档到 `output/` 目录，包含表格、标题层级和嵌入图片。

### 生成光学图表（需 Zemax）

```bash
python -m patent_generator.main \
    zmx_file/emb1.zmx \
    --charts \
    -o output/patent.txt
```

或指定图表输出目录：

```bash
python -m patent_generator.main \
    zmx_file/emb1.zmx \
    --charts --charts-dir my_charts \
    -o output/patent.docx
```

生成的图表包括：

| 图表 | 说明 |
|------|------|
| 2D Layout | 光学系统结构示意图 |
| MTF | 调制传递函数曲线 |
| RMS 波前差 | 各配置下 RMS 波前差随像高变化 |
| 场曲 | 场曲曲线 |
| 畸变 | 畸变曲线 |
| 色焦移 | 色焦移图 |

多配置系统会为每个配置分别生成 RMS 波前差图。

## 命令行参数

| 参数 | 说明 |
|------|------|
| `zmx_files` | 一个或多个 `.zmx` 文件路径（必选） |
| `--format`, `-f` | 输出格式：`txt`（默认）或 `docx` |
| `--output`, `-o` | 输出文件路径，根据后缀自动识别格式 |
| `--charts` | 通过 ZOS-API 生成光学分析图表 |
| `--charts-dir` | 图表输出目录（默认 `output/charts/`） |
| `--json` | 同时输出解析后的 JSON 数据 |
| `--config` | 自定义配置文件（JSON 格式） |

## 配置文件

可选 JSON 配置文件，自定义专利元信息：

```json
{
    "title": "大光圈光学成像镜头",
    "inventor": "张三",
    "applicant": "某某光学科技有限公司"
}
```

不指定时，程序会根据光学参数自动推断标题（大光圈/大数值孔径/广角/大视场/高分辨率）。

## 输出结构

生成的专利文档包含以下章节：

1. **技术领域** — 光学成像技术领域概述
2. **背景技术** — 现有技术不足分析
3. **发明内容** — 技术方案、透镜组结构、条件式、参数表、有益效果
4. **附图说明** — 各实施例的结构图和光学性能图说明
5. **具体实施方式** — 每个透镜组的详细描述（折射率、阿贝数、曲率半径、焦距范围），各实施例的透镜数据表
6. **权利要求书** — 独立权利要求 + 多项从属权利要求

所有 nd 值自动展开为 ±0.2 范围，vd 值自动展开为 ±10 范围（vd > 80 时显示 `> 80`）。多实施例时会自动计算参数范围并统一描述。

## 项目结构

```
Patent_Generator/
├── README.md
├── patent_generator/      # 主程序模块
│   ├── main.py            # 入口，命令行解析和流程控制
│   ├── zmx_parser.py      # .zmx 文件解析，提取光学表面和透镜组数据
│   ├── data_analyzer.py   # 光学分析：焦距、形状分类、参数计算
│   ├── patent_writer.py   # 纯文本专利生成
│   ├── docx_writer.py     # Word 文档专利生成（表格、图表嵌入）
│   └── zemax_charts.py    # Zemax ZOS-API 图表生成
├── zmx_file/              # 示例 .zmx 文件
├── output/                # 输出目录（docx、图表等）
├── patent_example/        # 专利示例文本
└── figure_example/        # 图表示例
```
