"""
Patent text generator — produces a complete Chinese invention patent
specification (说明书) and claims (权利要求书) from parsed & analyzed ZMX data.

Supports multiple embodiments sharing a common lens structure.
"""

from datetime import date
from typing import List, Tuple


def generate(embodiments: List[Tuple[dict, dict]], config: dict = None) -> str:
    """Generate the full patent document from one or more embodiments.

    Args:
        embodiments: List of (parsed, analysis) tuples, one per embodiment.
        config: Optional dict with 'title', 'inventor', 'applicant' keys.
    """
    config = config or {}
    title = config.get('title') or _infer_title(embodiments)

    sections = []
    sections.append(f'一种{title}')
    sections.append('')
    sections.append('【技术领域】')
    sections.append(_tech_field(embodiments))
    sections.append('')
    sections.append('【背景技术】')
    sections.append(_background(embodiments))
    sections.append('')
    sections.append('【发明内容】')
    sections.append(_summary(embodiments))
    sections.append('')
    sections.append('【附图说明】')
    sections.append(_drawing_description(embodiments))
    sections.append('')
    sections.append('【具体实施方式】')
    sections.append(_detailed_description(embodiments))
    sections.append('')
    sections.append('【权利要求书】')
    sections.append(_claims(embodiments))
    sections.append('')
    return '\n'.join(sections)


def _infer_title(embodiments: List[Tuple[dict, dict]]) -> str:
    """Infer a patent title from all embodiments."""
    # Use first embodiment for type inference
    parsed, analysis = embodiments[0]
    fno = analysis.get('f_number', 0)
    na = analysis.get('image_na', 0)
    ih = analysis.get('image_height_paraxial', 0)
    fl = analysis.get('focal_length', 0)
    ratio = ih / fl if fl > 0 else 0

    if na > 0.3:
        lens_type = '大数值孔径'
    elif fno < 3.0:
        lens_type = '大光圈'
    elif ratio > 1.7:
        lens_type = '广角'
    elif ratio > 0.58:
        lens_type = '大视场'
    else:
        lens_type = '高分辨率'

    return f'{lens_type}光学成像镜头'


def _tech_field(embodiments: List[Tuple[dict, dict]]) -> str:
    parsed, analysis = embodiments[0]
    fl = analysis.get('focal_length', 0)
    n_elems = analysis.get('total_elements', 0)

    return (
        f'本发明涉及光学成像技术领域，具体而言，涉及一种光学成像镜头。'
        f'该镜头采用{n_elems}片式光学结构，适用于可见光波段成像，'
        f'可覆盖焦距约{fl:.0f}mm附近焦段。'
    )


def _background(embodiments: List[Tuple[dict, dict]]) -> str:
    parsed, analysis = embodiments[0]
    fl = analysis.get('focal_length', 0)
    fno = analysis.get('f_number', 0)
    n_elems = analysis.get('total_elements', 0)
    n_groups = analysis.get('num_lenses', 0)

    lines = [
        '随着光电成像技术的发展，对光学成像镜头的性能要求不断提高。'
        '在工业检测、科学仪器、安防监控等领域，对镜头同时提出了高分辨率、'
        '低畸变以及紧凑体积的需求。',
        '',
        f'目前市场上焦距约{fl:.0f}mm附近的成像镜头，往往存在以下不足：'
        '镜片数量较多导致系统复杂、体积大、成本高；或者在像差校正方面不够充分，'
        '边缘视场成像质量下降明显。',
        '',
        '因此，需要提供一种结构紧凑、成像质量优异的光学成像镜头，'
        f'采用{n_groups}组{n_elems}片式结构，兼顾良好的像差校正和合理的公差敏感性。',
    ]
    return '\n'.join(lines)


