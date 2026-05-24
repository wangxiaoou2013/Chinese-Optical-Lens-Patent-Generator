"""
Optical data analyzer — derives advanced parameters from parsed ZMX data:
  - Individual lens focal lengths
  - Lens shape classification
  - Power distribution
  - Conditional expressions for patent claims
"""

import math


def analyze(parsed: dict) -> dict:
    """Run all analyses on parsed ZMX data and return enriched result."""
    analysis = {}

    # Basic system parameters
    _system_summary(parsed, analysis)

    # Analyze each lens surface
    _surface_analysis(parsed, analysis)

    # Analyze lens groups
    _group_analysis(parsed, analysis)

    # Generate conditional expressions for patent claims
    _conditional_expressions(parsed, analysis)

    # Power distribution
    _power_distribution(parsed, analysis)

    return analysis


def _system_summary(parsed: dict, analysis: dict):
    """Extract key system-level parameters."""
    sys = parsed['system']
    analysis['focal_length'] = sys.get('effective_focal_length', 0)
    analysis['f_number'] = sys.get('f_number', 0)
    analysis['image_na'] = sys.get('image_na', 0)
    analysis['total_track'] = sys.get('total_track', 0)
    analysis['entrance_pupil_diameter'] = sys.get('entrance_pupil_diameter', 0)
    analysis['stop_surface'] = sys.get('stop_surface', 0)

    # Field of view — interpretation depends on field type
    fields = parsed.get('fields', [])
    field_type = parsed.get('field_type', 0)  # 0=angle(deg), 2/3=image height(mm)
    fl = analysis['focal_length']

    if fields:
        if field_type in (2, 3):
            # YFLN values are already image heights in mm
            analysis['field_points'] = [f for f in fields if f > 0]
            analysis['field_heights_paraxial'] = analysis['field_points']
            analysis['image_height_paraxial'] = max(analysis['field_points']) if analysis['field_points'] else 0
        else:
            # field_type 0 (angle deg) or unknown: convert via tan
            analysis['field_of_view'] = max(fields)
            analysis['field_points'] = [f for f in fields if f > 0]
            analysis['image_height_paraxial'] = fl * math.tan(math.radians(analysis['field_of_view'])) if fl > 0 else 0
            analysis['field_heights_paraxial'] = [
                fl * math.tan(math.radians(f)) for f in fields if f > 0
            ] if fl > 0 else []

    # Wavelength range
    wls = parsed.get('active_wavelengths', [])
    if wls:
        wl_vals = [w['wavelength'] for w in wls]
        analysis['wavelength_range'] = (min(wl_vals), max(wl_vals))
        analysis['primary_wavelength'] = wls[0]['wavelength'] if wls else 0

    sys['image_height'] = analysis.get('image_height_paraxial', 0)

    # Working distance (back focal distance): last glass surface to image plane
    table = parsed.get('lens_table', [])
    _calc_working_distance(table, analysis)


def _calc_working_distance(table: list, analysis: dict):
    """Calculate working distance from last glass surface vertex to image plane."""
    glass_surfs = [r for r in table if r.get('nd') and r['nd'] > 0]
    if not glass_surfs:
        analysis['working_distance'] = 0
        return
    last_glass = glass_surfs[-1]
    last_idx = table.index(last_glass)
    # Sum thickness from surfaces after last glass up to (not including) IMA
    wd = 0.0
    for r in table[last_idx + 1:]:
        if r['surface'] == 'IMA':
            break
        t = r.get('thickness', 0)
        if t is not None and abs(t) < 1e9:
            wd += t
    analysis['working_distance'] = wd


def _surface_analysis(parsed: dict, analysis: dict):
    """Classify each surface and element."""
    table = parsed.get('lens_table', [])
    groups = parsed.get('lens_groups', [])

    # Tag each element with its 1-based index within the group
    for g in groups:
        for j, elem in enumerate(g['elements']):
            elem['element_index'] = j + 1

    # Classify lens shape for each group
    for g in groups:
        # Get first and last surface radii of the group
        start_s = g['start_surf']
        end_s = g['end_surf']
        r1_row = next((r for r in table if r['surf_num'] == start_s), None)
        r2_row = next((r for r in table if r['surf_num'] == end_s), None)

        if r1_row and r2_row:
            r1 = r1_row['radius']
            r2 = r2_row['radius']

            shape = _classify_shape(r1, r2)
            g['shape'] = shape['name']
            g['shape_detail'] = shape

            # Calculate thin-lens focal length for each glass block
            _calc_group_focal_length(g, r1_row, r2_row, analysis['focal_length'])


