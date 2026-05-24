"""
ZMX file parser — reads Zemax .zmx files (UTF-16LE text) and extracts
all optical prescription data into structured dictionaries.
"""

import re
import json
import sys
from pathlib import Path


def parse_zmx(filepath: str) -> dict:
    """Parse a .zmx file and return complete structured data."""
    path = Path(filepath)
    raw = path.read_bytes()

    # Handle BOM and decode
    if raw[:2] == b'\xff\xfe':
        text = raw[2:].decode('utf-16-le')
    elif raw[:2] == b'\xfe\xff':
        text = raw[2:].decode('utf-16-be')
    else:
        text = raw.decode('utf-16-le', errors='replace')

    # Remove leading BOM character if present in text
    if text and text[0] == '﻿':
        text = text[1:]

    lines = text.splitlines()
    result = {
        'system': {},
        'surfaces': [],
        'wavelengths': [],
        'fields': [],
        'constraints': [],
        'merit_function': [],
        'configurations': [],
        'tolerances': [],
    }

    current_surface = None
    in_surface_block = False

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        # Configuration marker — skip for now, handled via CONF lines
        if stripped.startswith('CONF ') and not in_surface_block:
            result['configurations'].append(stripped)
            continue

        # Start of a surface block
        if re.match(r'^SURF\s+\d+', stripped):
            if current_surface:
                result['surfaces'].append(current_surface)
            parts = stripped.split()
            current_surface = {
                'surf_num': int(parts[1]),
                'properties': {},
            }
            in_surface_block = True
            continue

        # Inside a surface block — collect sub-properties
        if in_surface_block and current_surface is not None:
            # Check if this line starts a new top-level keyword (exit surface block)
            if _is_top_level(stripped):
                result['surfaces'].append(current_surface)
                current_surface = None
                in_surface_block = False
                # Fall through to process this line as top-level
            else:
                _parse_surface_line(stripped, current_surface)
                continue

        # System-level keywords
        _parse_system_line(stripped, result)

    # Don't forget last surface
    if current_surface:
        result['surfaces'].append(current_surface)

    # Post-process: compute derived values
    _post_process(result)

    return result


def _is_top_level(line: str) -> bool:
    """Check if a line is a top-level keyword (not a surface sub-property)."""
    top_keywords = [
        'VERS', 'MODE', 'NAME', 'AUTH', 'IWDP', 'PFIL', 'LANG', 'UNIT',
        'ENPD', 'ENVD', 'GFAC', 'GCAT', 'RAIM', 'PUSH', 'SDMA', 'OMMA',
        'FTYP', 'ROPD', 'HYPR', 'PICB',
        'XFLN', 'YFLN', 'FWGN', 'VDXN', 'VDYN', 'VCXN', 'VCYN', 'VANN',
        'FCOM', 'WAVM', 'PWAV', 'POLS', 'GLRS', 'GSTD', 'NSCD', 'COFN',
        'LUID', 'EERA', 'SURF',
        'EFFL', 'RAID', 'MNCA', 'MNCG', 'MNEA', 'MNEG',
        'MXCA', 'MXCG', 'MXEA', 'MXEG', 'TTHI', 'OPLT', 'CVGT',
        'BLNK', 'DMFS', 'CONF',
        'OPDX', 'HYLD', 'TOL ', 'TCMM', 'MNUM', 'THIC', 'APER',
    ]
    first = line.split()[0] if line else ''
    return first in top_keywords


def _parse_surface_line(line: str, surface: dict):
    """Parse a line inside a SURF block."""
    parts = line.split()
    if not parts:
        return
    key = parts[0]
    surface['properties'][key] = parts[1:] if len(parts) > 1 else []

    # Special handling for known keys
    if key == 'STOP':
        surface['is_stop'] = True
    elif key == 'TYPE':
        surface['type'] = parts[1] if len(parts) > 1 else 'STANDARD'
    elif key == 'CURV':
        curv = float(parts[1]) if len(parts) > 1 else 0.0
        surface['curv'] = curv
        surface['radius'] = 1.0 / curv if abs(curv) > 1e-15 else float('inf')
    elif key == 'DISZ':
        surface['thickness'] = float(parts[1]) if len(parts) > 1 else 0.0
    elif key == 'GLAS':
        surface['glass'] = parts[1] if len(parts) > 1 else ''
        # GLAS format: GLAS <name> 0 0 <nd> <vd> <dpgf> <flags>...
        if len(parts) > 4:
            surface['n_index'] = float(parts[4])
        if len(parts) > 5:
            surface['abbe'] = float(parts[5])
    elif key == 'DIAM':
        surface['semi_dia'] = float(parts[1]) if len(parts) > 1 else 0.0
    elif key == 'MEMA':
        surface['mech_semi_dia'] = float(parts[1]) if len(parts) > 1 else 0.0
    elif key == 'SLAB':
        surface['slab'] = int(parts[1]) if len(parts) > 1 else 0
    elif key == 'SSID':
        surface['ssid'] = int(parts[1]) if len(parts) > 1 else 0
    elif key == 'FLAP':
        surface['flap'] = [float(x) for x in parts[1:]] if len(parts) > 1 else []