def _summary(embodiments: List[Tuple[dict, dict]]) -> str:
    """Generate invention summary covering all embodiments."""
    parsed0, analysis0 = embodiments[0]
    n_elems = analysis0.get('total_elements', 0)
    n_groups = analysis0.get('num_lenses', 0)
    groups = parsed0.get('lens_groups', [])

    # Collect parameter ranges across all embodiments
    fls = [a.get('focal_length', 0) for _, a in embodiments]
    fnos = [a.get('f_number', 0) for _, a in embodiments]
    ihs = [a.get('image_height_paraxial', 0) for _, a in embodiments]
    ttl_ratios = [a.get('total_track', 0) / max(a.get('focal_length', 1), 1)
                  for _, a in embodiments]
    nas = [a.get('image_na', 0) for _, a in embodiments]

    # Compute fl ratios per group across all embodiments
    fl_ratio_ranges = {}
    for gi_idx, g in enumerate(groups):
        ratios = []
        for p, _ in embodiments:
            pg = p['lens_groups'][gi_idx]
            fl_g = pg.get('focal_length', 0)
            efl = p['system'].get('effective_focal_length', 1)
            if fl_g != 0 and abs(fl_g) != float('inf') and efl > 0:
                ratios.append(abs(fl_g / efl))
        if ratios:
            fl_ratio_ranges[g['group_index']] = (min(ratios), max(ratios))

    lines = []
    lines.append('本发明要解决的技术问题在于，提供一种光学成像镜头，'
                 f'其焦距覆盖{min(fls):.0f}mm至{max(fls):.0f}mm范围，'
                 f'像高覆盖{min(ihs):.1f}mm至{max(ihs):.1f}mm，'
                 f'F数覆盖{min(fnos):.1f}至{max(fnos):.1f}，'
                 '同时实现结构紧凑和高成像质量。')
    lines.append('')

    lines.append('为解决上述技术问题，本发明采用如下技术方案：')
    lines.append(f'一种光学成像镜头，由{n_elems}片透镜组成{n_groups}个透镜组，'
                 '从物方到像方依次包括：')

    for g in groups:
        nd_vals = g.get('n_indices', [])
        vd_vals = g.get('abbes', [])
        nd_range = _fmt_nd(nd_vals)
        vd_range = _fmt_vd(vd_vals)
        shape = g.get('shape', '透镜')
        gi2 = g['group_index']
        if len(g['elements']) == 1:
            lines.append(f'第{gi2}透镜组，为{shape}，折射率nd{nd_range}，阿贝数vd{vd_range}；')
        else:
            lines.append(f'第{gi2}透镜组，为{shape}，折射率nd{nd_range}，阿贝数vd{vd_range}；')

    lines.append('')
    lines.append('其中，所述光学成像镜头满足以下条件式：')

    # Generate cross-embodiment conditional expressions
    for gi, (r_min, r_max) in fl_ratio_ranges.items():
        lo = max(0.3, r_min * 0.7)
        hi = r_max * 1.3
        lines.append(f'    {lo:.2f} < |f_G{gi}/f| < {hi:.2f}，  '
                     f'(第{gi}透镜组焦距与系统焦距之比)')

    ttl_lo = min(ttl_ratios) * 0.85
    ttl_hi = max(ttl_ratios) * 1.15
    lines.append(f'    {ttl_lo:.2f} < TTL/f < {ttl_hi:.2f}，  (光学总长与焦距之比)')

    lines.append(f'    F/# < {max(fnos) * 1.3:.1f}，  (F数)')
    lines.append(f'    Y > {min(ihs) * 0.5:.1f}mm，  (最大像高)')
    lines.append(f'    NA > {min(nas) * 0.8:.4f}，  (像方数值孔径)')

    # Glass Abbe constraints
    for g in groups:
        for i, abbe in enumerate(g.get('abbes', [])):
            lines.append(f'    νd > {abbe * 0.7:.0f}，  （第{g["group_index"]}透镜组的阿贝数）')

    lines.append('')

    # Composite parameter table
    lines.append('不同实施例下，光学系统的参数如下表所示：')
    lines.append('')
    lines.append('┌──────────┬──────────┬──────────┬──────────┬──────────┐')
    lines.append('│ 实施例   │  f(mm)   │   F/#    │ 像高(mm) │ TTL/f    │')
    lines.append('├──────────┼──────────┼──────────┼──────────┼──────────┤')
    for i, (_, a) in enumerate(embodiments):
        fl = a.get('focal_length', 0)
        fno = a.get('f_number', 0)
        ih_v = a.get('image_height_paraxial', 0)
        ttl = a.get('total_track', 0)
        ttl_r = ttl / fl if fl > 0 else 0
        lines.append(f'│ 实施例{i + 1} │ {fl:8.2f} │ {fno:8.2f} │ {ih_v:8.2f} │ {ttl_r:8.3f} │')
    lines.append('└──────────┴──────────┴──────────┴──────────┴──────────┘')
    lines.append('')

    # Beneficial effects
    lines.append('本发明的有益效果在于：')
    lines.append(f'（1）通过{n_groups}组{n_elems}片式的紧凑结构和合理的光焦度分配，'
                 '实现了覆盖多焦段的成像能力。')
    lines.append(f'（2）采用胶合透镜组有效校正了色差和二级光谱，'
                 '在可见光波段实现高分辨率成像。')

    ed = analysis0.get('ed_glass_usage', [])
    if ed:
        ed_nds = [e['nd'] for e in ed]
        ed_vds = [e['vd'] for e in ed]
        ed_nd_range = _fmt_nd(ed_nds)
        ed_vd_range = _fmt_vd(ed_vds)
        lines.append(f'（3）使用超低色散材料（折射率nd{ed_nd_range}，阿贝数νd{ed_vd_range}），'
                     '进一步提升了色差校正效果。')

    lines.append(f'（4）光学总长与焦距之比TTL/f控制在{min(ttl_ratios):.2f}～{max(ttl_ratios):.2f}范围内，'
                 '实现了紧凑型设计。')

    return '\n'.join(lines)


