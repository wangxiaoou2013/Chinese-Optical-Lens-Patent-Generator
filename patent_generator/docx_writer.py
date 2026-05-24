"""
DOCX patent writer — generates a formatted .docx patent document with
embedded optical analysis charts.

Mirrors patent_writer.py logic but outputs a Word document with proper
tables, headings, and embedded images.
"""

import os
from datetime import date
from typing import List, Tuple, Dict, Optional

from docx import Document
from docx.shared import Inches, Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.section import WD_ORIENT
from docx.oxml.ns import qn


# ── Chart name → Chinese label mapping ──────────────────────────────
CHART_LABELS = {
    '2D_layout':      '光学系统结构示意图',
    'MTF':            '调制传递函数（MTF）曲线图',
    'wavefront_rms':  'RMS波前差-像高图',
    'field_curv':     '场曲图',
    'distortion':     '畸变图',
    'dispersion':     '色焦移图',
}


def _get_config_keys(charts: dict, base_name: str) -> list:
    """Get sorted list of keys matching base_name or base_name_cfgN."""
    keys = []
    for k in charts:
        if k == base_name or k.startswith(f'{base_name}_cfg'):
            keys.append(k)
    keys.sort()
    return keys


def generate_docx(
    embodiments: List[Tuple[dict, dict]],
    output_path: str,
    config: dict = None,
    all_charts: List[Dict[str, str]] = None,
) -> str:
    """Generate a .docx patent document.

    Args:
        embodiments: List of (parsed, analysis) tuples.
        output_path: Path for the .docx file.
        config: Optional dict with 'title', 'inventor', 'applicant'.
        all_charts: Optional list of {chart_name: filepath} per embodiment.
                    e.g. [{'2D_layout': 'path/emb1/layout.png', ...}, ...]

    Returns the output_path.
    """
    config = config or {}
    doc = Document()

    # Page setup
    section = doc.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    section.left_margin = Cm(3.18)
    section.right_margin = Cm(3.18)

    style = doc.styles['Normal']
    style.font.size = Pt(12)
    style.font.name = '宋体'
    style.element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    style.paragraph_format.line_spacing = 1.5

    parsed0, analysis0 = embodiments[0]
    title = config.get('title') or _infer_title(embodiments)

    # ── Title ──
    _add_title(doc, f'一种{title}')

    # ── Technical Field ──
    _add_section_heading(doc, '技术领域')
    fl = analysis0.get('focal_length', 0)
    n_elems = analysis0.get('total_elements', 0)
    _add_para(doc, f'本发明涉及光学成像技术领域，具体而言，涉及一种光学成像镜头。'
                   f'该镜头采用{n_elems}片式光学结构，适用于可见光波段成像，'
                   f'可覆盖焦距约{fl:.0f}mm附近焦段。')

    # ── Background ──
    _add_section_heading(doc, '背景技术')
    _add_para(doc, '随着光电成像技术的发展，对光学成像镜头的性能要求不断提高。'
                   '在工业检测、科学仪器、安防监控等领域，对镜头同时提出了高分辨率、'
                   '低畸变以及紧凑体积的需求。')
    fno0 = analysis0.get('f_number', 0)
    n_groups = analysis0.get('num_lenses', 0)
    _add_para(doc, f'目前市场上焦距约{fl:.0f}mm附近的成像镜头，往往存在以下不足：'
                   '镜片数量较多导致系统复杂、体积大、成本高；或者在像差校正方面不够充分，'
                   '边缘视场成像质量下降明显。')
    _add_para(doc, f'因此，需要提供一种结构紧凑、成像质量优异的光学成像镜头，'
                   f'采用{n_groups}组{n_elems}片式结构，兼顾良好的像差校正和合理的公差敏感性。')

    # ── Summary ──
    _add_section_heading(doc, '发明内容')
    _write_summary(doc, embodiments)

    # ── Drawing Description ──
    _add_section_heading(doc, '附图说明')
    _write_drawing_description(doc, embodiments, all_charts)

    # ── Detailed Description ──
    _add_section_heading(doc, '具体实施方式')
    _write_detailed_description(doc, embodiments, all_charts)

    # ── Claims ──
    _add_section_heading(doc, '权利要求书')
    _write_claims(doc, embodiments)

    doc.save(output_path)
    return output_path


