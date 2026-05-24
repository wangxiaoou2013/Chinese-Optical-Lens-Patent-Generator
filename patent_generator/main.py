"""
Main entry point — parse .zmx → analyze → generate patent document.

Usage:
    python -m patent_generator.main zmx_file/emb1.zmx zmx_file/emb2.zmx ... [--charts] [--format docx] [--output patent.docx]
"""

import os
import sys
import json
import argparse
from pathlib import Path

from .zmx_parser import parse_zmx
from .data_analyzer import analyze
from .patent_writer import generate


def main():
    parser = argparse.ArgumentParser(
        description='从 Zemax .zmx 文件自动生成中国发明专利申请书（支持多实施例）'
    )
    parser.add_argument('zmx_files', nargs='+', help='输入的 .zmx 文件路径（1个或多个实施例）')
    parser.add_argument('--json', action='store_true',
                        help='同时输出解析后的 JSON 数据')
    parser.add_argument('--charts', action='store_true',
                        help='通过 Zemax ZOS-API 生成光学分析图表')
    parser.add_argument('--charts-dir', type=str, default=None,
                        help='图表输出目录（默认与输出文件同目录）')
    parser.add_argument('--format', type=str, default='txt', choices=['txt', 'docx'],
                        help='输出格式: txt (纯文本) 或 docx (Word文档)')
    parser.add_argument('--config', type=str, default=None,
                        help='可选的配置文件 (JSON)')
    parser.add_argument('--output', '-o', type=str, default=None,
                        help='输出文件路径')

    args = parser.parse_args()

    # Auto-detect format from output extension
    fmt = args.format
    if args.output:
        ext = Path(args.output).suffix.lower()
        if ext == '.docx':
            fmt = 'docx'
        elif ext == '.txt':
            fmt = 'txt'

    # Load config
    config = {}
    if args.config:
        with open(args.config, 'r', encoding='utf-8') as f:
            config = json.load(f)

    # Parse and analyze all embodiments
    embodiments = []
    for i, zfile in enumerate(args.zmx_files):
        print(f'[{i + 1}/{len(args.zmx_files)}] 正在处理: {zfile}', file=sys.stderr)

        parsed = parse_zmx(zfile)
        analysis = analyze(parsed)

        fl = analysis.get('focal_length', 0)
        fno = analysis.get('f_number', 0)
        ih = analysis.get('image_height_paraxial', 0)
        ttl = analysis.get('total_track', 0)

        print(f'      EFL={fl:.2f}mm, F/#={fno:.2f}, Y=±{ih:.2f}mm, TTL={ttl:.2f}mm',
              file=sys.stderr)

        embodiments.append((parsed, analysis))

    # Verify same structure across embodiments
    if len(embodiments) > 1:
        base_groups = embodiments[0][0].get('lens_groups', [])
        base_glasses = [g['glasses'] for g in base_groups]
        for i, (p, _) in enumerate(embodiments[1:], 1):
            groups = p.get('lens_groups', [])
            glasses = [g['glasses'] for g in groups]
            if glasses != base_glasses:
                print(f'警告: 实施例{i + 1}的透镜结构与实施例1不同!', file=sys.stderr)

    # Generate charts (optional but recommended for docx)
    all_charts = None
    if args.charts or fmt == 'docx':
        from .zemax_charts import generate_charts
        charts_dir = args.charts_dir
        if not charts_dir:
            if args.output:
                charts_dir = str(Path(args.output).parent / 'charts')
            else:
                charts_dir = 'output/charts'

        print(f'正在生成光学图表...', file=sys.stderr)
        all_charts = []
        for i, (_, analysis) in enumerate(embodiments):
            zfile = args.zmx_files[i]
            emb_dir = os.path.join(charts_dir, f'emb{i + 1}')
            print(f'  实施例{i + 1}:', file=sys.stderr)
            chart_results = generate_charts(zfile, emb_dir,
                                           focal_length=analysis.get('focal_length', 0),
                                           lens_groups=parsed.get('lens_groups'),
                                           lens_table=parsed.get('lens_table'))
            all_charts.append(chart_results)
            for chart_name, chart_path in chart_results.items():
                print(f'    {chart_name}: {chart_path}', file=sys.stderr)

    # Output
    if fmt == 'docx':
        from .docx_writer import generate_docx as gen_docx

        output_path = args.output or 'output/patent.docx'
        gen_docx(embodiments, output_path, config, all_charts)
        print(f'专利文档已保存到: {output_path}', file=sys.stderr)
    else:
        # Plain text output
        print(f'正在生成专利文本...', file=sys.stderr)
        patent_text = generate(embodiments, config)

        if args.output:
            output_path = Path(args.output)
            output_path.write_text(patent_text, encoding='utf-8')
            print(f'专利文本已保存到: {output_path}', file=sys.stderr)
        else:
            sys.stdout.reconfigure(encoding='utf-8')
            print(patent_text)

    # Optional JSON dump
    if args.json:
        json_output = None
        if args.output:
            base = str(Path(args.output).with_suffix(''))
            json_output = base + '.json'
        else:
            json_output = 'patent_data.json'
        all_data = []
        for i, (parsed, analysis) in enumerate(embodiments):
            all_data.append({
                'embodiment': i + 1,
                'system': {k: v for k, v in parsed['system'].items()
                           if isinstance(v, (str, int, float, bool, type(None)))},
                'lens_groups': parsed.get('lens_groups', []),
                'lens_table': parsed.get('lens_table', []),
                'analysis_summary': {
                    'focal_length': analysis.get('focal_length'),
                    'f_number': analysis.get('f_number'),
                    'image_na': analysis.get('image_na'),
                    'total_track': analysis.get('total_track'),
                    'image_height_paraxial': analysis.get('image_height_paraxial'),
                },
            })
        with open(json_output, 'w', encoding='utf-8') as f:
            json.dump(all_data, f, ensure_ascii=False, indent=2, default=str)
        print(f'JSON 数据已保存到: {json_output}', file=sys.stderr)

    print('完成!', file=sys.stderr)


if __name__ == '__main__':
    main()