def _drawing_description(embodiments: List[Tuple[dict, dict]]) -> str:
    lines = []
    for i in range(len(embodiments)):
        lines.append(f'图{i + 1}为本发明实施例{i + 1}的光学系统结构示意图。')
    lines.append(f'图{len(embodiments) + 1}为本发明实施例1的调制传递函数（MTF）曲线图。')
    lines.append(f'图{len(embodiments) + 2}为本发明实施例1的像散和畸变曲线图。')
    return '\n'.join(lines)


def _detailed_description(embodiments: List[Tuple[dict, dict]]) -> str:
    """Generate detailed description with all embodiments, using parameter ranges."""
    lines = []
    lines.append('为使本发明的目的、技术方案和优点更加清楚，下面将结合附图对本发明的'
                 '各实施例进行详细的描述。')
    lines.append('')

    # Build cross-embodiment ranges for each lens group
    parsed0 = embodiments[0][0]
    groups = parsed0.get('lens_groups', [])

    group_ranges = []
    for g in groups:
        gi = g['group_index']
        gr = {'group_index': gi, 'shape': g.get('shape', '透镜'),
              'n_elems': len(g['elements'])}

        nd_sets = []       # per-element nd lists across embodiments
        vd_sets = []       # per-element vd lists across embodiments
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

            # Ensure per-element lists aligned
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
    lines.append('各实施例的光学成像镜头均包括沿光轴从物方到像方依次排列的：')
    lines.append('')

    for gr in group_ranges:
        idx = gr['group_index']
        shape = gr['shape']

        # Radius range strings
        if gr['r1s']:
            r1_str = f'曲率半径R在{min(gr["r1s"]):.1f}～{max(gr["r1s"]):.1f}mm' if min(gr['r1s']) != max(gr['r1s']) else f'曲率半径R约{min(gr["r1s"]):.1f}mm'
        else:
            r1_str = '平面'
        if gr['r2s']:
            r2_str = f'R在{min(gr["r2s"]):.1f}～{max(gr["r2s"]):.1f}mm' if min(gr['r2s']) != max(gr['r2s']) else f'R约{min(gr["r2s"]):.1f}mm'
        else:
            r2_str = '平面'

        # Focal length range
        if gr['fls']:
            fl_str = f'焦距在{min(gr["fls"]):.0f}～{max(gr["fls"]):.0f}mm' if min(gr['fls']) != max(gr['fls']) else f'焦距约{min(gr["fls"]):.0f}mm'
        else:
            fl_str = ''

        if gr['n_elems'] == 1:
            nd_range = _fmt_nd(gr['nd_sets'][0])
            vd_range = _fmt_vd(gr['vd_sets'][0])
            lines.append(f'第{idx}透镜组的第1透镜为{shape}，'
                         f'其折射率nd{nd_range}，阿贝数νd{vd_range}，'
                         f'其物侧面{r1_str}，像侧面{r2_str}；'
                         f'该透镜{fl_str}。')
        else:
            # Build list of element labels: "第{idx}透镜组的第1透镜" etc.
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

            # Δnd and Δvd ranges (between adjacent elements)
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
            dnd_str = _fmt_range(dnd_vals, 2)
            dvd_str = _fmt_range(dvd_vals, 0)

            lines.append(f'第{idx}透镜组为胶合{shape}，由{joined_labels}胶合而成。'
                         f'{mat_text}。'
                         f'相邻透镜折射率差Δnd{dnd_str}，阿贝数差Δνd{dvd_str}；'
                         f'该透镜组的物侧面{r1_str}，像侧面{r2_str}；'
                         f'该透镜组{fl_str}。')
        lines.append('')

    lines.append('各实施例中，光阑（STOP）均位于第1透镜组的物方侧。')
    lines.append('')

    # --- Per-embodiment parameters and lens tables ---
    for ei, (parsed, analysis) in enumerate(embodiments):
        emb_num = ei + 1
        lines.append(f'【实施例{emb_num}】')
        lines.append('')

        fl = analysis.get('focal_length', 0)
        fno = analysis.get('f_number', 0)
        ih_v = analysis.get('image_height_paraxial', 0)
        ttl = analysis.get('total_track', 0)
        epd = analysis.get('entrance_pupil_diameter', 0)
        na = analysis.get('image_na', 0)

        lines.append(f'请参阅图{emb_num}，本实施例的光学系统参数如下：')
        lines.append(f'  有效焦距 f = {fl:.2f} mm')
        lines.append(f'  F数 = {fno:.2f}')
        lines.append(f'  像方数值孔径 NA = {na:.4f}')
        lines.append(f'  最大像高 Y = ±{ih_v:.2f} mm')
        lines.append(f'  入瞳直径 EPD = {epd:.1f} mm')
        wd = analysis.get('working_distance', 0)
        if wd > 0:
            lines.append(f'  工作距离（最后镜片顶点至像面）= {wd:.2f} mm')
        lines.append(f'  光学总长 TTL = {ttl:.2f} mm')
        lines.append('')

        wls = parsed.get('active_wavelengths', [])
        wl_str = '、'.join([f'{w["wavelength"]*1000:.1f}nm' for w in wls])
        lines.append(f'工作波段：{wl_str}。')
        lines.append('')

        table = parsed.get('lens_table', [])
        lines.append(f'表{emb_num}  实施例{emb_num}光学系统透镜数据')
        lines.append('┌──────┬─────────────┬─────────────┬──────────┬──────────┐')
        lines.append('│ 表面 │ 曲率半径R   │  厚度/间距  │  折射率  │  阿贝数  │')
        lines.append('│      │   (mm)      │   (mm)      │          │          │')
        lines.append('├──────┼─────────────┼─────────────┼──────────┼──────────┤')

        for row in table:
            sn = row['surface']
            r = row['radius']
            t = row['thickness']
            nd = row['nd']
            vd = row['vd']

            if sn == 'OBJ':
                r_s = '   无限   '
            elif abs(r) < 1e10:
                r_s = f'{r:11.2f}'
            else:
                r_s = '   无限   '

            if sn == 'IMA' or sn == 'OBJ':
                t_s = '    ---    '
            elif t is None or abs(t) > 1e9:
                t_s = '    ---    '
            else:
                t_s = f'{t:11.2f}'

            nd_s = f'{nd:8.1f}' if nd else '    --- '
            vd_s = f'{vd:8.1f}' if vd else '   ---  '

            lines.append(f'│ {sn:>4s} │ {r_s} │ {t_s} │ {nd_s} │ {vd_s} │')

        lines.append('└──────┴─────────────┴─────────────┴──────────┴──────────┘')
        lines.append('')

    # Cross-embodiment summary
    lines.append('【各实施例对比】')
    lines.append('')
    lines.append('以上各实施例采用相同的透镜组结构（相同的光焦度分布和玻璃材料），'
                 '通过调整各曲率半径和厚度实现不同的焦距参数。'
                 '各实施例均满足上述条件式的限定。')
    lines.append('')
    lines.append('以上所述仅为本发明的优选实施例，并非因此限制本发明的专利范围，'
                 '凡是利用本发明说明书内容所作的等效结构变换，或直接或间接运用'
                 '在其他相关的技术领域，均同理包括在本发明的专利保护范围内。')

    return '\n'.join(lines)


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