# ── Helpers ──────────────────────────────────────────────────────────

def _infer_title(embodiments):
    parsed, analysis = embodiments[0]
    fno = analysis.get('f_number', 0)
    na = analysis.get('image_na', 0)
    ih = analysis.get('image_height_paraxial', 0)
    fl = analysis.get('focal_length', 0)
    ratio = ih / fl if fl > 0 else 0
    if na > 0.3:
        return '大数值孔径光学成像镜头'
    elif fno < 3.0:
        return '大光圈光学成像镜头'
    elif ratio > 1.7:
        return '广角光学成像镜头'
    elif ratio > 0.58:
        return '大视场光学成像镜头'
    else:
        return '高分辨率光学成像镜头'


def _add_title(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(text)
    run.font.size = Pt(16)
    run.font.bold = True
    run.font.name = '黑体'


def _add_section_heading(doc, text):
    p = doc.add_paragraph()
    run = p.add_run(f'【{text}】')
    run.font.size = Pt(14)
    run.font.bold = True
    run.font.name = '黑体'


def _add_para(doc, text, indent=True):
    p = doc.add_paragraph()
    if indent:
        p.paragraph_format.first_line_indent = Pt(24)
    run = p.add_run(text)
    run.font.size = Pt(12)
    run.font.name = '宋体'
    return p


def _add_figure(doc, image_path: str, label: str, width_inches: float = 5.5):
    """Add a figure with centered image and caption."""
    if not image_path or not os.path.exists(image_path):
        _add_para(doc, f'[图表缺失: {label}]')
        return

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    try:
        run = p.add_run()
        run.add_picture(image_path, width=Inches(width_inches))
    except Exception:
        _add_para(doc, f'[无法加载图表: {label}]')
        return

    # Caption
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = cap.add_run(label)
    run.font.size = Pt(10)
    run.font.name = '宋体'
    run.font.color.rgb = RGBColor(80, 80, 80)


def _add_table(doc, headers: list, rows: list, col_widths: list = None):
    """Add a formatted table."""
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = 'Table Grid'
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    # Header row
    for j, h in enumerate(headers):
        cell = table.rows[0].cells[j]
        cell.text = h
        for p in cell.paragraphs:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in p.runs:
                run.font.size = Pt(9)
                run.font.bold = True

    # Data rows
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = table.rows[i + 1].cells[j]
            cell.text = str(val) if val is not None else '---'
            for p in cell.paragraphs:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in p.runs:
                    run.font.size = Pt(9)

    if col_widths:
        for i, w in enumerate(col_widths):
            for row in table.rows:
                row.cells[i].width = Cm(w)

    doc.add_paragraph()  # spacing


# ── Sections ─────────────────────────────────────────────────────────

def _write_summary(doc, embodiments):
    parsed0, analysis0 = embodiments[0]
    n_elems = analysis0.get('total_elements', 0)
    n_groups = analysis0.get('num_lenses', 0)
    groups = parsed0.get('lens_groups', [])

    fls = [a.get('focal_length', 0) for _, a in embodiments]
    fnos = [a.get('f_number', 0) for _, a in embodiments]
    ihs = [a.get('image_height_paraxial', 0) for _, a in embodiments]
    ttl_ratios = [a.get('total_track', 0) / max(a.get('focal_length', 1), 1)
                  for _, a in embodiments]
    nas = [a.get('image_na', 0) for _, a in embodiments]

    _add_para(doc, f'本发明要解决的技术问题在于，提供一种光学成像镜头，'
                   f'其焦距覆盖{min(fls):.0f}mm至{max(fls):.0f}mm范围，'
                   f'像高覆盖{min(ihs):.1f}mm至{max(ihs):.1f}mm，'
                   f'F数覆盖{min(fnos):.1f}至{max(fnos):.1f}，'
                   '同时实现结构紧凑和高成像质量。')

    _add_para(doc, '为解决上述技术问题，本发明采用如下技术方案：')
    _add_para(doc, f'一种光学成像镜头，由{n_elems}片透镜组成{n_groups}个透镜组，'
                   '从物方到像方依次包括：')

    for g in groups:
        shape = g.get('shape', '透镜')
        gi2 = g['group_index']
        nd_vals = g.get('n_indices', [])
        vd_vals = g.get('abbes', [])
        nd_range = _fmt_nd(nd_vals)
        vd_range = _fmt_vd(vd_vals)
        if len(g['elements']) == 1:
            _add_para(doc, f'第{gi2}透镜组，为{shape}，折射率nd{nd_range}，阿贝数vd{vd_range}；')
        else:
            _add_para(doc, f'第{gi2}透镜组，为{shape}，折射率nd{nd_range}，阿贝数vd{vd_range}；')

    _add_para(doc, '其中，所述光学成像镜头满足以下条件式：', indent=False)

    # Conditional expressions
    for g in groups:
        gi = g['group_index']
        ratios = []
        for p, _ in embodiments:
            pg = p['lens_groups'][gi - 1]
            fl_g = pg.get('focal_length', 0)
            efl = p['system'].get('effective_focal_length', 1)
            if fl_g != 0 and abs(fl_g) != float('inf') and efl > 0:
                ratios.append(abs(fl_g / efl))
        if ratios:
            lo = max(0.3, min(ratios) * 0.7)
            hi = max(ratios) * 1.3
            _add_para(doc, f'{lo:.2f} ＜ |f_G{gi}/f| ＜ {hi:.2f}（第{gi}透镜组焦距与系统焦距之比）',
                      indent=False)

    _add_para(doc, f'{min(ttl_ratios) * 0.85:.2f} ＜ TTL/f ＜ {max(ttl_ratios) * 1.15:.2f}'
                   '（光学总长与焦距之比）', indent=False)
    _add_para(doc, f'F/# ＜ {max(fnos) * 1.3:.1f}（F数）', indent=False)
    _add_para(doc, f'Y ＞ {min(ihs) * 0.5:.1f}mm（最大像高）', indent=False)
    _add_para(doc, f'NA ＞ {min(nas) * 0.8:.4f}（像方数值孔径）', indent=False)

    for g in groups:
        for i, abbe in enumerate(g.get('abbes', [])):
            _add_para(doc, f'νd ＞ {abbe * 0.7:.0f}（第{g["group_index"]}透镜组的阿贝数）', indent=False)

    # Parameter table
    _add_para(doc, '不同实施例下，光学系统的参数如下表所示：', indent=False)
    headers = ['实施例', 'f (mm)', 'F/#', '像高 (mm)', 'TTL/f']
    rows = []
    for i, (_, a) in enumerate(embodiments):
        fl_v = a.get('focal_length', 0)
        fno_v = a.get('f_number', 0)
        ih_v = a.get('image_height_paraxial', 0)
        ttl_v = a.get('total_track', 0)
        rows.append([
            f'实施例{i + 1}',
            f'{fl_v:.2f}',
            f'{fno_v:.2f}',
            f'{ih_v:.2f}',
            f'{ttl_v / fl_v:.3f}' if fl_v > 0 else '---',
        ])
    _add_table(doc, headers, rows, [3, 3, 2.5, 2.5, 3])

    # Benefits
    _add_para(doc, '本发明的有益效果在于：', indent=False)
    _add_para(doc, f'（1）通过{n_groups}组{n_elems}片式的紧凑结构和合理的光焦度分配，'
                   '实现了覆盖多焦段的成像能力。')
    _add_para(doc, '（2）采用胶合透镜组有效校正了色差和二级光谱，在可见光波段实现高分辨率成像。')
    ed = analysis0.get('ed_glass_usage', [])
    if ed:
        ed_nds = [e.get('nd', 0) for e in ed if e.get('nd')]
        ed_vds = [e.get('vd', 0) for e in ed if e.get('vd')]
        if ed_nds and ed_vds:
            ed_nd_range = _fmt_nd(ed_nds)
            ed_vd_range = _fmt_vd(ed_vds)
            _add_para(doc, f'（3）部分透镜采用超低色散材料（折射率nd{ed_nd_range}，'
                           f'阿贝数vd{ed_vd_range}），进一步提升了色差校正效果。')
        else:
            _add_para(doc, '（3）部分透镜采用超低色散材料，进一步提升了色差校正效果。')
    _add_para(doc, f'（4）光学总长与焦距之比TTL/f控制在{min(ttl_ratios):.2f}～{max(ttl_ratios):.2f}范围内，'
                   '实现了紧凑型设计。')


def _write_drawing_description(doc, embodiments, all_charts):
    n_emb = len(embodiments)
    fig_num = 1

    # Description text for 2D layouts
    for i in range(n_emb):
        _add_para(doc, f'图{fig_num}为本发明实施例{i + 1}的光学系统结构示意图。', indent=False)
        fig_num += 1

    # Insert 2D layout charts
    if all_charts:
        for i in range(n_emb):
            charts = all_charts[i] if i < len(all_charts) else {}
            layout_path = charts.get('2D_layout')
            if layout_path:
                _add_figure(doc, layout_path, f'图{i + 1} 实施例{i + 1}光学系统结构示意图')

    # MTF
    _add_para(doc, f'图{fig_num}为本发明实施例1的调制传递函数（MTF）曲线图。', indent=False)
    if all_charts and all_charts[0].get('MTF'):
        _add_figure(doc, all_charts[0]['MTF'],
                     f'图{fig_num} 实施例1 MTF曲线图')
    fig_num += 1

    # Wavefront RMS (per-config for multi-config systems)
    if all_charts and all_charts[0]:
        wf_keys = _get_config_keys(all_charts[0], 'wavefront_rms')
        if len(wf_keys) == 1:
            _add_para(doc, f'图{fig_num}为本发明实施例1的RMS波前差随像高变化图。', indent=False)
            if wf_keys[0] in all_charts[0]:
                _add_figure(doc, all_charts[0][wf_keys[0]],
                             f'图{fig_num} 实施例1 RMS波前差-像高图')
            fig_num += 1
        else:
            for wk in wf_keys:
                _add_para(doc, f'图{fig_num}为本发明实施例1的RMS波前差随像高变化图。', indent=False)
                if wk in all_charts[0]:
                    _add_figure(doc, all_charts[0][wk],
                                 f'图{fig_num} 实施例1 RMS波前差-像高图')
                fig_num += 1

    # Field curvature
    _add_para(doc, f'图{fig_num}为本发明实施例1的场曲图。', indent=False)
    if all_charts and all_charts[0].get('field_curv'):
        _add_figure(doc, all_charts[0]['field_curv'],
                     f'图{fig_num} 实施例1 场曲图')
    fig_num += 1

    # Distortion
    _add_para(doc, f'图{fig_num}为本发明实施例1的畸变图。', indent=False)
    if all_charts and all_charts[0].get('distortion'):
        _add_figure(doc, all_charts[0]['distortion'],
                     f'图{fig_num} 实施例1 畸变图')
    fig_num += 1

    # Chromatic focal shift
    _add_para(doc, f'图{fig_num}为本发明实施例1的色焦移图。', indent=False)
    if all_charts and all_charts[0].get('dispersion'):
        _add_figure(doc, all_charts[0]['dispersion'],
                     f'图{fig_num} 实施例1 色焦移图')


def _fmt_nd(vals: list) -> str:
    """Format nd range with ±0.2 expansion."""
    if not vals:
        return ''
    avg = sum(vals) / len(vals)
    lo = max(0, avg - 0.2)
    hi = avg + 0.2
    return f'在{lo:.1f}～{hi:.1f}'


def _fmt_vd(vals: list) -> str:
    """Format vd range with ±10 expansion, or >80 for high Abbe numbers."""
    if not vals:
        return ''
    avg = sum(vals) / len(vals)
    if avg > 80:
        return '> 80'
    lo = max(0, avg - 10)
    hi = avg + 10
    return f'在{lo:.0f}～{hi:.0f}'


def _fmt_range_ndvd(vals: list, decimals: int) -> str:
    """Format a value range string for non-nd/vd values (e.g. Δnd, Δvd)."""
    if not vals:
        return ''
    lo, hi = min(vals), max(vals)
    if abs(lo - hi) < 1e-10:
        return f'约为{lo:.{decimals}f}'
    return f'在{lo:.{decimals}f}～{hi:.{decimals}f}'


def _write_detailed_description(doc, embodiments, all_charts):
    _add_para(doc, '为使本发明的目的、技术方案和优点更加清楚，下面将结合附图对本发明的'
                   '各实施例进行详细的描述。')

    # --- Build cross-embodiment ranges for each lens group ---
    parsed0 = embodiments[0][0]
    groups = parsed0.get('lens_groups', [])

    group_ranges = []
    for g in groups:
        gi = g['group_index']
        gr = {'group_index': gi, 'shape': g.get('shape', '透镜'),
              'n_elems': len(g['elements'])}

        nd_sets = []
        vd_sets = []
        fls = []
        r1s = []
        r2s = []

        for p, _ in embodiments:
            pg = p['lens_groups'][gi - 1]
            table = p.get('lens_table', [])
            nds = pg.get('n_indices', [])
            vds = pg.get('abbes', [])
            fl_g = pg.get('focal_length', 0)

            if abs(fl_g) != float('inf') and fl_g != 0:
                fls.append(fl_g)

            s_start = next((r for r in table if r['surf_num'] == pg['start_surf']), None)
            s_end = next((r for r in table if r['surf_num'] == pg['end_surf']), None)
            if s_start and abs(s_start['radius']) < 1e10:
                r1s.append(s_start['radius'])
            if s_end and abs(s_end['radius']) < 1e10:
                r2s.append(s_end['radius'])

            while len(nd_sets) < len(nds):
                nd_sets.append([])
            while len(vd_sets) < len(vds):
                vd_sets.append([])
            for ei2 in range(len(nds)):
                nd_sets[ei2].append(nds[ei2])
            for ei2 in range(len(vds)):
                vd_sets[ei2].append(vds[ei2])

        gr['nd_sets'] = nd_sets
        gr['vd_sets'] = vd_sets
        gr['fls'] = fls
        gr['r1s'] = r1s
        gr['r2s'] = r2s
        group_ranges.append(gr)

    # --- Unified lens structure description ---
    _add_para(doc, '各实施例的光学成像镜头均包括沿光轴从物方到像方依次排列的：')

    for gr in group_ranges:
        idx = gr['group_index']
        shape = gr['shape']

        if gr['r1s']:
            r1_str = f'曲率半径R约{min(gr["r1s"]):.1f}mm' if abs(min(gr['r1s']) - max(gr['r1s'])) < 1e-10 else f'曲率半径R在{min(gr["r1s"]):.1f}～{max(gr["r1s"]):.1f}mm'
        else:
            r1_str = '平面'
        if gr['r2s']:
            r2_str = f'R约{min(gr["r2s"]):.1f}mm' if abs(min(gr['r2s']) - max(gr['r2s'])) < 1e-10 else f'R在{min(gr["r2s"]):.1f}～{max(gr["r2s"]):.1f}mm'
        else:
            r2_str = '平面'

        if gr['fls']:
            fl_str = f'焦距约{min(gr["fls"]):.0f}mm' if min(gr['fls']) == max(gr['fls']) else f'焦距在{min(gr["fls"]):.0f}～{max(gr["fls"]):.0f}mm'
        else:
            fl_str = ''

        if gr['n_elems'] == 1:
            nd_range = _fmt_nd(gr['nd_sets'][0])
            vd_range = _fmt_vd(gr['vd_sets'][0])
            _add_para(doc, f'第{idx}透镜组的第1透镜为{shape}，'
                           f'其折射率nd{nd_range}，阿贝数νd{vd_range}，'
                           f'其物侧面{r1_str}，像侧面{r2_str}；'
                           f'该透镜{fl_str}。')
        else:
            elem_labels = []
            for ei2 in range(gr['n_elems']):
                elem_labels.append(f'第{idx}透镜组的第{ei2 + 1}透镜')
            joined_labels = '、'.join(elem_labels)

            parts = []
            for ei2 in range(gr['n_elems']):
                nd_r = _fmt_nd(gr['nd_sets'][ei2])
                vd_r = _fmt_vd(gr['vd_sets'][ei2])
                parts.append(f'{elem_labels[ei2]}的折射率nd{nd_r}，阿贝数νd{vd_r}')
            mat_text = '；'.join(parts)

            dnd_vals = []
            dvd_vals = []
            n_emb = len(embodiments)
            for emb_i in range(n_emb):
                if gr['n_elems'] >= 2:
                    n0 = gr['nd_sets'][0][emb_i] if emb_i < len(gr['nd_sets'][0]) else 0
                    n1 = gr['nd_sets'][1][emb_i] if emb_i < len(gr['nd_sets'][1]) else 0
                    v0 = gr['vd_sets'][0][emb_i] if emb_i < len(gr['vd_sets'][0]) else 0
                    v1 = gr['vd_sets'][1][emb_i] if emb_i < len(gr['vd_sets'][1]) else 0
                    dnd_vals.append(abs(n0 - n1))
                    dvd_vals.append(abs(v0 - v1))
            dnd_str = _fmt_range_ndvd(dnd_vals, 2)
            dvd_str = _fmt_range_ndvd(dvd_vals, 0)

            _add_para(doc, f'第{idx}透镜组为胶合{shape}，由{joined_labels}胶合而成。'
                           f'{mat_text}。'
                           f'相邻透镜折射率差Δnd{dnd_str}，阿贝数差Δνd{dvd_str}；'
                           f'该透镜组的物侧面{r1_str}，像侧面{r2_str}；'
                           f'该透镜组{fl_str}。')

    _add_para(doc, '各实施例中，光阑（STOP）均位于第1透镜组的物方侧。')

    # --- Per-embodiment sections ---
    for ei, (parsed, analysis) in enumerate(embodiments):
        emb_num = ei + 1
        doc.add_paragraph()
        _add_section_heading(doc, f'实施例{emb_num}')

        fl_v = analysis.get('focal_length', 0)
        fno_v = analysis.get('f_number', 0)
        ih_v = analysis.get('image_height_paraxial', 0)
        ttl_v = analysis.get('total_track', 0)
        epd_v = analysis.get('entrance_pupil_diameter', 0)
        na_v = analysis.get('image_na', 0)

        _add_para(doc, f'请参阅图{emb_num}，本实施例的光学系统参数如下：', indent=False)
        _add_para(doc, f'有效焦距 f = {fl_v:.2f} mm')
        _add_para(doc, f'F数 = {fno_v:.2f}')
        _add_para(doc, f'像方数值孔径 NA = {na_v:.4f}')
        _add_para(doc, f'最大像高 Y = ±{ih_v:.2f} mm')
        _add_para(doc, f'入瞳直径 EPD = {epd_v:.1f} mm')
        wd_v = analysis.get('working_distance', 0)
        if wd_v > 0:
            _add_para(doc, f'工作距离（最后镜片顶点至像面）= {wd_v:.2f} mm')
        _add_para(doc, f'光学总长 TTL = {ttl_v:.2f} mm')

        wls = parsed.get('active_wavelengths', [])
        wl_str = '、'.join([f'{w["wavelength"]*1000:.1f}nm' for w in wls])
        _add_para(doc, f'工作波段：{wl_str}。')

        table = parsed.get('lens_table', [])
        _add_para(doc, f'表{emb_num}  实施例{emb_num}光学系统透镜数据', indent=False)
        headers = ['表面', '曲率半径R (mm)', '厚度/间距 (mm)', '折射率', '阿贝数']
        rows = []
        for row in table:
            sn = row['surface']
            r = row['radius']
            t = row['thickness']
            nd_v = row['nd']
            vd_v = row['vd']

            if sn in ('OBJ', 'IMA'):
                r_s = '无限'
            elif abs(r) < 1e10:
                r_s = f'{r:.2f}'
            else:
                r_s = 'INFINITY'

            if sn in ('OBJ', 'IMA'):
                t_s = '---'
            elif t is None or abs(t) > 1e9:
                t_s = '---'
            else:
                t_s = f'{t:.2f}'

            nd_s = f'{nd_v:.1f}' if nd_v else '---'
            vd_s = f'{vd_v:.1f}' if vd_v else '---'

            rows.append([sn, r_s, t_s, nd_s, vd_s])

        _add_table(doc, headers, rows, [2.0, 3.5, 3.0, 2.0, 2.0])

        # Insert per-embodiment charts
        if all_charts and ei < len(all_charts):
            charts = all_charts[ei]
            n_emb = len(embodiments)
            wf_count = max(len(_get_config_keys(charts, 'wavefront_rms')), 1)
            base_fig = n_emb + 1 + wf_count + 1

            fc_path = charts.get('field_curv')
            dist_path = charts.get('distortion')
            disp_path = charts.get('dispersion')

            if fc_path:
                _add_figure(doc, fc_path, f'图{base_fig}  实施例{emb_num} 场曲图')
            if dist_path:
                _add_figure(doc, dist_path, f'图{base_fig + 1}  实施例{emb_num} 畸变图')
            if disp_path:
                _add_figure(doc, disp_path, f'图{base_fig + 2}  实施例{emb_num} 色焦移图')

    # Cross-embodiment summary
    _add_section_heading(doc, '各实施例对比')
    _add_para(doc, '以上各实施例采用相同的透镜组结构（相同的光焦度分布和玻璃材料），'
                   '通过调整各曲率半径和厚度实现不同的焦距参数。各实施例均满足上述条件式的限定。')
    _add_para(doc, '以上所述仅为本发明的优选实施例，并非因此限制本发明的专利范围，'
                   '凡是利用本发明说明书内容所作的等效结构变换，或直接或间接运用'
                   '在其他相关的技术领域，均同理包括在本发明的专利保护范围内。')


def _write_claims(doc, embodiments):
    parsed0, analysis0 = embodiments[0]
    groups = parsed0.get('lens_groups', [])
    n_elems = analysis0.get('total_elements', 0)
    n_groups = analysis0.get('num_lenses', 0)

    fls = [a.get('focal_length', 0) for _, a in embodiments]
    fnos = [a.get('f_number', 0) for _, a in embodiments]
    ihs = [a.get('image_height_paraxial', 0) for _, a in embodiments]

    # Claim 1
    _add_para(doc, '1. 一种光学成像镜头，其特征在于，从物方到像方依次包括：')
    for g in groups:
        shape = g.get('shape', '透镜')
        nd_vals = g.get('n_indices', [])
        vd_vals = g.get('abbes', [])
        nd_range = _fmt_nd(nd_vals)
        vd_range = _fmt_vd(vd_vals)
        if len(g['elements']) == 1:
            _add_para(doc, f'第{g["group_index"]}透镜组，为{shape}，折射率nd{nd_range}，阿贝数vd{vd_range}；')
        else:
            _add_para(doc, f'第{g["group_index"]}透镜组，为{shape}，折射率nd{nd_range}，阿贝数vd{vd_range}；')
    _add_para(doc, f'所述光学成像镜头的焦距f满足{min(fls):.0f}mm ≤ f ≤ {max(fls):.0f}mm，'
                   f'F数满足{min(fnos):.1f} ≤ F/# ≤ {max(fnos):.1f}。')

    # Claim 2
    _add_para(doc, '2. 根据权利要求1所述的光学成像镜头，其特征在于，所述光学成像镜头满足以下条件式：')
    for g in groups:
        gi = g['group_index']
        ratios = []
        for p, _ in embodiments:
            pg = p['lens_groups'][gi - 1]
            fl_g = pg.get('focal_length', 0)
            efl = p['system'].get('effective_focal_length', 1)
            if fl_g != 0 and abs(fl_g) != float('inf') and efl > 0:
                ratios.append(abs(fl_g / efl))
        if ratios:
            lo = max(0.3, min(ratios) * 0.7)
            hi = max(ratios) * 1.3
            _add_para(doc, f'    {lo:.2f} ＜ |f_G{gi}/f| ＜ {hi:.2f}')

    ttl_ratios_c = [a.get('total_track', 0) / max(a.get('focal_length', 1), 1)
                    for _, a in embodiments]
    _add_para(doc, f'    {min(ttl_ratios_c) * 0.85:.2f} ＜ TTL/f ＜ {max(ttl_ratios_c) * 1.15:.2f}')
    _add_para(doc, f'    F/# ＜ {max(fnos) * 1.3:.1f}')
    _add_para(doc, f'    Y ＞ {min(ihs) * 0.5:.1f}mm')
    for g in groups:
        for i, abbe in enumerate(g.get('abbes', [])):
            _add_para(doc, f'    νd ＞ {abbe * 0.7:.0f}（第{g["group_index"]}透镜组）')

    # Claims 3-8
    _add_para(doc, f'3. 根据权利要求1所述的光学成像镜头，其特征在于，'
                   f'所述光学成像镜头由{n_elems}片透镜组成{n_groups}个透镜组。')

    max_ratio = max(ttl_ratios_c)
    _add_para(doc, f'4. 根据权利要求1所述的光学成像镜头，其特征在于，'
                   f'所述光学成像镜头的光学总长TTL与焦距f满足：TTL/f ＜ {max_ratio + 0.5:.1f}。')

    _add_para(doc, f'5. 根据权利要求1所述的光学成像镜头，其特征在于，'
                   f'所述光学成像镜头的最大像高Y满足：'
                   f'{min(ihs) * 0.5:.1f}mm ＜ Y ＜ {max(ihs) * 1.5:.1f}mm。')

    ed = analysis0.get('ed_glass_usage', [])
    if ed:
        ed_nds = [e['nd'] for e in ed]
        ed_vds = [e['vd'] for e in ed]
        ed_nd_range = _fmt_nd(ed_nds)
        ed_vd_range = _fmt_vd(ed_vds)
        _add_para(doc, f'6. 根据权利要求1所述的光学成像镜头，其特征在于，'
                       f'部分透镜采用超低色散玻璃，其折射率nd{ed_nd_range}，'
                       f'阿贝数νd{ed_vd_range}。')

    _add_para(doc, f'7. 根据权利要求1所述的光学成像镜头，其特征在于，'
                   f'所述光学成像镜头的工作波段覆盖486nm至656nm的可见光范围。')

    _add_para(doc, f'8. 根据权利要求1至7任一项所述的光学成像镜头，'
                   f'其特征在于，各透镜组的光焦度从物方到像方依次为负、正、正。')
