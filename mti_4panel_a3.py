import os, io, re, gc, math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import matplotlib.patches as mpatches
import matplotlib.patheffects as patheffects
from mti_4panel_math import idw_interpolate, _box_corners_cw

def draw_north_arrow(ax, x_lim, y_lim, north_angle_deg=0.0, sub_label="Grid N"):
    w = float(x_lim[1] - x_lim[0])
    h = float(y_lim[1] - y_lim[0])
    if w > 1.5 * h:
        r = 0.068 * h
        cx = float(x_lim[0]) + 0.032 * w
        cy = float(y_lim[1]) - 0.285 * h
        fs_n, fs_sub = 5.8, 4.2
    else:
        r = 0.046 * w
        cx = float(x_lim[0]) + 0.105 * w
        cy = float(y_lim[1]) - 0.082 * h
        fs_n, fs_sub = 6.8, 4.6

    bg_circle = mpatches.Circle((cx, cy), r * 1.38, facecolor="white", edgecolor="#475569", linewidth=0.8, alpha=0.92, zorder=10, clip_on=True)
    ax.add_patch(bg_circle)
    inner_ring = mpatches.Circle((cx, cy), r * 1.12, fill=False, edgecolor="#94a3b8", linewidth=0.45, linestyle=":", zorder=10, clip_on=True)
    ax.add_patch(inner_ring)

    rad = math.radians(float(north_angle_deg))
    ux, uy = math.sin(rad), math.cos(rad)
    px, py = math.cos(rad), -math.sin(rad)

    tip = (cx + ux * r, cy + uy * r)
    tail_c = (cx - ux * (r * 0.35), cy - uy * (r * 0.35))
    left_w = (cx - ux * (r * 0.65) - px * (r * 0.42), cy - uy * (r * 0.65) - py * (r * 0.42))
    right_w = (cx - ux * (r * 0.65) + px * (r * 0.42), cy - uy * (r * 0.65) + py * (r * 0.42))

    ax.add_patch(mpatches.Polygon([tip, left_w, tail_c], closed=True, facecolor="#0f172a", edgecolor="#0f172a", linewidth=0.7, zorder=11, clip_on=True))
    ax.add_patch(mpatches.Polygon([tip, right_w, tail_c], closed=True, facecolor="white", edgecolor="#0f172a", linewidth=0.7, zorder=11, clip_on=True))

    nx_lbl = cx + ux * (r * 1.72)
    ny_lbl = cy + uy * (r * 1.72)
    t_n = ax.text(nx_lbl, ny_lbl, "N", fontsize=fs_n, fontweight="bold", color="#0f172a", ha="center", va="center", zorder=12, clip_on=True)
    t_n.set_path_effects([patheffects.withStroke(linewidth=1.8, foreground="white")])

    if sub_label:
        t_sub = ax.text(cx, cy - r * 1.65, sub_label, fontsize=fs_sub, fontweight="bold", color="#334155", ha="center", va="top", zorder=12, clip_on=True)
        t_sub.set_path_effects([patheffects.withStroke(linewidth=1.5, foreground="white")])

def plot_cad_background(ax, cad_polylines, is_local=False, des_e=0.0, des_n=0.0, u_short=None, u_long=None):
    if not cad_polylines:
        return
    from matplotlib.collections import LineCollection
    segs = []
    for poly in cad_polylines:
        arr = np.asarray(poly, dtype=float)
        if arr.ndim != 2 or len(arr) < 2:
            continue
        if is_local and u_short is not None and u_long is not None:
            d = arr[:, :2] - np.array([des_e, des_n])
            segs.append(np.column_stack([d @ u_short, d @ u_long]))
        else:
            segs.append(arr[:, :2])
    if segs:
        lc = LineCollection(segs, colors="#64748b", linewidths=0.65, linestyles="-", alpha=0.55, zorder=2, clip_on=True)
        ax.add_collection(lc)
        lc.set_clip_path(ax.patch)

def plot_seabed_layer(ax, seabed_xyz, x_lim, y_lim, is_zoomed=False, show_contours=True, contour_interval=0.05, show_soundings=True, spot_spacing=2.0, bathy_source="NO_BATHY_UPLOADED"):
    if seabed_xyz is None or len(seabed_xyz) < 1 or bathy_source != "SURVEY_BATHY":
        return
    sb = np.asarray(seabed_xyz, dtype=float)
    in_view = (sb[:, 0] >= x_lim[0] - 4.0) & (sb[:, 0] <= x_lim[1] + 4.0) & (sb[:, 1] >= y_lim[0] - 4.0) & (sb[:, 1] <= y_lim[1] + 4.0)
    sb_near = sb[in_view] if np.any(in_view) else sb

    nx, ny = (28, 36) if is_zoomed else (32, 44)
    gx, gy = np.meshgrid(np.linspace(x_lim[0], x_lim[1], nx), np.linspace(y_lim[0], y_lim[1], ny))
    q_xy = np.column_stack([gx.ravel(), gy.ravel()])
    gz = idw_interpolate(sb_near[:, :2], sb_near[:, 2], q_xy).reshape(gx.shape)

    if show_contours and len(sb_near) >= 4:
        c_step = max(float(contour_interval or 0.05), 0.01)
        z_lo, z_hi = float(np.min(gz)) - c_step, float(np.max(gz)) + c_step
        if (z_hi - z_lo) >= c_step * 0.25:
            levels = np.arange(math.floor(z_lo / c_step) * c_step, z_hi + c_step, c_step)
            if len(levels) > 60:
                c_step = max(round((z_hi - z_lo) / 30.0, 2), 0.05)
                levels = np.arange(math.floor(z_lo / c_step) * c_step, z_hi + c_step, c_step)
            if 2 <= len(levels) <= 65:
                ax.contour(gx, gy, gz, levels=levels, colors="#94a3b8", linewidths=0.45, linestyles="dashed", alpha=0.65, zorder=1)

    if show_soundings:
        sp = max(float(spot_spacing or 2.0), 0.5) if is_zoomed else max(float(spot_spacing or 2.0) * 2.0, 2.0)
        w_span, h_span = max(x_lim[1] - x_lim[0], 1e-3), max(y_lim[1] - y_lim[0], 1e-3)
        vis_mask = (sb[:, 0] >= x_lim[0]) & (sb[:, 0] <= x_lim[1]) & (sb[:, 1] >= y_lim[0]) & (sb[:, 1] <= y_lim[1])
        sb_vis = sb[vis_mask]

        plotted_pts = []
        if len(sb_vis) > 0:
            min_d = sp * 0.82
            for pt in sb_vis:
                fx, fy = (pt[0] - x_lim[0]) / w_span, (pt[1] - y_lim[0]) / h_span
                if fx < 0.05 or fx > 0.95 or fy < 0.05 or fy > 0.94 or (fy < 0.18 and (fx < 0.44 or fx > 0.62)) or (fy > 0.82 and fx < 0.22):
                    continue
                if all(math.hypot(pt[0] - p[0], pt[1] - p[1]) >= min_d for p in plotted_pts):
                    plotted_pts.append(pt)

        if not plotted_pts:
            xs = np.arange(math.ceil(x_lim[0] / sp) * sp, x_lim[1], sp)
            ys = np.arange(math.ceil(y_lim[0] / sp) * sp, y_lim[1], sp)
            grid_xy = []
            for sx in xs:
                for sy in ys:
                    fx, fy = (sx - x_lim[0]) / w_span, (sy - y_lim[0]) / h_span
                    if fx < 0.06 or fx > 0.94 or fy < 0.05 or fy > 0.94 or (fy < 0.18 and (fx < 0.44 or fx > 0.62)) or (fy > 0.82 and fx < 0.22):
                        continue
                    grid_xy.append([sx, sy])
            if grid_xy:
                g_arr = np.array(grid_xy, dtype=float)
                g_z = idw_interpolate(sb_near[:, :2], sb_near[:, 2], g_arr)
                plotted_pts = np.column_stack([g_arr, g_z]).tolist()

        fmt = "{:.2f}" if is_zoomed else "{:.1f}"
        for px, py, pz in plotted_pts:
            ax.plot(px, py, "+", color="#64748b", markersize=3.2, alpha=0.65, zorder=2, clip_on=True)
            t = ax.text(px, py, fmt.format(float(pz)), fontsize=5.0 if is_zoomed else 4.7, fontweight="bold", color="#475569", ha="center", va="bottom", alpha=0.8, zorder=2, clip_on=True)
            t.set_path_effects([patheffects.withStroke(linewidth=1.5, foreground="white")])