def _fmt_range(vals: list, decimals: int) -> str:
    """Format a value range string for non-nd/vd values (e.g. Δnd, Δvd)."""
    if not vals:
        return ''
    lo, hi = min(vals), max(vals)
    if abs(lo - hi) < 1e-10:
        return f'约为{lo:.{decimals}f}'
    return f'在{lo:.{decimals}f}～{hi:.{decimals}f}'


def _claims(embodiments: List[Tuple[dict, dict]]) -> str:
    """Generate claims covering all embodiments."""
    parsed0, analysis0 = embodiments[0]
    groups = parsed0.get('lens_groups', [])
    table = parsed0.get('lens_table', [])
    n_elems = analysis0.get('total_elements', 0)
    n_groups = analysis0.get('num_lenses', 0)

    lines = []

    # Collect parameter ranges
    fls = [a.get('focal_length', 0) for _, a in embodiments]
    fnos = [a.get('f_number', 0) for _, a in embodiments]
    ihs = [a.get('image_height_paraxial', 0) for _, a in embodiments]

    # Claim 1 — Independent claim
    lines.append('1. 一种光学成像镜头，其特征在于，从物方到像方依次包括：')

    for g in groups:
        nd_vals = g.get('n_indices', [])
        vd_vals = g.get('abbes', [])
        nd_range = _fmt_nd(nd_vals)
        vd_range = _fmt_vd(vd_vals)
        shape = g.get('shape', '透镜')

        if len(g['elements']) == 1:
            lines.append(
                f'第{g["group_index"]}透镜组，为{shape}，折射率nd{nd_range}，阿贝数vd{vd_range}；'
            )
        else:
            gi_claims = g['group_index']
            lines.append(
                f'第{gi_claims}透镜组，为{shape}，折射率nd{nd_range}，阿贝数vd{vd_range}；'
            )

    lines.append('')
    lines.append(f'所述光学成像镜头的焦距f满足{min(fls):.0f}mm ≤ f ≤ {max(fls):.0f}mm，'
                 f'F数满足{min(fnos):.1f} ≤ F/# ≤ {max(fnos):.1f}。')
    lines.append('')

    claim_num = 2

    # Claim on conditional expressions
    lines.append(f'{claim_num}. 根据权利要求1所述的光学成像镜头，其特征在于，'
                 f'所述光学成像镜头满足以下条件式：')
    claim_num += 1

    # Build cross-embodiment conditional expressions for claims
    groups = parsed0.get('lens_groups', [])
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
            lines.append(f'    {lo:.2f} < |f_G{gi}/f| < {hi:.2f}')

    ttl_ratios_c = [a.get('total_track', 0) / max(a.get('focal_length', 1), 1)
                    for _, a in embodiments]
    lines.append(f'    {min(ttl_ratios_c) * 0.85:.2f} < TTL/f < {max(ttl_ratios_c) * 1.15:.2f}')
    lines.append(f'    F/# < {max(fnos) * 1.3:.1f}')
    lines.append(f'    Y > {min(ihs) * 0.5:.1f}mm')

    for g in groups:
        for i, abbe in enumerate(g.get('abbes', [])):
            lines.append(f'    νd > {abbe * 0.7:.0f}（第{g["group_index"]}透镜组）')
    lines.append('')

    # Claim on lens structure
    lines.append(f'{claim_num}. 根据权利要求1所述的光学成像镜头，其特征在于，'
                 f'所述光学成像镜头由{n_elems}片透镜组成{n_groups}个透镜组。')
    claim_num += 1
    lines.append('')

    # Claim on TTL/f
    ttl_ratios = [a.get('total_track', 0) / max(a.get('focal_length', 1), 1)
                  for _, a in embodiments]
    max_ratio = max(ttl_ratios)
    lines.append(f'{claim_num}. 根据权利要求1所述的光学成像镜头，其特征在于，'
                 f'所述光学成像镜头的光学总长TTL与焦距f满足：TTL/f < {max_ratio + 0.5:.1f}。')
    claim_num += 1
    lines.append('')

    # Claim on image height
    min_ih = min(ihs)
    max_ih = max(ihs)
    lines.append(f'{claim_num}. 根据权利要求1所述的光学成像镜头，其特征在于，'
                 f'所述光学成像镜头的最大像高Y满足：{min_ih * 0.5:.1f}mm < Y < {max_ih * 1.5:.1f}mm。')
    claim_num += 1
    lines.append('')

    # Claim on ED glass
    ed = analysis0.get('ed_glass_usage', [])
    if ed:
        ed_nds = [e['nd'] for e in ed]
        ed_vds = [e['vd'] for e in ed]
        ed_nd_range = _fmt_nd(ed_nds)
        ed_vd_range = _fmt_vd(ed_vds)
        lines.append(f'{claim_num}. 根据权利要求1所述的光学成像镜头，其特征在于，'
                     f'部分透镜采用超低色散玻璃，其折射率nd{ed_nd_range}，'
                     f'阿贝数νd{ed_vd_range}。')
        claim_num += 1
        lines.append('')

    # Claim on wavelength range
    lines.append(f'{claim_num}. 根据权利要求1所述的光学成像镜头，其特征在于，'
                 f'所述光学成像镜头的工作波段覆盖486nm至656nm的可见光范围。')
    claim_num += 1
    lines.append('')

    # Final claim
    lines.append(f'{claim_num}. 根据权利要求1至{claim_num - 1}任一项所述的光学成像镜头，'
                 f'其特征在于，各透镜组的光焦度从物方到像方依次为负、正、正。')

    return '\n'.join(lines)