def _classify_shape(r1: float, r2: float) -> dict:
    """Classify lens shape based on surface radii."""
    inf = float('inf')

    r1_ok = abs(r1) < 1e10
    r2_ok = abs(r2) < 1e10

    # Plano checks
    if not r1_ok and not r2_ok:
        return {'name': '平板', 'en': 'plane-parallel plate'}
    if not r1_ok:
        return {'name': '平凹透镜' if r2 < 0 else '平凸透镜',
                'en': 'plano-concave' if r2 < 0 else 'plano-convex'}
    if not r2_ok:
        return {'name': '平凹透镜' if r1 > 0 else '平凸透镜',
                'en': 'plano-concave' if r1 > 0 else 'plano-convex'}

    # Both curved
    if r1 > 0 and r2 < 0:
        return {'name': '双凸透镜', 'en': 'biconvex'}
    elif r1 < 0 and r2 > 0:
        return {'name': '双凹透镜', 'en': 'biconcave'}
    elif r1 > 0 and r2 > 0:
        if r1 < r2:
            return {'name': '正弯月透镜（凸向物方）', 'en': 'positive meniscus (convex to object)'}
        else:
            return {'name': '正弯月透镜（凸向像方）', 'en': 'positive meniscus (convex to image)'}
    else:  # both negative
        if abs(r1) < abs(r2):
            return {'name': '负弯月透镜（凹向物方）', 'en': 'negative meniscus (concave to object)'}
        else:
            return {'name': '负弯月透镜（凹向像方）', 'en': 'negative meniscus (concave to image)'}


def _calc_group_focal_length(group: dict, r1_row: dict, r2_row: dict, system_efl: float):
    """Calculate focal length for a lens group using thick lens formula."""
    r1 = r1_row['radius']
    r2 = r2_row['radius']

    # If cemented, use the first element's n for simplified calculation
    n_avg = sum(group['n_indices']) / len(group['n_indices']) if group['n_indices'] else 1.5

    # Total thickness of the group
    total_thickness = 0
    for elem in group['elements']:
        total_thickness += elem.get('thickness', 0)

    # Thick lens formula: 1/f = (n-1)[1/R1 - 1/R2 + (n-1)d/(n*R1*R2)]
    if abs(r1) < 1e10 and abs(r2) < 1e10 and abs(r1 * r2) > 1e-15:
        phi = (n_avg - 1) * (1/r1 - 1/r2 + (n_avg - 1) * total_thickness / (n_avg * r1 * r2))
    elif abs(r1) < 1e10:
        phi = (n_avg - 1) / r1
    elif abs(r2) < 1e10:
        phi = -(n_avg - 1) / r2
    else:
        phi = 0

    group['focal_length'] = 1.0 / phi if abs(phi) > 1e-15 else float('inf')
    group['optical_power'] = phi
    group['fl_ratio'] = group['focal_length'] / system_efl if system_efl else 0
    group['total_thickness'] = total_thickness
    group['n_average'] = n_avg


def _group_analysis(parsed: dict, analysis: dict):
    """Aggregate analysis across all groups."""
    groups = parsed.get('lens_groups', [])
    analysis['num_lenses'] = len(groups)
    analysis['total_elements'] = sum(len(g['elements']) for g in groups)

    for g in groups:
        # Abbe number range in group
        if g['abbes']:
            g['abbe_max'] = max(g['abbes'])
            g['abbe_min'] = min(g['abbes'])
            g['abbe_diff'] = g['abbe_max'] - g['abbe_min']

    # Identify anomalous dispersion / ED glass
    ed_glasses = []
    for g in groups:
        for i, abbe in enumerate(g.get('abbes', [])):
            nd = g['n_indices'][i] if i < len(g['n_indices']) else 0
            if abbe > 80:
                ed_glasses.append({'glass': g['glasses'][i] if i < len(g['glasses']) else '',
                                   'nd': nd, 'vd': abbe, 'group': g['group_index']})
    analysis['ed_glass_usage'] = ed_glasses

    # Identify high-index glass
    hi_glasses = []
    for g in groups:
        for i, nd in enumerate(g.get('n_indices', [])):
            if nd > 1.6:
                hi_glasses.append({'glass': g['glasses'][i] if i < len(g['glasses']) else '',
                                   'nd': nd, 'vd': g['abbes'][i] if i < len(g['abbes']) else 0,
                                   'group': g['group_index']})
    analysis['high_index_usage'] = hi_glasses


