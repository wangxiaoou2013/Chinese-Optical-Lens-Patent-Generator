"""
Zemax chart generator — uses ZOS-API to generate optical analysis charts
for patent documentation.

Requires: Zemax OpticStudio 2024 R1+ with valid license, matplotlib.

Strategy:
  - 2D layout → OpenCrossSectionExport (native BMP export → PNG conversion)
  - MTF, wavefront, field curv, distortion, chromatic focal shift →
    extract data via GetResults() and render with matplotlib.
  - Multi-configuration support: wavefront RMS generated per configuration.
"""

import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

ZEMAX_PATH = r'C:\Program Files\Ansys Zemax OpticStudio 2024 R1.00'

plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False


class ZemaxChartGenerator:
    """Generate patent-ready charts from a .zmx file via ZOS-API."""

    def __init__(self):
        import clr
        clr.AddReference(os.path.join(ZEMAX_PATH, 'ZOSAPI_Interfaces'))
        clr.AddReference(os.path.join(ZEMAX_PATH, 'ZOSAPI'))
        import ZOSAPI
        from ZOSAPI.Analysis import AnalysisIDM

        self.ZOSAPI = ZOSAPI
        self.AnalysisIDM = AnalysisIDM
        self._app = None
        self._system = None
        self._config_count = 0
        self._config_labels = []

    # ── Connection ──────────────────────────────────────────────────

    def connect(self):
        conn = self.ZOSAPI.ZOSAPI_Connection()
        self._app = conn.CreateNewApplication()
        if not self._app.IsValidLicenseForAPI:
            raise RuntimeError('Zemax license is not valid for ZOS-API.')
        return self

    def load(self, zmx_path: str):
        self._system = self._app.LoadNewSystem(os.path.abspath(zmx_path))
        if self._system is None:
            raise RuntimeError(f'Failed to load: {zmx_path}')
        self._detect_configs()
        return self

    # ── Config detection ────────────────────────────────────────────

    def _detect_configs(self):
        """Detect number of configurations and build labels."""
        mce = self._system.MCE
        self._config_count = mce.NumberOfConfigurations
        self._config_labels = []
        for c in range(1, self._config_count + 1):
            mce.SetCurrentConfiguration(c)
            s0 = self._system.LDE.GetSurfaceAt(0)
            obj_dist = s0.Thickness
            if abs(obj_dist) > 1e9 or str(obj_dist).lower() == 'inf':
                label = '无限远'
            elif obj_dist < 0:
                label = f'物距{abs(obj_dist):.0f}mm'
            else:
                label = f'物距{obj_dist:.0f}mm'
            self._config_labels.append(label)

    def _switch_to_config(self, config_index: int):
        """Switch to config (1-based)."""
        if self._config_count > 1:
            self._system.MCE.SetCurrentConfiguration(config_index)

    @property
    def has_multiconfig(self):
        return self._config_count > 1

    # ── Main entry ──────────────────────────────────────────────────

    def set_focal_length(self, fl: float):
        self._focal_length = fl

    def set_lens_data(self, lens_groups: list, lens_table: list):
        """Store lens structure data for annotating 2D layout."""
        self._lens_groups = lens_groups
        self._lens_table = lens_table

    def generate_all(self, output_dir: str) -> dict:
        """Generate all patent charts. Returns {name: path} dict.
        For multi-config systems, wavefront_rms gets per-config keys
        like wavefront_rms_cfg1, wavefront_rms_cfg2, etc.
        """
        output_dir = os.path.abspath(output_dir)
        os.makedirs(output_dir, exist_ok=True)
        results = {}

        # ── Single-config charts (generated once, using config 1 / infinite) ──
        self._switch_to_config(1)

        single_charts = [
            ('2D_layout',         self.AnalysisIDM.Draw2D,                         '2D透镜布局图'),
            ('MTF',               self.AnalysisIDM.FftMtf,                         'MTF曲线图'),
            ('field_curv',        self.AnalysisIDM.FieldCurvatureAndDistortion,    '场曲图'),
            ('distortion',        self.AnalysisIDM.FieldCurvatureAndDistortion,    '畸变图'),
            ('dispersion',        self.AnalysisIDM.FocalShiftDiagram,              '色焦移图'),
        ]

        for name, analysis_id, desc in single_charts:
            path = os.path.join(output_dir, f'{name}.png')
            try:
                self._export_analysis(name, analysis_id, path)
                results[name] = path
                print(f'  [OK] {desc} -> {name}.png')
            except Exception as e:
                print(f'  [FAIL] {desc}: {e}')
                import traceback
                traceback.print_exc()

        # ── Per-config charts (wavefront RMS only) ──
        for c in range(1, self._config_count + 1):
            self._switch_to_config(c)
            cfg_label = self._config_labels[c - 1]
            cfg_suffix = f'_cfg{c}' if self.has_multiconfig else ''
            cfg_desc = f' [{cfg_label}]' if self.has_multiconfig else ''

            # Wavefront RMS
            wf_name = f'wavefront_rms{cfg_suffix}'
            wf_path = os.path.join(output_dir, f'{wf_name}.png')
            try:
                self._generate_wavefront_rms(self.AnalysisIDM.RMSField, wf_path, cfg_label)
                results[wf_name] = wf_path
                print(f'  [OK] RMS波前差-像高图{cfg_desc} -> {wf_name}.png')
            except Exception as e:
                print(f'  [FAIL] RMS波前差-像高图{cfg_desc}: {e}')
                import traceback
                traceback.print_exc()

        return results

    def _export_analysis(self, name: str, analysis_id, output_path: str):
        """Dispatch to the right export method."""
        if name == '2D_layout':
            self._export_2d_layout(output_path)
        elif name == 'MTF':
            self._generate_mtf(analysis_id, output_path)
        elif name == 'wavefront_rms':
            self._generate_wavefront_rms(analysis_id, output_path, '')
        elif name == 'field_curv':
            self._generate_field_curv(analysis_id, output_path)
        elif name == 'distortion':
            self._generate_distortion(analysis_id, output_path)
        elif name == 'dispersion':
            self._generate_chromatic_focal_shift(analysis_id, output_path)

    # ── 2D layout (native) ──────────────────────────────────────────

    def _export_2d_layout(self, output_path: str):
        # Try to enable surface numbers on cross-section layout
        try:
            layout = self._system.Tools.Layouts.CrossSection
            layout.ShowSurfaceNumbers = True
            layout.ShowLensNumbers = True
        except Exception:
            pass

        bmp_path = output_path.replace('.png', '.BMP')
        xsection = self._system.Tools.Layouts.OpenCrossSectionExport()
        try:
            xsection.SaveImageAsFile = True
            xsection.OutputFileName = bmp_path
            xsection.OutputPixelWidth = 2400
            xsection.OutputPixelHeight = 1800
            xsection.RunAndWaitForCompletion()
        finally:
            xsection.Close()
        try:
            from PIL import Image
            Image.open(bmp_path).save(output_path, 'PNG')
            os.remove(bmp_path)
        except Exception:
            pass


    # ── Lens number annotation ──────────────────────────────────────

    @staticmethod
    def _find_lens_top(img, x_center: int, scan_width: int = 30) -> int:
        """Scan image near x_center to find where the lens element starts (top Y)."""
        pixels = img.load()
        W, H = img.size
        for y in range(50, H * 3 // 4):
            dark_count = 0
            for dx in range(-scan_width, scan_width + 1, 3):
                x = x_center + dx
                if 0 <= x < W:
                    p = pixels[x, y]
                    if isinstance(p, tuple) and len(p) >= 3:
                        if p[0] < 180 or p[1] < 180 or p[2] < 180:
                            dark_count += 1
            if dark_count > scan_width // 2:
                return max(y - 8, 20)
        return H // 3

    def _annotate_lens_numbers(self, image_path: str):
        """Overlay lens labels (G1 L1, G2 L2, ...) with arrows on 2D layout PNG."""
        from PIL import Image, ImageDraw, ImageFont

        img = Image.open(image_path)
        W, H = img.size
        draw = ImageDraw.Draw(img)

        lens_groups = self._lens_groups
        lens_table = self._lens_table

        # --- Calculate Z positions of all surfaces along optical axis ---
        z_positions = {}
        z = 0
        first_real_surf = None
        for row in lens_table:
            surf = row['surf_num']
            if first_real_surf is None:
                t = row.get('thickness')
                if t is not None and abs(t) < 1e9:
                    first_real_surf = surf
                    z_positions[surf] = 0
                    z = t
                else:
                    z_positions[surf] = None
            else:
                z_positions[surf] = z
                t = row.get('thickness')
                if t is not None and abs(t) < 1e9:
                    z += t

        # Z range: from STOP (or first finite surface) to IMA
        z_min = z_positions.get(first_real_surf, 0) if first_real_surf else 0
        last_surf = lens_table[-1]['surf_num'] if lens_table else None
        z_max = z_positions.get(last_surf, z)
        z_span = z_max - z_min
        if z_span <= 0:
            z_span = 1

        margin_x = W * 0.08
        usable_w = W - 2 * margin_x

        # Font
        try:
            font = ImageFont.truetype('C:/Windows/Fonts/simsun.ttc', 28)
        except Exception:
            try:
                font = ImageFont.truetype('simsun.ttc', 28)
            except Exception:
                font = ImageFont.load_default()

        base_y = int(H * 0.04)

        # --- Collect all label positions first ---
        positions = []  # [(x, label, lens_top_y), ...]
        global_idx = 0
        for g in lens_groups:
            for elem in g.get('elements', []):
                global_idx += 1
                s1 = elem['start_surf']
                s2 = elem['end_surf']
                z1 = z_positions.get(s1)
                z2 = z_positions.get(s2)
                if z1 is None or z2 is None:
                    continue
                z_mid = (z1 + z2) / 2
                x = int(margin_x + (z_mid - z_min) / z_span * usable_w)
                lens_top_y = self._find_lens_top(img, x)
                label = f'L{global_idx}'
                positions.append((x, label, lens_top_y))

        # --- Stagger overlapping labels ---
        y_offsets = [0] * len(positions)
        MIN_GAP = 48
        for i in range(1, len(positions)):
            if abs(positions[i][0] - positions[i - 1][0]) < MIN_GAP:
                y_offsets[i] = (y_offsets[i - 1] + 1) % 3

        # --- Draw ---
        for i, (x, label, lens_top_y) in enumerate(positions):
            label_y = base_y + y_offsets[i] * 22

            # Measure text
            try:
                bbox = draw.textbbox((0, 0), label, font=font)
                tw = bbox[2] - bbox[0]
                th = bbox[3] - bbox[1]
            except AttributeError:
                tw, th = draw.textsize(label, font=font)
            pad = 3

            # White background for label
            lx1 = x - tw // 2 - pad
            ly1 = label_y
            lx2 = x + tw // 2 + pad
            ly2 = label_y + th + pad
            draw.rectangle([lx1, ly1, lx2, ly2], fill=(255, 255, 255), outline='#0066FF', width=1)
            draw.text((x - tw // 2, label_y), label, fill='#0066FF', font=font)

            # Arrow: from label bottom to lens top
            arrow_start = ly2 + 2
            arrow_end = lens_top_y
            if arrow_end > arrow_start + 20:
                draw.line([(x, arrow_start), (x, arrow_end)], fill='#0066FF', width=2)
                # Arrowhead
                ah = 8
                aw = 4
                draw.polygon([
                    (x, arrow_end),
                    (x - aw, arrow_end - ah),
                    (x + aw, arrow_end - ah),
                ], fill='#0066FF')

        img.save(image_path)
        print(f'  [OK] 透镜编号标注 (箭头) -> L1 ~ L{global_idx}')

    # ── Helpers ─────────────────────────────────────────────────────

    def _run_and_get_results(self, analysis_id):
        """Open analysis, run it, return (analysis, results) tuple."""
        analysis = self._system.Analyses.New_Analysis(analysis_id)
        analysis.ApplyAndWaitForCompletion()
        return analysis, analysis.GetResults()

    @staticmethod
    def _vec_to_array(v):
        """Convert IVectorData → numpy 1D array via System.Double[]."""
        data = v.Data
        return np.array([data[i] for i in range(v.Length)])

    @staticmethod
    def _mat_to_array(m):
        """Convert IMatrixData → numpy 2D array via System.Double[,]."""
        data = m.Data
        return np.array(data)

    def _get_wavelength_labels(self):
        """Get wavelength labels from system data (e.g. '656.3nm')."""
        wl_list = self._system.SystemData.Wavelengths
        n_wl = wl_list.NumberOfWavelengths
        labels = []
        for w in range(1, n_wl + 1):
            wl_um = wl_list.GetWavelength(w).Wavelength
            labels.append(f'{wl_um * 1000:.1f}nm')
        return labels

    def _get_max_field(self) -> float:
        """Get maximum field angle in degrees from system field data."""
        fields = self._system.SystemData.Fields
        nf = fields.NumberOfFields
        max_y = 0.0
        for f in range(1, nf + 1):
            yf = fields.GetField(f).Y
            if abs(yf) > max_y:
                max_y = abs(yf)
        return max_y

    def _get_effective_focal_length(self) -> float:
        """Return the effective focal length for the current config (mm)."""
        return getattr(self, '_focal_length', 100.0)

    def _get_field_heights(self) -> list:
        """Return paraxial image heights (mm) for each field position."""
        efl = self._get_effective_focal_length()
        fields = self._system.SystemData.Fields
        nf = fields.NumberOfFields
        heights = []
        for f in range(1, nf + 1):
            y_deg = abs(fields.GetField(f).Y)
            heights.append(efl * np.tan(np.radians(y_deg)))
        return heights

    def _compute_diffraction_limit_rms(self) -> float:
        """Compute diffraction-limited RMS wavefront (Marechal criterion ~0.07λ)."""
        return 0.070

    # ── MTF ─────────────────────────────────────────────────────────

    def _generate_mtf(self, analysis_id, output_path: str):
        analysis, results = self._run_and_get_results(analysis_id)
        try:
            fig, ax = plt.subplots(figsize=(8, 5.5))
            n_series = results.NumberOfDataSeries
            colors = plt.cm.tab10(np.linspace(0, 1, max(n_series, 1)))

            field_heights = self._get_field_heights()
            for i in range(n_series):
                ds = results.GetDataSeries(i)
                x = self._vec_to_array(ds.XData)
                y_mat = self._mat_to_array(ds.YData)
                mtf = np.sqrt(y_mat[:, 0]**2 + y_mat[:, 1]**2)

                if i > 0:
                    idx = i - 1
                    label = f'像高 {field_heights[idx]:.2f}mm' if idx < len(field_heights) else f'像高 {i}'
                else:
                    label = '衍射极限'
                ls = '--' if i == 0 else '-'
                ax.plot(x, mtf, color=colors[i], linestyle=ls, linewidth=1.2, label=label)

            ax.set_xlabel('空间频率 (lp/mm)')
            ax.set_ylabel('光学传递函数 (OTF)')
            ax.set_title('调制传递函数（MTF）')
            ax.legend(fontsize=8, loc='upper right')
            x_max = min(x[-1], 300)
            ax.set_xlim(0, x_max)
            ax.set_ylim(0, 1.02)
            ax.grid(True, alpha=0.3)
            fig.tight_layout()
            fig.savefig(output_path, dpi=200)
            plt.close(fig)
        finally:
            analysis.Close()

    # ── Spot Diagram ────────────────────────────────────────────────

    # ── Wavefront RMS vs Field ──────────────────────────────────────

    def _generate_wavefront_rms(self, analysis_id, output_path: str, config_label: str = ''):
        analysis = self._system.Analyses.New_Analysis(self.AnalysisIDM.RMSField)
        analysis.ApplyAndWaitForCompletion()
        try:
            results = analysis.GetResults()
            if results.NumberOfDataSeries == 0:
                raise RuntimeError('No RMS field data returned')

            ds = results.GetDataSeries(0)
            x = self._vec_to_array(ds.XData)
            y_mat = self._mat_to_array(ds.YData)

            efl = self._get_effective_focal_length()
            x_ih = efl * np.tan(np.radians(x))

            fig, ax = plt.subplots(figsize=(8, 5.5))

            wl_labels = ['多色谱', '486.1nm', '587.6nm', '656.3nm']
            colors = ['black', '#2196F3', '#4CAF50', '#FF9800']
            line_styles = ['-', '--', '--', '--']

            n_cols = y_mat.shape[1]
            for col in range(min(n_cols, 4)):
                y = y_mat[:, col]
                label = wl_labels[col] if col < len(wl_labels) else f'Col {col}'
                ax.plot(x_ih, y, color=colors[col % len(colors)],
                       linestyle=line_styles[col % len(line_styles)],
                       linewidth=1.5 if col == 0 else 1.0,
                       label=label)

            # Diffraction limit line
            diff_limit = self._compute_diffraction_limit_rms()
            ax.axhline(diff_limit, color='gray', linestyle=':', linewidth=1.0,
                      label=f'衍射极限 ({diff_limit:.3f}λ)')

            ax.set_xlabel('像高 (mm)')
            ax.set_ylabel('RMS波前差 (λ)')
            title = 'RMS波前差随像高变化'
            if config_label:
                title += f' — {config_label}'
            ax.set_title(title)
            ax.legend(fontsize=8)
            ax.grid(True, alpha=0.3)
            ax.set_xlim(0, None)
            fig.tight_layout()
            fig.savefig(output_path, dpi=200)
            plt.close(fig)
        finally:
            analysis.Close()

    # ── Field Curvature ───────────────────────────────────────────

    def _generate_field_curv(self, analysis_id, output_path: str):
        """Field curvature with swapped axes (Y=field, X=focus shift)."""
        analysis, results = self._run_and_get_results(analysis_id)
        try:
            n_series = results.NumberOfDataSeries
            if n_series == 0:
                raise RuntimeError('No field curvature data returned')

            # Each series = one wavelength. Cols: 0=S, 1=T, 2=field angle, 3=img height, 4=distortion
            fig, ax = plt.subplots(figsize=(8, 5.5))
            colors = ['#2196F3', '#4CAF50', '#FF9800']
            wl_names = self._get_wavelength_labels()
            all_ih = []

            for i in range(n_series):
                ds = results.GetDataSeries(i)
                y_mat = self._mat_to_array(ds.YData)
                real_ih = y_mat[:, 3]
                s_fc = y_mat[:, 0]
                t_fc = y_mat[:, 1]
                all_ih.append(real_ih)

                wl_label = wl_names[i] if i < len(wl_names) else f'波长{i + 1}'
                ax.plot(s_fc, real_ih, color=colors[i],
                         linestyle='--', linewidth=1, label=f'弧矢 {wl_label}')
                ax.plot(t_fc, real_ih, color=colors[i],
                         linestyle='-', linewidth=1, label=f'子午 {wl_label}')

            max_ih = max(np.max(a) for a in all_ih) if all_ih else 0
            ax.set_ylabel('像高 (mm)')
            ax.set_xlabel('焦移 (mm)')
            ax.set_title('场曲')
            ax.grid(True, alpha=0.3)
            ax.legend(fontsize=6, loc='upper left')
            ax.axvline(0, color='black', linewidth=0.5)
            ax.set_ylim(0, max_ih * 1.05)
            fig.tight_layout()
            fig.savefig(output_path, dpi=200)
            plt.close(fig)
        finally:
            analysis.Close()

    # ── Distortion ────────────────────────────────────────────────

    def _generate_distortion(self, analysis_id, output_path: str):
        """Distortion with swapped axes (Y=field, X=distortion %)."""
        analysis, results = self._run_and_get_results(analysis_id)
        try:
            n_series = results.NumberOfDataSeries
            if n_series == 0:
                raise RuntimeError('Not enough data for distortion')

            # Use primary wavelength series (middle), col 4 = distortion %
            primary_idx = n_series // 2
            ds = results.GetDataSeries(primary_idx)
            y_mat = self._mat_to_array(ds.YData)
            real_ih = y_mat[:, 3]
            dist_vals = y_mat[:, 4]

            fig, ax = plt.subplots(figsize=(8, 5.5))
            ax.plot(dist_vals, real_ih, color='#9C27B0', linewidth=1.2)
            max_ih = np.max(real_ih) if len(real_ih) > 0 else 0
            ax.set_ylabel('像高 (mm)')
            ax.set_xlabel('畸变 (%)')
            ax.set_title('畸变')
            ax.grid(True, alpha=0.3)
            ax.axvline(0, color='black', linewidth=0.5)
            ax.set_ylim(0, max_ih * 1.05)
            fig.tight_layout()
            fig.savefig(output_path, dpi=200)
            plt.close(fig)
        finally:
            analysis.Close()

    # ── Chromatic Focal Shift ──────────────────────────────────────

    def _generate_chromatic_focal_shift(self, analysis_id, output_path: str):
        """Chromatic focal shift with swapped axes (Y=wavelength, X=focal shift)."""
        analysis, results = self._run_and_get_results(analysis_id)
        try:
            n_series = results.NumberOfDataSeries
            if n_series == 0:
                raise RuntimeError('No chromatic focal shift data returned')

            fig, ax = plt.subplots(figsize=(8, 5.5))

            for i in range(n_series):
                ds = results.GetDataSeries(i)
                x = self._vec_to_array(ds.XData)  # wavelength in μm
                y_mat = self._mat_to_array(ds.YData)
                focal_shift_mm = y_mat[:, 0] if y_mat.ndim > 1 else y_mat

                # Swap: Y = wavelength (nm), X = focal shift (μm)
                focal_shift_um = focal_shift_mm * 1000.0
                ax.plot(focal_shift_um, x * 1000, color='#2196F3', linewidth=1.2,
                       marker='o', markersize=4)

            ax.set_ylabel('波长 (nm)')
            ax.set_xlabel('焦移 (μm)')
            ax.set_title('色焦移')
            ax.grid(True, alpha=0.3)
            ax.legend(fontsize=7)
            ax.axvline(0, color='black', linewidth=0.5)
            fig.tight_layout()
            fig.savefig(output_path, dpi=200)
            plt.close(fig)
        finally:
            analysis.Close()

    # ── Cleanup ─────────────────────────────────────────────────────

    def close(self):
        if self._app is not None:
            self._app.CloseApplication()
            self._app = None

    def __enter__(self):
        return self.connect()

    def __exit__(self, *args):
        self.close()


def generate_charts(zmx_path: str, output_dir: str, focal_length: float = None,
                    lens_groups: list = None, lens_table: list = None):
    """Convenience function to generate all charts."""
    with ZemaxChartGenerator() as z:
        z.load(zmx_path)
        if focal_length is not None:
            z.set_focal_length(focal_length)
        if lens_groups is not None and lens_table is not None:
            z.set_lens_data(lens_groups, lens_table)
        return z.generate_all(output_dir)


if __name__ == '__main__':
    if len(sys.argv) < 3:
        print('Usage: python zemax_charts.py <zmx_file> <output_dir>')
        sys.exit(1)
    generate_charts(sys.argv[1], sys.argv[2])