def _parse_system_line(line: str, result: dict):
    """Parse a top-level system parameter line."""
    parts = line.split()
    if not parts:
        return
    key = parts[0]
    vals = parts[1:]

    sys = result['system']

    if key == 'VERS':
        sys['version'] = ' '.join(vals[:4])
    elif key == 'MODE':
        sys['mode'] = vals[0] if vals else ''
    elif key == 'NAME':
        sys['name'] = ' '.join(vals)
    elif key == 'UNIT':
        sys['units'] = ' '.join(vals)
    elif key == 'ENPD':
        sys['entrance_pupil_diameter'] = float(vals[0]) if vals else 0.0
    elif key == 'ENVD':
        sys['entrance_pupil_distance'] = float(vals[0]) if vals else 0.0
    elif key == 'GCAT':
        sys['glass_catalog'] = ' '.join(vals)
    elif key == 'ROPD':
        sys['ray_aiming'] = int(vals[0]) if vals else 0
    elif key == 'PWAV':
        sys['primary_wavelength'] = int(vals[0]) if vals else 0
    elif key == 'YFLN':
        result['fields'] = [float(x) for x in vals]
    elif key == 'FTYP':
        # FTYP field_type 0 nf vx vy vdx vdy
        # field_type: 0=angle(deg), 1=obj height, 2=paraxial IH, 3=real IH
        if vals:
            result['field_type'] = int(vals[0])
    elif key == 'FWGN':
        result['field_weights'] = [float(x) for x in vals]
    elif key == 'FCOM':
        result['field_comments'] = result.get('field_comments', []) + [' '.join(vals)]
    elif key == 'WAVM':
        num = int(vals[0]) if vals else 0
        wl = float(vals[1]) if len(vals) > 1 else 0.0
        wt = float(vals[2]) if len(vals) > 2 else 1.0
        result['wavelengths'].append({'num': num, 'wavelength': wl, 'weight': wt})
    elif key == 'EFFL':
        # EFFL surf1 surf2 ... target_value ...
        if len(vals) >= 7:
            sys['effective_focal_length'] = float(vals[6])
    elif key == 'TTHI':
        if len(vals) >= 6:
            result['constraints'].append({
                'type': 'TTHI',
                'surf1': int(vals[0]), 'surf2': int(vals[1]),
                'target': float(vals[6]) if len(vals) > 6 else 0.0,
            })
    elif key == 'MNCA':
        if len(vals) >= 6:
            result['constraints'].append({
                'type': 'MNCA', 'surf1': int(vals[0]), 'surf2': int(vals[1]),
                'target': float(vals[6]) if len(vals) > 6 else 0.0,
            })
    elif key == 'MXCA':
        if len(vals) >= 6:
            result['constraints'].append({
                'type': 'MXCA', 'surf1': int(vals[0]), 'surf2': int(vals[1]),
                'target': float(vals[6]) if len(vals) > 6 else 0.0,
            })
    elif key == 'MNCG':
        if len(vals) >= 6:
            result['constraints'].append({
                'type': 'MNCG', 'surf1': int(vals[0]), 'surf2': int(vals[1]),
                'target': float(vals[6]) if len(vals) > 6 else 0.0,
            })
    elif key == 'MXCG':
        if len(vals) >= 6:
            result['constraints'].append({
                'type': 'MXCG', 'surf1': int(vals[0]), 'surf2': int(vals[1]),
                'target': float(vals[6]) if len(vals) > 6 else 0.0,
            })
    elif key == 'MNEA':
        if len(vals) >= 6:
            result['constraints'].append({
                'type': 'MNEA', 'surf1': int(vals[0]), 'surf2': int(vals[1]),
                'target': float(vals[6]) if len(vals) > 6 else 0.0,
            })
    elif key == 'MNEG':
        if len(vals) >= 6:
            result['constraints'].append({
                'type': 'MNEG', 'surf1': int(vals[0]), 'surf2': int(vals[1]),
                'target': float(vals[6]) if len(vals) > 6 else 0.0,
            })
    elif key == 'OPLT':
        if len(vals) >= 6:
            result['constraints'].append({
                'type': 'OPLT', 'surf1': int(vals[0]) if vals else 0,
                'target': float(vals[6]) if len(vals) > 6 else 0.0,
            })
    elif key == 'CVGT':
        if len(vals) >= 6:
            result['constraints'].append({
                'type': 'CVGT',
                'surf1': int(vals[0]), 'surf2': int(vals[1]),
                'target': float(vals[6]) if len(vals) > 6 else 0.0,
            })
    elif key == 'OPDX':
        result['merit_function'].append(line)
    elif key == 'HYLD':
        result['merit_function'].append(line)
    elif key == 'BLNK':
        result['merit_function'].append(line)
    elif key == 'DMFS':
        pass  # merit function end marker