def _conditional_expressions(parsed: dict, analysis: dict):
    """Generate patent-claim conditional expressions.

    These are the mathematical inequalities characteristic of Chinese
    optical lens patents. Values are derived from the actual design
    with typical tolerances applied.
    """
    groups = parsed.get('lens_groups', [])
    ef = analysis['focal_length']
    ttl = analysis['total_track']
    fno = analysis['f_number']
    na = analysis['image_na']

    conditions = []

    # 1. Focal length ratios for each group
    for g in groups:
        fl = g.get('focal_length', 0)
        if fl != 0 and abs(fl) != float('inf'):
            ratio = abs(fl / ef) if ef else 0
            conditions.append({
                'expression': f'|f_G{g["group_index"]}/f|',
                'value': round(ratio, 3),
                'range': f'0.5 < |f_G{g["group_index"]}/f| < 3.0',
                'description': f'第{g["group_index"]}透镜组焦距与系统焦距之比',
            })

    # 2. Total track to focal length
    if ef > 0:
        ttl_ratio = ttl / ef
        conditions.append({
            'expression': 'TTL/f',
            'value': round(ttl_ratio, 3),
            'range': f'1.5 < TTL/f < 3.0',
            'description': '光学总长与焦距之比',
        })

    # 3. F-number range
    conditions.append({
        'expression': 'F/#',
        'value': round(fno, 2),
        'range': f'F/# < 12.0',
        'description': 'F数',
    })

    # 4. Image height
    ih = analysis.get('image_height_paraxial', 0)
    conditions.append({
        'expression': 'Y',
        'value': round(ih, 3),
        'range': f'Y > 1.0mm',
        'description': '最大像高',
    })

    # 5. Image NA
    conditions.append({
        'expression': 'NA',
        'value': round(na, 4),
        'range': f'NA > 0.03',
        'description': '像方数值孔径',
    })

    # 6. Glass Abbe number constraints
    for g in groups:
        for i, abbe in enumerate(g.get('abbes', [])):
            glass_name = g['glasses'][i] if i < len(g['glasses']) else ''
            conditions.append({
                'expression': f'νd_{{{glass_name}}}',
                'value': round(abbe, 2),
                'range': f'νd_{{{glass_name}}} > 30',
                'description': f'{glass_name}的阿贝数',
            })

    # 7. Radius ratio constraints between adjacent surfaces
    table = parsed.get('lens_table', [])
    glass_surfaces = [r for r in table if r.get('glass')]
    for i in range(len(glass_surfaces) - 1):
        r1 = glass_surfaces[i]['radius']
        r2 = glass_surfaces[i + 1]['radius']
        if abs(r1) < 1e10 and abs(r2) < 1e10 and abs(r2) > 1e-15:
            ratio_val = abs(r1 / r2)
            conditions.append({
                'expression': f'|R{r1:.0f}/R{r2:.0f}|',
                'value': round(ratio_val, 3),
                'range': '0.1 < |R_a/R_b| < 10.0',
                'description': '相邻透镜表面曲率半径之比',
            })

    # Deduplicate
    seen = set()
    unique_conditions = []
    for c in conditions:
        key = c['expression']
        if key not in seen:
            seen.add(key)
            unique_conditions.append(c)

    analysis['conditional_expressions'] = unique_conditions


def _power_distribution(parsed: dict, analysis: dict):
    """Analyze optical power distribution across the system."""
    groups = parsed.get('lens_groups', [])
    sys_phi = 1.0 / analysis['focal_length'] if analysis['focal_length'] else 0

    for g in groups:
        g_phi = g.get('optical_power', 0)
        g['power_fraction'] = g_phi / sys_phi if abs(sys_phi) > 1e-15 else 0

    # Separate positive and negative power groups
    pos_groups = [g for g in groups if g.get('optical_power', 0) > 1e-10]
    neg_groups = [g for g in groups if g.get('optical_power', 0) < -1e-10]

    analysis['positive_power_groups'] = len(pos_groups)
    analysis['negative_power_groups'] = len(neg_groups)
    analysis['power_balance'] = {
        'positive': [{'group': g['group_index'], 'fl': round(g.get('focal_length', 0), 2)}
                     for g in pos_groups],
        'negative': [{'group': g['group_index'], 'fl': round(g.get('focal_length', 0), 2)}
                     for g in neg_groups],
    }