def _row_world_corners(r, b=None):
    try:
        pts = [[float(r[f"c{i}_e"]), float(r[f"c{i}_n"])] for i in (1, 2, 3, 4)]
        if all(abs(pt[0]) > 1000.0 and abs(pt[1]) > 1000.0 for pt in pts):
            return np.asarray(pts, dtype=float)
    except Exception:
        pass
    b = b or {}
    ae = float(r.get("aslaid_e") if r.get("aslaid_e") not in (None, "") else b.get("design_e", 0.0))
    an = float(r.get("aslaid_n") if r.get("aslaid_n") not in (None, "") else b.get("design_n", 0.0))
    hdg = float(r.get("heading_deg") if r.get("heading_deg") not in (None, "") else b.get("bearing", 195.854))
    return _box_corners_cw(ae, an, (hdg - 180.0) % 360.0)[0]

def _collect_box_placements(ledger_list, loc_id, cur_uno, mat_id, is_first, include_history, cur_dt=""):
    mat_c = str(mat_id or "").replace("#", "").strip().upper()
    same_older, by_box = [], {}
    for r in (ledger_list or []):
        r_bid = str(r.get("design_box_id") or "").strip()
        if not r_bid or r.get("aslaid_e") in (None, "") or r.get("aslaid_n") in (None, ""):
            continue
        if abs(float(r.get("aslaid_e") or 0)) < 1.0 and abs(float(r.get("aslaid_n") or 0)) < 1.0:
            continue
        r_uno = int(float(r.get("unit_no") or 0))
        r_tag = str(r.get("physical_tag") or "").replace("#", "").strip().upper()
        is_prior_same = (r_uno > 0 and r_uno < cur_uno) or (
            r_uno == cur_uno and mat_c and r_tag and r_tag != mat_c and str(r.get("install_date") or "") <= str(cur_dt or "")
        )
        if r_bid == loc_id:
            if is_prior_same and (not mat_c or r_tag != mat_c):
                same_older.append(r)
        elif not is_first and include_history and (r_uno < cur_uno or r_bid == "CR-A1_M15"):
            by_box.setdefault(r_bid, []).append(r)
    key_fn = lambda x: (int(float(x.get("unit_no") or 0)), str(x.get("install_date") or ""))
    same_older.sort(key=key_fn)
    for k in by_box:
        by_box[k].sort(key=key_fn)
    return same_older, by_box