def _post_process(result: dict):
    """Compute derived values and clean up data."""
    surfaces = result['surfaces']
    sys = result['system']

    # Identify stop surface
    for s in surfaces:
        if s.get('is_stop'):
            sys['stop_surface'] = s['surf_num']
            break

    # Compute total track length (exclude object surface 0 and image surface)
    total_track = 0.0
    for s in surfaces:
        sn = s['surf_num']
        if sn == 0:
            continue  # skip object surface
        thick = s.get('thickness', 0.0)
        if thick == float('inf') or abs(thick) > 1e9:
            continue
        total_track += thick
    sys['total_track'] = total_track

    # Compute F/#
    efl = sys.get('effective_focal_length', 0)
    epd = sys.get('entrance_pupil_diameter', 0)
    if efl and epd:
        sys['f_number'] = efl / epd
        sys['image_na'] = 1.0 / (2.0 * sys['f_number'])  # paraxial approx

    # Filter active wavelengths — exclude filler (550nm default), unique only
    seen_wls = set()
    active_wls = []
    for w in result['wavelengths']:
        if w['weight'] > 0 and w['wavelength'] not in seen_wls:
            seen_wls.add(w['wavelength'])
            # Skip Zemax default filler wavelength
            if abs(w['wavelength'] - 0.55) > 0.001:
                active_wls.append(w)
    result['active_wavelengths'] = active_wls

    # Identify lens elements (consecutive surfaces with glass between them)
    _identify_lens_elements(result)


def _identify_lens_elements(result: dict):
    """Group surfaces into lens elements and cemented groups.

    In Zemax sequential mode, GLAS on surface N defines the medium from
    surface N to surface N+1. Consecutive surfaces with glass form
    cemented interfaces.
    """
    surfaces = result['surfaces']

    # Step 1: build "glass blocks" — each surface with glass defines
    # one block from that surface to the next surface.
    glass_blocks = []  # list of {start_surf, end_surf, glass, n, abbe}
    for i, s in enumerate(surfaces):
        glass = s.get('glass', '')
        if glass:
            # The glass extends from this surface to the next surface
            end_s = surfaces[i + 1]['surf_num'] if i + 1 < len(surfaces) else s['surf_num']
            glass_blocks.append({
                'start_surf': s['surf_num'],
                'end_surf': end_s,
                'glass': glass,
                'n_index': s.get('n_index', 0),
                'abbe': s.get('abbe', 0),
            })

    # Step 2: group consecutive glass blocks into cemented lens groups.
    # Blocks are cemented if block[i].end_surf == block[i+1].start_surf
    # i.e. no air surface between them.
    groups = []
    i = 0
    while i < len(glass_blocks):
        group_blocks = [glass_blocks[i]]
        j = i
        while j + 1 < len(glass_blocks):
            if glass_blocks[j]['end_surf'] == glass_blocks[j + 1]['start_surf']:
                group_blocks.append(glass_blocks[j + 1])
                j += 1
            else:
                break

        groups.append({
            'group_index': len(groups) + 1,
            'elements': group_blocks,
            'start_surf': group_blocks[0]['start_surf'],
            'end_surf': group_blocks[-1]['end_surf'],
            'glasses': [b['glass'] for b in group_blocks],
            'n_indices': [b['n_index'] for b in group_blocks],
            'abbes': [b['abbe'] for b in group_blocks],
        })
        i = j + 1

    result['lens_groups'] = groups

    # Step 3: build lens data table
    _build_lens_table(result, surfaces, glass_blocks)


def _build_lens_table(result: dict, surfaces: list, glass_blocks: list):
    """Build a patent-ready lens data table."""
    table = []
    for s in surfaces:
        sn = s['surf_num']
        is_stop = s.get('is_stop', False)
        is_obj = (sn == 0)
        is_img = (sn == len(surfaces) - 1)

        r = s.get('radius', float('inf'))
        t = s.get('thickness', 0.0)

        # Determine label
        if is_obj:
            label = 'OBJ'
        elif is_img:
            label = 'IMA'
        elif is_stop:
            label = 'STOP'
        else:
            label = str(sn)

        # Find glass for the medium after this surface
        glass_block = next((b for b in glass_blocks if b['start_surf'] == sn), None)
        nd_val = glass_block['n_index'] if glass_block else None
        vd_val = glass_block['abbe'] if glass_block else None

        semi_dia = s.get('semi_dia', 0.0)

        table.append({
            'surface': label,
            'surf_num': sn,
            'radius': r,
            'thickness': t if not is_img else None,
            'nd': nd_val,
            'vd': vd_val,
            'semi_dia': semi_dia,
            'glass': glass_block['glass'] if glass_block else '',
            'is_stop': is_stop,
        })

    result['lens_table'] = table