def generate_a3_4panel_chart(
    boxes_dict, metrics, cleaned_xyz, x_local, y_local, z_vals, seabed_local_xyz, seabed_full_xyz,
    workspace_dir="workspace", include_history=False, ledger_list=None, scale_p1=None, scale_p2=75,
    show_contours=True, contour_interval=0.05, show_soundings=True, spot_spacing=2.0, save_pdf=True, custom_report_md=None
):
    os.makedirs(workspace_dir, exist_ok=True)
    W_MM, H_MM = 420.0, 297.0
    fig = plt.figure(figsize=(W_MM / 25.4, H_MM / 25.4), dpi=125, facecolor="white")

    ax_bg = fig.add_axes([0, 0, 1, 1], frameon=False)
    ax_bg.set_xlim(0, W_MM); ax_bg.set_ylim(0, H_MM); ax_bg.set_xticks([]); ax_bg.set_yticks([])

    ax_bg.add_patch(mpatches.Rectangle((14, 14), 392, 269, fill=False, edgecolor="#0f172a", linewidth=1.6))
    ax_bg.add_patch(mpatches.Rectangle((14, 270), 392, 13, facecolor="#0f172a", edgecolor="#0f172a"))
    loc_id, mat_id, usbl_s = metrics["location_id"], metrics["mattress_id"], metrics.get("usbl_sensor", "Survey Pole")
    surv_name = str(metrics.get("surveyor_name") or "Duty Surveyor").strip()
    cur_uno = int(float(metrics.get("unit_no") or (1 if str(loc_id).endswith("_M15") else 2)))
    is_first = bool(metrics.get("is_first_in_array")) or (cur_uno == 1) or (str(loc_id).endswith("_M15") and str(mat_id).replace("#", "") == "A046")
    gap_tol = float(metrics.get("gap_tol") or 0.50)
    cl_tol = float(metrics.get("cl_tol") or 0.50)
    bathy_src = str(metrics.get("bathy_source") or "NO_BATHY_UPLOADED")
    cad_polys = metrics.get("cad_polylines") or []
    if not scale_p1:
        _xu_p1 = str(metrics.get("crossing_id") or "").strip().upper()
        scale_p1 = 300 if (_xu_p1.startswith("CR-A3") or _xu_p1.startswith("CR-B3")) else 250

    verdict_full = str(metrics.get("verdict") or ("VERIFIED - WITHIN DESIGN TOLERANCE" if is_first else "VERIFIED - WITHIN DESIGN & GAP TOLERANCE"))
    ax_bg.text(18, 276.5, f"SUBSEA MATTRESS 4-PANEL VERIFICATION CHART  |  CROSSING: {metrics['crossing_id']}  |  ACTIVE USBL: {usbl_s}", color="white", fontsize=8.0, fontweight="bold", va="center", ha="left")
    ax_bg.text(402, 276.5, f"LOCATION: {loc_id}  |  MATTRESS ID: {mat_id}  |  {verdict_full}", color="#38bdf8", fontsize=7.8, fontweight="bold", va="center", ha="right")

    ax_bg.add_patch(mpatches.Rectangle((14, 14), 392, 14, facecolor="#f8fafc", edgecolor="#0f172a", linewidth=1.2))
    for x_div in (110, 214, 312):
        ax_bg.plot([x_div, x_div], [14, 28], color="#0f172a", linewidth=1.0)

    ax_bg.text(17, 23.5, "PROJECT: Tung-Hsiao 2nd Stage Subsea Gas Pipeline", fontsize=6.8, fontweight="bold", color="#0f172a")
    ax_bg.text(17, 19.5, "CLIENT: Taiwan Power Company (TPC) | CONTRACTOR: NMDC", fontsize=6.3, color="#334155")
    ax_bg.text(17, 15.8, f"VESSEL: DP2 MMA Prestige | USBL: {usbl_s} | TWD97 / TWVD2001", fontsize=6.2, color="#475569")

    ax_bg.text(113, 23.5, f"DESIGN ({loc_id}): E {metrics['design_e']:.3f} m, N {metrics['design_n']:.3f} m", fontsize=6.8, fontweight="bold", color="#0f172a")
    ax_bg.text(113, 19.5, f"AS-LAID ({mat_id}): E {metrics['aslaid_e']:.3f} m, N {metrics['aslaid_n']:.3f} m (Z: {metrics['aslaid_z']:.2f}m)", fontsize=6.4, color="#0369a1")
    off_lbl_a3 = "RADIAL dCL" if is_first else "PERP dCL"
    ax_bg.text(113, 15.8, f"{off_lbl_a3}: {metrics['cl_offset_m']:.3f} m (Tol <={cl_tol:.2f}m | dAl {metrics['d_along_m']:+.2f}, dCr {metrics['d_cross_m']:+.2f}m)", fontsize=6.2, fontweight="bold", color="#15803d" if metrics["cl_offset_m"] <= cl_tol else "#b91c1c")

    gap_ok_a3 = is_first or (float(metrics.get("max_gap_m") or 0.0) <= gap_tol)
    ax_bg.text(217, 23.5, f"SOUTH BRG: Des {metrics['design_brg']:.2f} deg | Act {metrics['heading_deg']:.2f} deg (dBrg {metrics['brg_diff_deg']:+.2f} deg)", fontsize=6.4, fontweight="bold", color="#0f172a")
    ax_bg.text(217, 19.5, f"CORNER GAPS: {'1st Unit (N/A)' if is_first else metrics['gap_labels'][:36]}", fontsize=6.3, fontweight="bold", color="#334155" if is_first else ("#0369a1" if gap_ok_a3 else "#b91c1c"))
    tol_rule_txt = f"TOLERANCE: 1st Radial <= {cl_tol:.2f} m | Gap: N/A (1st Unit)" if is_first else f"TOLERANCE: Perp CL <= {cl_tol:.2f} m | Side Gap <= {gap_tol:.2f} m"
    ax_bg.text(217, 15.8, tol_rule_txt, fontsize=6.1, fontweight="bold", color="#15803d")

    ax_bg.text(314.5, 23.5, f"PLACEMENT DATE/TIME: {metrics['install_date']}", fontsize=6.3, fontweight="bold", color="#0f172a")
    ax_bg.text(314.5, 19.5, f"SURVEYOR: {surv_name} | STATUS: {metrics['status']}", fontsize=6.2, fontweight="bold", color="#0369a1")
    ax_bg.text(314.5, 15.8, f"FILE: {metrics['base_filename']}.pdf (P1 1:{scale_p1} | P2 1:{scale_p2})", fontsize=5.0 if len(str(metrics.get("base_filename", ""))) > 42 else 5.8, color="#334155")

    des_e, des_n = metrics["design_e"], metrics["design_n"]
    tb = boxes_dict[loc_id]
    same_box_older, hist_groups = _collect_box_placements(
        ledger_list, loc_id, cur_uno, mat_id, is_first, include_history, metrics.get("install_date", "")
    )
    hist_map = {k: v[-1] for k, v in hist_groups.items() if v}
    _xu_l2 = str(metrics.get("crossing_id") or "").strip().upper()
    l1_xing = (_xu_l2[:-3] + "_L1") if _xu_l2.endswith("_L2") else ""
    l1_under_map = {}
    if l1_xing:
        _cur_dt = str(metrics.get("install_date") or "").strip()
        for _lr in sorted((ledger_list or []), key=lambda x: (str(x.get("install_date") or ""), int(float(x.get("unit_no") or 0)))):
            _lc = str(_lr.get("crossing_id") or "").strip().upper()
            _lb = str(_lr.get("design_box_id") or "").strip()
            _ldt = str(_lr.get("install_date") or "").strip()
            if _lc == l1_xing and _lb and abs(float(_lr.get("aslaid_e") or 0)) > 1000.0 and abs(float(_lr.get("aslaid_n") or 0)) > 1000.0:
                if not _cur_dt or not _ldt or _ldt <= _cur_dt:
                    l1_under_map[_lb] = _lr

    xing_up = str(metrics.get("crossing_id") or "").strip().upper()
    is_split_a3b3 = xing_up.startswith("CR-A3") or xing_up.startswith("CR-B3")

    def _m_idx(bid_str):
        m = re.search(r"_M(\d+)$", str(bid_str or "").strip(), re.I)
        return int(m.group(1)) if m else 999

    if is_split_a3b3:
        sorted_bids = sorted(boxes_dict.keys(), key=_m_idx)
        seg_a_ids = [k for k in sorted_bids if _m_idx(k) <= 18] or sorted_bids[:18]
        seg_b_ids = [k for k in sorted_bids if _m_idx(k) > 18] or sorted_bids[18:]
        ref_b = boxes_dict[sorted_bids[0]]
        strip_az = float(ref_b["azimuth"])
        u_s, u_l = ref_b["u_short"], ref_b["u_long"]

        P1S_W, P1S_H = 238.0, 56.0
        hw_s = (P1S_W / 1000.0) * float(scale_p1) / 2.0
        hh_s = (P1S_H / 1000.0) * float(scale_p1) / 2.0
        metrics["split_p1_viewports"] = {}

        for p_tag, seg_ids, y_mm in [
            ("1A", seg_a_ids, 202.0),
            ("1B", seg_b_ids, 131.0),
        ]:
            if not seg_ids:
                continue
            ax_s = fig.add_axes([26.0 / W_MM, y_mm / H_MM, P1S_W / W_MM, P1S_H / H_MM])
            seg_c_world = np.vstack([boxes_dict[k]["corners"] for k in seg_ids])
            c_world_0 = np.mean(seg_c_world, axis=0)
            d0 = seg_c_world - c_world_0
            sx_mid = 0.5 * (float(np.min(d0 @ u_s)) + float(np.max(d0 @ u_s)))
            sy_mid = 0.5 * (float(np.min(d0 @ u_l)) + float(np.max(d0 @ u_l)))
            seg_ce = float(c_world_0[0] + sx_mid * u_s[0] + sy_mid * u_l[0])
            seg_cn = float(c_world_0[1] + sx_mid * u_s[1] + sy_mid * u_l[1])
            metrics["split_p1_viewports"][f"PANEL {p_tag}"] = {"ce": round(seg_ce, 3), "cn": round(seg_cn, 3), "az": round(strip_az, 3)}

            ax_s.set_xlim(-hw_s, hw_s); ax_s.set_ylim(-hh_s, hh_s)
            if len(seabed_full_xyz) > 0:
                sb_d_s = seabed_full_xyz[:, :2] - np.array([seg_ce, seg_cn])
                sb_strip = np.column_stack([sb_d_s @ u_s, sb_d_s @ u_l, seabed_full_xyz[:, 2]])
                plot_seabed_layer(ax_s, sb_strip, (-hw_s, hw_s), (-hh_s, hh_s), False, show_contours, contour_interval, show_soundings, spot_spacing, bathy_src)
            plot_cad_background(ax_s, cad_polys, is_local=True, des_e=seg_ce, des_n=seg_cn, u_short=u_s, u_long=u_l)

            for bid in sorted_bids:
                b = boxes_dict[bid]
                short_lbl = bid.split("_")[-1]
                for orow in (same_box_older if bid == loc_id else hist_groups.get(bid, [])[:-1]):
                    orel = np.asarray(_row_world_corners(orow, b), dtype=float) - np.array([seg_ce, seg_cn])
                    opoly = mpatches.Polygon(np.column_stack([orel @ u_s, orel @ u_l]), closed=True, fill=False, edgecolor="#dc2626", linewidth=1.35, linestyle="--", alpha=0.92 if (bid in seg_ids) else 0.30, zorder=4.6 if bid == loc_id else 3.8, clip_on=True)
                    ax_s.add_patch(opoly); opoly.set_clip_path(ax_s.patch)
                if bid == loc_id:
                    _c_cur = metrics.get("corners_enz") or []
                    w_pts = np.asarray([[float(c[0]), float(c[1])] for c in _c_cur], dtype=float) if len(_c_cur) == 4 else _box_corners_cw(metrics["aslaid_e"], metrics["aslaid_n"], (float(metrics["heading_deg"]) - 180.0) % 360.0)[0]
                    if is_first:
                        fc_p, ec_p, lw_p, ls_p, ht_p, al_p, zo_p = "#fef08a", "#dc2626", 1.6, "-", None, 0.88, 5
                    else:
                        fc_p, ec_p, lw_p, ls_p, ht_p, al_p, zo_p = (0.13, 0.77, 0.37, 0.30), "#15803d", 1.7, "-", "///", None, 5
                    lbl = f"{short_lbl} [{mat_id}]"
                elif bid in hist_map:
                    hr = hist_map[bid]
                    w_pts = _row_world_corners(hr, b)
                    fc_p, ec_p, lw_p, ls_p, ht_p, al_p, zo_p = (0.80, 0.92, 1.0, 0.32), "#0369a1", 1.3, "--", None, None, 4
                    lbl = f"{short_lbl} [{hr.get('physical_tag','')}]"
                else:
                    w_pts = b["corners"]
                    is_in_seg = (bid in seg_ids)
                    fc_p, ec_p, lw_p, ls_p, ht_p, al_p, zo_p = ("#e2e8f0", "#475569", 0.75, "-", None, 0.60 if is_in_seg else 0.22, 3)
                    lbl = short_lbl

                rel_c = np.asarray(w_pts, dtype=float) - np.array([seg_ce, seg_cn])
                loc_pts = np.column_stack([rel_c @ u_s, rel_c @ u_l])
                kw_p = dict(closed=True, facecolor=fc_p, edgecolor=ec_p, linewidth=lw_p, linestyle=ls_p, zorder=zo_p, clip_on=True)
                if ht_p: kw_p["hatch"] = ht_p
                if al_p is not None: kw_p["alpha"] = al_p
                poly_p = mpatches.Polygon(loc_pts, **kw_p)
                ax_s.add_patch(poly_p); poly_p.set_clip_path(ax_s.patch)

                bx_l = float(np.mean(loc_pts[:, 0]))
                by_l = float(np.mean(loc_pts[:, 1]))
                if bid in seg_ids and (-hw_s + 1.0 <= bx_l <= hw_s - 1.0):
                    t_s = ax_s.text(bx_l, by_l, lbl, fontsize=4.8, fontweight="bold", color="#0f172a", ha="center", va="center", rotation=90.0, zorder=6, clip_on=True)
                    t_s.set_path_effects([patheffects.withStroke(linewidth=1.3, foreground="white")])
                    t_s.set_clip_path(ax_s.patch)

            draw_north_arrow(ax_s, (-hw_s, hw_s), (-hh_s, hh_s), north_angle_deg=-strip_az, sub_label="Grid N")
            sba_x, sba_y = hw_s - 6.2, -hh_s + 1.15
            ax_s.add_patch(mpatches.Rectangle((sba_x - 0.5, sba_y - 0.75), 6.0, 2.0, facecolor="white", edgecolor="#64748b", alpha=0.92, zorder=8, clip_on=True))
            ax_s.plot([sba_x, sba_x + 5.0], [sba_y, sba_y], color="#0f172a", linewidth=2.0, zorder=9, clip_on=True)
            ax_s.text(sba_x + 2.5, sba_y + 0.28, "0 - 5 m", fontsize=5.3, fontweight="bold", ha="center", zorder=9, clip_on=True)

            first_m, last_m = seg_ids[0].split("_")[-1], seg_ids[-1].split("_")[-1]
            half_lbl = "NW HALF" if p_tag == "1A" else "SE HALF"
            ax_s.set_title(f"PANEL {p_tag}: CROSSING ARRAY {half_lbl} ({metrics['crossing_id']}: {first_m} - {last_m}) | 1:{scale_p1} @ A3", fontsize=7.3, fontweight="bold", pad=3.5)
            ax_s.set_xlabel("Along-Crossing Array Offset (m, NW -> SE)", fontsize=6.1, fontweight="bold", labelpad=1.8)
            ax_s.set_ylabel("Local Y (m)", fontsize=6.1, fontweight="bold", labelpad=2.0)
            ax_s.tick_params(labelsize=5.4); ax_s.grid(True, linestyle=":", linewidth=0.4, color="#cbd5e1")

        p2_rect = [278.0 / W_MM, 41.0 / H_MM, 106.0 / W_MM, 217.0 / H_MM]
        p2_w_mm, p2_h_mm = 106.0, 217.0
        cax_rect = [386.8 / W_MM, 41.0 / H_MM, 3.2 / W_MM, 217.0 / H_MM]
        p3_w_mm, p4_w_mm = 62.0, 150.0
        p3_rect = [28.0 / W_MM, 41.0 / H_MM, p3_w_mm / W_MM, 61.6 / H_MM]
        p4_rect = [114.0 / W_MM, 41.0 / H_MM, p4_w_mm / W_MM, 61.6 / H_MM]
    else:
        ax1 = fig.add_axes([33.0 / W_MM, 41.0 / H_MM, 128.0 / W_MM, 219.0 / H_MM])
        hw1, hh1 = (128.0 / 1000.0) * float(scale_p1) / 2.0, (219.0 / 1000.0) * float(scale_p1) / 2.0
        if l1_under_map:
            _all_c = np.vstack([b["corners"] for b in boxes_dict.values()] + [_row_world_corners(_r) for _r in l1_under_map.values()])
            p1_ce = 0.5 * (float(np.min(_all_c[:, 0])) + float(np.max(_all_c[:, 0])))
            p1_cn = 0.5 * (float(np.min(_all_c[:, 1])) + float(np.max(_all_c[:, 1])))
        elif metrics.get("group_center_e") is not None and metrics.get("group_center_n") is not None:
            p1_ce, p1_cn = float(metrics["group_center_e"]), float(metrics["group_center_n"])
        else:
            _all_c = np.vstack([b["corners"] for b in boxes_dict.values()])
            p1_ce = 0.5 * (float(np.min(_all_c[:, 0])) + float(np.max(_all_c[:, 0])))
            p1_cn = 0.5 * (float(np.min(_all_c[:, 1])) + float(np.max(_all_c[:, 1])))
        e_lim1, n_lim1 = (p1_ce - hw1, p1_ce + hw1), (p1_cn - hh1, p1_cn + hh1)
        ax1.set_xlim(*e_lim1); ax1.set_ylim(*n_lim1)
        plot_seabed_layer(ax1, seabed_full_xyz, e_lim1, n_lim1, False, show_contours, contour_interval, show_soundings, spot_spacing, bathy_src)
        plot_cad_background(ax1, cad_polys, is_local=False)
        w1_span, h1_span = max(e_lim1[1] - e_lim1[0], 1e-3), max(n_lim1[1] - n_lim1[0], 1e-3)
        for _lb, _lr in l1_under_map.items():
            _l1p = _row_world_corners(_lr)
            _poly1 = mpatches.Polygon(_l1p, closed=True, facecolor=(0.82, 0.90, 0.96, 0.38), edgecolor="#64748b", linewidth=0.85, linestyle="-", zorder=2.6, clip_on=True)
            ax1.add_patch(_poly1); _poly1.set_clip_path(ax1.patch)
            _le, _ln = float(np.mean(_l1p[:, 0])), float(np.mean(_l1p[:, 1]))
            _fx, _fy = (_le - e_lim1[0]) / w1_span, (_ln - n_lim1[0]) / h1_span
            if 0.04 <= _fx <= 0.96 and 0.04 <= _fy <= 0.96 and not (_fy > 0.84 and _fx < 0.20) and not (_fy < 0.12 and _fx > 0.68):
                _laz = (float(_lr.get("heading_deg") or _lr.get("design_brg") or 195.85) - 180.0) % 360.0
                _lrot = ((90.0 - _laz + 90.0) % 180.0) - 90.0
                _llbl = f"{_lb.split('_')[-1]} [{str(_lr.get('physical_tag') or '').strip()}]"
                _tl1 = ax1.text(_le, _ln, _llbl, fontsize=3.9, fontweight="bold", color="#475569", ha="center", va="center", rotation=_lrot, zorder=2.9, clip_on=True)
                _tl1.set_path_effects([patheffects.withStroke(linewidth=1.1, foreground="white")]); _tl1.set_clip_path(ax1.patch)
        for bid, b in boxes_dict.items():
            short_lbl = bid.split("_")[-1]
            for orow in (same_box_older if bid == loc_id else hist_groups.get(bid, [])[:-1]):
                opoly = mpatches.Polygon(_row_world_corners(orow, b), closed=True, fill=False, edgecolor="#dc2626", linewidth=1.4, linestyle="--", zorder=4.6 if bid == loc_id else 3.8, clip_on=True)
                ax1.add_patch(opoly); opoly.set_clip_path(ax1.patch)
            if bid == loc_id:
                _c_cur = metrics.get("corners_enz") or []
                cur_c = np.asarray([[float(c[0]), float(c[1])] for c in _c_cur], dtype=float) if len(_c_cur) == 4 else _box_corners_cw(metrics["aslaid_e"], metrics["aslaid_n"], (float(metrics["heading_deg"]) - 180.0) % 360.0)[0]
                if is_first:
                    poly_p = mpatches.Polygon(cur_c, closed=True, facecolor="#fef08a", edgecolor="#dc2626", linewidth=1.6, linestyle="-", alpha=0.88, zorder=5, clip_on=True)
                else:
                    poly_p = mpatches.Polygon(cur_c, closed=True, facecolor=(0.13, 0.77, 0.37, 0.25), edgecolor="#15803d", linewidth=1.8, linestyle="-", hatch="///", zorder=5, clip_on=True)
                lbl = f"{short_lbl} [{mat_id}]"
            elif bid in hist_map:
                hr = hist_map[bid]
                hc = _row_world_corners(hr, b)
                poly_p = mpatches.Polygon(hc, closed=True, facecolor=(0.80, 0.92, 1.0, 0.28), edgecolor="#0369a1", linewidth=1.4, linestyle="--", zorder=4, clip_on=True)
                lbl = f"{short_lbl} [{hr.get('physical_tag','')}]"
            else:
                poly_p = mpatches.Polygon(b["corners"], closed=True, facecolor="#e2e8f0", edgecolor="#475569", linewidth=0.7, alpha=0.55, zorder=3, clip_on=True)
                lbl = short_lbl
            ax1.add_patch(poly_p)
            poly_p.set_clip_path(ax1.patch)

            _p1_xy = np.asarray(poly_p.get_xy(), dtype=float)[:4]
            lbl_e1, lbl_n1 = float(np.mean(_p1_xy[:, 0])), float(np.mean(_p1_xy[:, 1]))
            fx_b = (lbl_e1 - e_lim1[0]) / w1_span
            fy_b = (lbl_n1 - n_lim1[0]) / h1_span
            if 0.04 <= fx_b <= 0.96 and 0.04 <= fy_b <= 0.96:
                if not (fy_b > 0.84 and fx_b < 0.20) and not (fy_b < 0.12 and fx_b > 0.68):
                    t1 = ax1.text(lbl_e1, lbl_n1, lbl, fontsize=5.1, fontweight="bold", color="#0f172a", ha="center", va="center", rotation=b["azimuth"] - 90.0, zorder=6, clip_on=True)
                    t1.set_path_effects([patheffects.withStroke(linewidth=1.4, foreground="white")])
                    t1.set_clip_path(ax1.patch)

        draw_north_arrow(ax1, e_lim1, n_lim1, north_angle_deg=0.0, sub_label="Grid N")
        sb1_x, sb1_y = e_lim1[1] - 7.2, n_lim1[0] + 1.8
        ax1.add_patch(mpatches.Rectangle((sb1_x - 0.8, sb1_y - 1.0), 6.8, 2.3, facecolor="white", edgecolor="#64748b", alpha=0.9, zorder=8, clip_on=True))
        ax1.plot([sb1_x, sb1_x + 5.0], [sb1_y, sb1_y], color="#0f172a", linewidth=2.0, zorder=9, clip_on=True)
        ax1.text(sb1_x + 2.5, sb1_y + 0.3, "0 - 5 m", fontsize=5.6, fontweight="bold", ha="center", zorder=9, clip_on=True)
        _p1_ttl_x = f"{metrics['crossing_id']} + {l1_xing} AS-BUILT" if l1_under_map else metrics["crossing_id"]
        ax1.set_title(f"PANEL 1: CROSSING ARRAY ({_p1_ttl_x}) | 1:{scale_p1} @ A3", fontsize=7.2 if l1_under_map else 7.6, fontweight="bold", pad=4)
        ax1.set_xlabel("Easting E (m, TWD97)", fontsize=6.6, fontweight="bold"); ax1.set_ylabel("Northing N (m, TWD97)", fontsize=6.6, fontweight="bold")
        ax1.tick_params(labelsize=5.8); ax1.ticklabel_format(useOffset=False, style="plain"); ax1.grid(True, linestyle=":", linewidth=0.4, color="#cbd5e1")

        p2_rect = [179.0 / W_MM, 41.0 / H_MM, 128.0 / W_MM, 219.0 / H_MM]
        p2_w_mm, p2_h_mm = 128.0, 219.0
        cax_rect = [309.8 / W_MM, 41.0 / H_MM, 3.2 / W_MM, 219.0 / H_MM]
        p3_w_mm, p4_w_mm = 58.1, 58.1
        p3_rect = [341.9 / W_MM, 163.9 / H_MM, p3_w_mm / W_MM, 61.6 / H_MM]
        p4_rect = [341.9 / W_MM, 75.5 / H_MM, p4_w_mm / W_MM, 61.6 / H_MM]

    # PANEL 2: LOCAL PLAN VIEW (Centered on As-Laid Center Point, with Rotated Grid North Arrow)
    ax2 = fig.add_axes(p2_rect)
    hw2, hh2 = (p2_w_mm / 1000.0) * float(scale_p2) / 2.0, (p2_h_mm / 1000.0) * float(scale_p2) / 2.0
    ax2.set_xlim(-hw2, hw2); ax2.set_ylim(-hh2, hh2)

    as_e_p2 = float(metrics.get("aslaid_e", des_e))
    as_n_p2 = float(metrics.get("aslaid_n", des_n))
    cx2 = float(metrics.get("d_cross_m", 0.0))
    cy2 = float(metrics.get("d_along_m", 0.0))

    if seabed_full_xyz is not None and len(seabed_full_xyz) > 0:
        sb_d_p2 = np.asarray(seabed_full_xyz, dtype=float)[:, :2] - np.array([as_e_p2, as_n_p2])
        sb_x_p2, sb_y_p2 = sb_d_p2 @ tb["u_short"], sb_d_p2 @ tb["u_long"]
        m_sb_p2 = (np.abs(sb_x_p2) <= max(hw2 + 6.0, 14.0)) & (np.abs(sb_y_p2) <= max(hh2 + 6.0, 16.0))
        sb_p2_xyz = np.column_stack([sb_x_p2[m_sb_p2], sb_y_p2[m_sb_p2], seabed_full_xyz[m_sb_p2, 2]]) if np.any(m_sb_p2) else np.column_stack([sb_x_p2, sb_y_p2, seabed_full_xyz[:, 2]])
    elif seabed_local_xyz is not None and len(seabed_local_xyz) > 0:
        sb_tmp = np.asarray(seabed_local_xyz, dtype=float).copy()
        sb_tmp[:, 0] -= cx2
        sb_tmp[:, 1] -= cy2
        sb_p2_xyz = sb_tmp
    else:
        sb_p2_xyz = np.zeros((0, 3), dtype=float)

    plot_seabed_layer(ax2, sb_p2_xyz, (-hw2, hw2), (-hh2, hh2), True, show_contours, contour_interval, show_soundings, spot_spacing, bathy_src)
    plot_cad_background(ax2, cad_polys, is_local=True, des_e=as_e_p2, des_n=as_n_p2, u_short=tb["u_short"], u_long=tb["u_long"])
    _l1_p2_labeled = False
    for _lb, _lr in l1_under_map.items():
        _l1_rel = _row_world_corners(_lr) - np.array([as_e_p2, as_n_p2])
        _l1_loc = np.column_stack([_l1_rel @ tb["u_short"], _l1_rel @ tb["u_long"]])
        if np.any((np.abs(_l1_loc[:, 0]) <= hw2 + 3.5) & (np.abs(_l1_loc[:, 1]) <= hh2 + 3.5)):
            _p2l1 = mpatches.Polygon(_l1_loc, closed=True, facecolor=(0.82, 0.90, 0.96, 0.18), edgecolor="#64748b", linewidth=1.0, linestyle=":", zorder=3.5, label=(f"{l1_xing} As-Built" if not _l1_p2_labeled else None), clip_on=True)
            ax2.add_patch(_p2l1); _p2l1.set_clip_path(ax2.patch); _l1_p2_labeled = True
            _lx2, _ly2 = float(np.mean(_l1_loc[:, 0])), float(np.mean(_l1_loc[:, 1]))
            if abs(_lx2) <= hw2 - 0.5 and abs(_ly2) <= hh2 - 0.5 and math.hypot(_lx2, _ly2) > 0.6:
                _t2l1 = ax2.text(_lx2, _ly2, f"L1 {_lb.split('_')[-1]} [{str(_lr.get('physical_tag') or '').strip()}]", fontsize=4.6, fontweight="bold", color="#475569", ha="center", va="center", zorder=3.8, clip_on=True)
                _t2l1.set_path_effects([patheffects.withStroke(linewidth=1.2, foreground="white")]); _t2l1.set_clip_path(ax2.patch)

    z_mean = float(np.mean(z_vals))
    vmin_c, vmax_c = round(z_mean - 0.50, 2), round(z_mean + 0.50, 2)
    des_dx, des_dy = -cx2, -cy2
    rect_des = mpatches.Rectangle((des_dx - 1.5, des_dy - 3.0), 3.0, 6.0, fill=False, edgecolor="#dc2626", linewidth=1.8, zorder=5, label="Design Box (3.0x6.0m)", clip_on=True)
    ax2.add_patch(rect_des)
    rect_des.set_clip_path(ax2.patch)

    x_p2 = np.asarray(x_local, dtype=float) - cx2
    y_p2 = np.asarray(y_local, dtype=float) - cy2
    sc2 = ax2.scatter(x_p2, y_p2, c=z_vals, cmap="turbo", vmin=vmin_c, vmax=vmax_c, s=16, alpha=0.9, zorder=6, clip_on=True)
    cax2 = fig.add_axes(cax_rect)
    cb2 = fig.colorbar(sc2, cax=cax2); cb2.set_label("Depth Z (m, TWVD2001)", fontsize=6.4, fontweight="bold"); cb2.ax.tick_params(labelsize=5.6)

    for orow in same_box_older:
        otag = str(orow.get("physical_tag") or f"#{orow.get('unit_no','')}").strip()
        orel2 = np.asarray(_row_world_corners(orow, tb), dtype=float) - np.array([as_e_p2, as_n_p2])
        opoly2 = mpatches.Polygon(np.column_stack([orel2 @ tb["u_short"], orel2 @ tb["u_long"]]), closed=True, fill=False, edgecolor="#dc2626", linewidth=1.55, linestyle="--", zorder=6.4, label=f"Prior {otag} Footprint", clip_on=True)
        ax2.add_patch(opoly2); opoly2.set_clip_path(ax2.patch)
    c_loc = np.asarray(metrics["corners_local"], dtype=float) - np.array([cx2, cy2])
    poly_rov = mpatches.Polygon(c_loc, closed=True, fill=False, edgecolor="#16a34a", linewidth=1.6, linestyle="--", zorder=7, label="ROV 4-Corner Polygon", clip_on=True)
    ax2.add_patch(poly_rov)
    poly_rov.set_clip_path(ax2.patch)
    for idx_c, (cx, cy) in enumerate(c_loc, 1):
        ax2.plot(cx, cy, "s", color="#15803d", markersize=4.5, zorder=8, clip_on=True)
        tc = ax2.text(cx, cy + 0.14, f"C{idx_c}", fontsize=5.8, fontweight="bold", color="#15803d", ha="center", zorder=9, clip_on=True)
        tc.set_path_effects([patheffects.withStroke(linewidth=1.5, foreground="white")])
        tc.set_clip_path(ax2.patch)

    q_d = np.array([metrics["qaqc_e"] - as_e_p2, metrics["qaqc_n"] - as_n_p2])
    qx, qy = float(q_d @ tb["u_short"]), float(q_d @ tb["u_long"])
    ln_dc = ax2.plot(des_dx, des_dy, "+", color="#dc2626", markersize=9, markeredgewidth=2.0, zorder=8, label="Design Center", clip_on=True)
    for _l in ln_dc:
        _l.set_clip_path(ax2.patch)
    ax2.plot(0.0, 0.0, "o", color="#16a34a", markersize=6.5, markeredgecolor="white", zorder=8, label="ROV 4-Corner Center", clip_on=True)
    ln_qc = ax2.plot(qx, qy, "^", color="#0284c7", markersize=6.5, markeredgecolor="white", zorder=8, label="QA/QC USBL Center", clip_on=True)
    for _l in ln_qc:
        _l.set_clip_path(ax2.patch)

    box_x_off = min(2.35, max(1.65, hw2 - 1.45))
    box_y_off = min(3.95, max(3.35, hh2 - 1.10))
    if is_first:
        side_callouts = [
            ("NNE (+3.0m)", metrics["edge_nne"], (des_dx, des_dy + 3.0), (0.0, box_y_off)),
            ("SSW (-3.0m)", metrics["edge_ssw"], (des_dx, des_dy - 3.0), (0.0, -box_y_off)),
            ("ESE (+1.5m)", metrics["edge_ese"], (des_dx + 1.5, des_dy), (box_x_off, 0.0)),
            ("WNW (-1.5m)", metrics["edge_wnw"], (des_dx - 1.5, des_dy), (-box_x_off, 0.0)),
        ]
        for lbl_e, val_e, xy_p, xy_t in side_callouts:
            ovh = val_e > 0.0
            bg, bd = ("#ffebee", "#dc2626") if ovh else ("#e8f5e9", "#16a34a")
            txt_c = f"{lbl_e}" + chr(10) + (f"Overhang: {val_e:+.2f}m" if ovh else f"Clear: {abs(val_e):.2f}m")
            ax2.annotate(txt_c, xy=xy_p, xytext=xy_t, ha="center", va="center", fontsize=5.5, fontweight="bold", color=bd,
                         bbox=dict(boxstyle="round,pad=0.24", facecolor=bg, edgecolor=bd, lw=0.85), arrowprops=dict(arrowstyle="->", color=bd, lw=0.9), zorder=9)
    else:
        gaps = metrics.get("gaps") or {}
        corner_defs = [
            (lbl_c, g_val, c_loc[i_c], (box_x_off if float(c_loc[i_c][0]) >= 0 else -box_x_off, box_y_off if float(c_loc[i_c][1]) >= 0 else -box_y_off))
            for i_c, (lbl_c, g_val) in enumerate([
                ("C1 (SW Corner)", gaps.get("sw", "")),
                ("C2 (NW Corner)", gaps.get("nw", "")),
                ("C3 (NE Corner)", gaps.get("ne", "")),
                ("C4 (SE Corner)", gaps.get("se", "")),
            ])
        ]
        for c_title, g_raw, xy_c, xy_box in corner_defs:
            g_str = str(g_raw or "").strip()
            if g_str:
                try:
                    gv = float(re.sub(r"[^0-9.]", "", g_str))
                    ok = gv <= gap_tol
                except Exception:
                    gv, ok = 0.0, True
                bg, bd = ("#e8f5e9", "#15803d") if ok else ("#ffebee", "#dc2626")
                unit_sfx = "" if g_str.lower().endswith("m") else " m"
                txt_c = f"{c_title}" + chr(10) + f"Corner Gap: {g_str}{unit_sfx}" + chr(10) + f"(Tol <= {gap_tol:.2f} m)"
            else:
                bg, bd = ("#f1f5f9", "#475569")
                txt_c = f"{c_title}" + chr(10) + "Corner Gap: N/A"
            ax2.annotate(txt_c, xy=(float(xy_c[0]), float(xy_c[1])), xytext=xy_box, ha="center", va="center", fontsize=5.3, fontweight="bold", color=bd,
                         bbox=dict(boxstyle="round,pad=0.24", facecolor=bg, edgecolor=bd, lw=0.85), arrowprops=dict(arrowstyle="->", color=bd, lw=0.9), zorder=9)

    draw_north_arrow(ax2, (-hw2, hw2), (-hh2, hh2), north_angle_deg=-float(metrics.get("design_az", 0.0)), sub_label="Grid N")

    sb2_x, sb2_y = hw2 - 2.5, -hh2 + 0.65
    ax2.add_patch(mpatches.Rectangle((sb2_x - 0.2, sb2_y - 0.3), 2.4, 0.75, facecolor="white", edgecolor="#64748b", alpha=0.9, zorder=8, clip_on=True))
    ax2.plot([sb2_x, sb2_x + 2.0], [sb2_y, sb2_y], color="#0f172a", linewidth=2.0, zorder=9, clip_on=True)
    ax2.text(sb2_x + 1.0, sb2_y + 0.1, "0 - 2 m", fontsize=5.5, fontweight="bold", ha="center", zorder=9, clip_on=True)
    ax2.legend(loc="lower left", fontsize=5.2, framealpha=0.92)
    ax2.set_title(f"PANEL 2: LOCAL PLAN VIEW ({loc_id} / {mat_id}) | 1:{scale_p2} @ A3", fontsize=7.6, fontweight="bold", pad=4)
    ax2.set_xlabel("Cross-Track X_local from As-Laid Center (m, WNW -1.5m to ESE +1.5m)", fontsize=6.4, fontweight="bold"); ax2.set_ylabel("Along-Track Y_local from As-Laid Center (m, SSW -3.0m to NNE +3.0m)", fontsize=6.4, fontweight="bold")
    ax2.tick_params(labelsize=5.8); ax2.grid(True, linestyle=":", linewidth=0.45, color="#cbd5e1")

    cx_prof = float(metrics.get("d_cross_m", 0.0))
    cy_prof = float(metrics.get("d_along_m", 0.0))
    x_prof_al = np.asarray(x_local, dtype=float) - cx_prof
    y_prof_al = np.asarray(y_local, dtype=float) - cy_prof
    as_e_prof = float(metrics.get("aslaid_e", des_e))
    as_n_prof = float(metrics.get("aslaid_n", des_n))
    if seabed_full_xyz is not None and len(seabed_full_xyz) >= 1:
        sb_d_pr = np.asarray(seabed_full_xyz, dtype=float)[:, :2] - np.array([as_e_prof, as_n_prof])
        sb_x_pr, sb_y_pr = sb_d_pr @ tb["u_short"], sb_d_pr @ tb["u_long"]
        m_pr = (np.abs(sb_x_pr) <= 22.0) & (np.abs(sb_y_pr) <= 16.0)
        sb_prof_arr = np.column_stack([sb_x_pr[m_pr], sb_y_pr[m_pr], seabed_full_xyz[m_pr, 2]]) if np.any(m_pr) else np.column_stack([sb_x_pr, sb_y_pr, seabed_full_xyz[:, 2]])
    elif seabed_local_xyz is not None and len(seabed_local_xyz) >= 1:
        sb_prof_arr = np.asarray(seabed_local_xyz, dtype=float).copy()
        sb_prof_arr[:, 0] -= cx_prof
        sb_prof_arr[:, 1] -= cy_prof
    else:
        sb_prof_arr = np.zeros((0, 3), dtype=float)

    hw_p3_120 = (p3_w_mm / 1000.0) * 120.0 / 2.0
    hw_p4_120 = (p4_w_mm / 1000.0) * 120.0 / 2.0
    hw_p3 = max(hw_p3_120, abs(cy_prof) + 3.0 + 0.35) if is_split_a3b3 else hw_p3_120
    hw_p4 = max(hw_p4_120, abs(cx_prof) + 1.5 + 0.60) if is_split_a3b3 else hw_p4_120

    for ax_p, w_mm_p, coord_arr, des_shift, lim_x, edge_v, is_long, ttl_top, x_lbl in [
        (fig.add_axes(p3_rect), p3_w_mm, y_prof_al, -cy_prof, (-hw_p3, hw_p3), 3.0, True, "PANEL 3: LONGITUDINAL (SSW -> NNE)", "Along-Track Y_local from As-Laid (m)"),
        (fig.add_axes(p4_rect), p4_w_mm, x_prof_al, -cx_prof, (-hw_p4, hw_p4), 1.5, False, "PANEL 4: LATERAL (WNW -> ESE)", "Cross-Track X_local from As-Laid (m)")
    ]:
        n_prof_pts = 80 if (lim_x[1] - lim_x[0]) > 10.0 else 40
        xs_l = np.linspace(lim_x[0], lim_x[1], n_prof_pts)
        mat_t = float(metrics.get("mat_thickness_m") or 0.30)
        if bathy_src == "SURVEY_BATHY" and len(sb_prof_arr) >= 1:
            q_prof = np.column_stack([np.zeros_like(xs_l), xs_l]) if is_long else np.column_stack([xs_l, np.zeros_like(xs_l)])
            z_prof = idw_interpolate(sb_prof_arr[:, :2], sb_prof_arr[:, 2], q_prof)
            ax_p.plot(xs_l, z_prof, "--", color="#0284c7", lw=1.25, zorder=2, label="Survey Seabed Profile", clip_on=True)
            xs_m = np.linspace(-edge_v, edge_v, 25)
            q_m = np.column_stack([np.zeros_like(xs_m), xs_m]) if is_long else np.column_stack([xs_m, np.zeros_like(xs_m)])
            z_m_base = idw_interpolate(sb_prof_arr[:, :2], sb_prof_arr[:, 2], q_m)
            t_sgn = mat_t if float(np.mean(z_m_base)) <= 0 else -mat_t
            ax_p.fill_between(xs_m, z_m_base, z_m_base + t_sgn, facecolor="#86efac", edgecolor="#15803d", alpha=0.45, lw=0.85, zorder=3, label=f"Mattress ({mat_t:.2f}m)", clip_on=True)
            z_lo, z_hi = min(float(np.min(z_vals)), float(np.min(z_prof))), max(float(np.max(z_vals)), float(np.max(z_prof)))
            z_center = 0.5 * (z_lo + z_hi)
            half_win = max(0.616, 0.5 * (z_hi - z_lo) + 0.32)
        else:
            z_center = z_mean
            half_win = 0.616
        ax_p.scatter(coord_arr, z_vals, c=z_vals, cmap="turbo", vmin=vmin_c, vmax=vmax_c, s=9, alpha=0.85, zorder=4, label="Mattress Top", clip_on=True)
        h_sc_lbl = int(round(((lim_x[1] - lim_x[0]) / (w_mm_p / 1000.0)) / 5.0) * 5)
        v_sc_lbl = int(round((2.0 * half_win) / (61.6 / 1000.0)))
        ttl = ttl_top + chr(10) + f"H 1:{h_sc_lbl} | V 1:{v_sc_lbl} @ A3"
        y_bottom, y_top = (z_center - half_win, z_center + half_win) if z_center <= 0 else (z_center + half_win, z_center - half_win)
        ax_p.plot([-edge_v, -edge_v], [y_bottom, y_top], color="#16a34a", ls="--", lw=1.2, zorder=5, label=f"As-Laid (+/-{edge_v:.1f}m)", clip_on=True)
        ax_p.plot([edge_v, edge_v], [y_bottom, y_top], color="#16a34a", ls="--", lw=1.2, zorder=5, clip_on=True)
        des_labeled = False
        for dx_e in (des_shift - edge_v, des_shift + edge_v):
            if lim_x[0] <= dx_e <= lim_x[1]:
                ax_p.plot([dx_e, dx_e], [y_bottom, y_top], color="#dc2626", ls="--", lw=1.1, zorder=5, label=(None if des_labeled else f"Design (+/-{edge_v:.1f}m)"), clip_on=True)
                des_labeled = True
        if not is_long and abs(des_shift) > 0.50:
            bx, bha = (0.98, "right") if des_shift <= 0 else (0.02, "left")
            p_cl = float(metrics.get("perp_offset_m", metrics.get("cl_offset_m", 0.0)))
            ax_p.text(bx, 0.96, f"Along-Row Shift: {-des_shift:+.2f}m" + chr(10) + f"Perp dCL: {p_cl:.2f}m (Tol <=0.50m)", transform=ax_p.transAxes, ha=bha, va="top", fontsize=4.5, fontweight="bold", color="#0f172a", bbox=dict(boxstyle="round,pad=0.20", facecolor="#f8fafc", edgecolor="#64748b", lw=0.7), zorder=8)
        leg_loc, leg_ncol = ("lower center", 2) if is_long else (("lower right" if des_shift <= 0 else "lower left"), 1)
        ax_p.set_xlim(*lim_x); ax_p.set_ylim(y_bottom, y_top)
        ax_p.set_title(ttl, fontsize=6.5, fontweight="bold", pad=3); ax_p.set_xlabel(x_lbl, fontsize=5.8, fontweight="bold"); ax_p.set_ylabel("Depth Z (m, TWVD2001)", fontsize=5.9, fontweight="bold")
        ax_p.tick_params(labelsize=5.2); ax_p.grid(True, linestyle=":", lw=0.45, color="#cbd5e1"); ax_p.legend(loc=leg_loc, ncol=leg_ncol, fontsize=4.3, framealpha=0.92)

    png_bytes, pdf_bytes = b"", b""
    if not save_pdf:
        buf_png = io.BytesIO()
        fig.savefig(buf_png, format="png", dpi=125)
        png_bytes = buf_png.getvalue()
        fig.clf(); plt.close(fig); plt.close('all'); gc.collect()
    else:
        import matplotlib as _mpl
        from mti_4panel_reports import render_a4_landscape_figures, build_structured_report_markdown
        rep_md_use = custom_report_md or build_structured_report_markdown(metrics, include_history, ledger_list, scale_p1, scale_p2)
        _chk = rep_md_use + " " + " ".join(str(v) for v in (metrics or {}).values() if isinstance(v, str))
        _rc_pdf = {"pdf.use14corefonts": True, "axes.unicode_minus": False} if all(ord(c) < 128 for c in _chk) else {}
        buf_pdf = io.BytesIO()
        with _mpl.rc_context(_rc_pdf):
            with PdfPages(buf_pdf) as pdf_pages:
                pdf_pages.savefig(fig, dpi=150)
                fig.clf(); plt.close(fig)
                for f_a4 in render_a4_landscape_figures(metrics, rep_md_use):
                    pdf_pages.savefig(f_a4, dpi=72)
                    f_a4.clf(); plt.close(f_a4)
        plt.close('all'); gc.collect()
        pdf_bytes = buf_pdf.getvalue()

    for fn in ("latest_A3_4Panel_Chart", metrics["base_filename"]):
        if png_bytes:
            open(os.path.join(workspace_dir, fn + ".png"), "wb").write(png_bytes)
        if pdf_bytes:
            open(os.path.join(workspace_dir, fn + ".pdf"), "wb").write(pdf_bytes)
    return png_bytes, pdf_bytes