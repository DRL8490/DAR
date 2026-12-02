import os, re, math, json
from datetime import datetime
import numpy as np

AREA_LOCATIONS = ["CR-A1_L1", "CR-A1_L2", "CR-A2", "CR-A3", "CR-B1_L1", "CR-B1_L2", "CR-B2", "CR-B3"]
GROUP_CENTERED_PREFIXES = ("CR-A1", "CR-A2", "CR-B1", "CR-B2")

SURVEYOR_FULLNAME_FALLBACKS = {
    "abror": "Mohamad Abror Hediarto",
    "mohamad abror": "Mohamad Abror Hediarto",
    "mohamad abror hediarto": "Mohamad Abror Hediarto",
    "roderick": "Roderick Gonzales Clavel",
    "roderick gonzales clavel": "Roderick Gonzales Clavel",
    "daryll": "Daryll Enano",
    "walaa": "Walaa Ezzat Gomaa",
}

def is_group_centered_crossing(crossing_id):
    x_up = str(crossing_id or "").strip().upper()
    return any(x_up == p or x_up.startswith(p + "_") for p in GROUP_CENTERED_PREFIXES)

def resolve_full_surveyor_name(raw_name, user_names=None):
    s = re.sub(r"\s+", " ", str(raw_name or "").strip())
    if not s or s.lower() in ("duty surveyor", "surveyor", "unknown", "none"):
        return s or "Duty Surveyor"
    s_low = s.lower()
    candidates = list(user_names or [])
    if not candidates:
        try:
            from app import User
            candidates = [str(getattr(u, "name", "") or "").strip() for u in User.query.all()]
        except Exception:
            candidates = []
    for un in candidates:
        if un.lower() == s_low and len(un.split()) >= 2:
            return un
    if len(s.split()) < 2:
        for un in candidates:
            u_words = [w.lower() for w in un.split() if w]
            if len(u_words) >= 2 and (s_low in u_words or un.lower().startswith(s_low + " ")):
                return un
    if s_low in SURVEYOR_FULLNAME_FALLBACKS:
        return SURVEYOR_FULLNAME_FALLBACKS[s_low]
    return s

def fmt_knots(val):
    s = re.sub(r"\s+", " ", str(val or "").strip())
    if not s or s.lower() in ("nan", "none", "null", "-"):
        return ""
    s = re.sub(r"(\d(?:\.\d+)?)\s*(?:kts?|knots?)\b", r"\1 knots", s, flags=re.I)
    if "knots" in s.lower() or "m/s" in s.lower():
        return s
    m = re.match(r"^([+-]?\d+(?:\.\d+)?)(.*)$", s)
    if m:
        num_part, rest = m.group(1), m.group(2).strip()
        return f"{num_part} knots {rest}".strip() if rest else f"{num_part} knots"
    return s

def format_remarks_knots(rem_str):
    s = str(rem_str or "")
    if not s:
        return s
    def _fix_br(m_br):
        inner = m_br.group(1)
        if not re.search(r"\b(?:Wind|Curr|Current)\s*:", inner, re.I):
            return m_br.group(0)
        out_p = []
        for p in [x.strip() for x in inner.split("|")]:
            mp = re.match(r"^(Wind(?:\s+Speed)?|Curr(?:ent)?)\s*:\s*(.*)$", p, re.I)
            if mp:
                k_clean = "Wind" if mp.group(1).lower().startswith("wind") else "Curr"
                vf = fmt_knots(mp.group(2).strip())
                out_p.append(f"{k_clean}:{vf if vf else '-'}")
            else:
                out_p.append(p)
        return "[" + " | ".join(out_p) + "]"
    return re.sub(r"\[([^\]]+)\]", _fix_br, s)

def build_base_filename(location_id, mattress_id, date_str=None, surveyor_name=None):
    dt = re.sub(r"[^0-9]", "", str(date_str or ""))[:8]
    if len(dt) < 8:
        dt = datetime.utcnow().strftime("%Y%m%d")
    loc = re.sub(r"[^A-Za-z0-9_-]", "_", str(location_id or "CR-A1_M15").strip())
    tag = re.sub(r"[^A-Za-z0-9_-]", "", str(mattress_id or "001").replace("#", "").strip()) or "001"
    base = f"{dt}_Mattress_{loc}_{tag}"
    full_s = resolve_full_surveyor_name(surveyor_name) if surveyor_name else ""
    clean_s = re.sub(r"[^A-Za-z0-9 ._-]", "", str(full_s or "")).strip()
    if clean_s and clean_s.lower() not in ("duty surveyor", "surveyor"):
        base = f"{base}_({clean_s})"
    return base

# --- MTI_PERP_CL_OFFSET_HELPER_START ---
def compute_cl_offset_metrics(as_e, as_n, des_e, des_n, des_brg, is_first=False, box_id="", catalog_map=None):
    b = float(des_brg or 195.854) % 360.0
    s_brg = (b + 180.0) % 360.0 if b < 180.0 else b
    az_rad = math.radians((s_brg - 180.0) % 360.0)
    ul_e, ul_n = math.sin(az_rad), math.cos(az_rad)
    us_e, us_n = math.cos(az_rad), -math.sin(az_rad)

    de = float(as_e) - float(des_e)
    dn = float(as_n) - float(des_n)
    radial_m = math.hypot(de, dn)
    d_along_m = de * ul_e + dn * ul_n
    d_cross_m = de * us_e + dn * us_n

    b_up = str(box_id or "").strip().upper()
    end_to_end = bool(re.match(r"^CR-[AB]1_M[1-4]$", b_up))
    if isinstance(catalog_map, dict) and catalog_map:
        cur_it = catalog_map.get(b_up) or catalog_map.get(str(box_id or "").strip())
        cur_lyr = str((cur_it or {}).get("layer") or "")
        best_d = 999.0
        for pk, pv in catalog_map.items():
            if not isinstance(pv, dict):
                continue
            pk_up = str(pv.get("id") or pv.get("name") or pk).strip().upper()
            if pk_up == b_up or (cur_lyr and str(pv.get("layer") or "") != cur_lyr):
                continue
            p_brg = float(pv.get("bearing", s_brg)) % 360.0
            p_sbrg = (p_brg + 180.0) % 360.0 if p_brg < 180.0 else p_brg
            if abs(((p_sbrg - s_brg + 180.0) % 360.0) - 180.0) > 5.0:
                continue
            ve = float(pv.get("design_e", 0.0)) - float(des_e)
            vn = float(pv.get("design_n", 0.0)) - float(des_n)
            dist = math.hypot(ve, vn)
            p_al = abs(ve * ul_e + vn * ul_n)
            p_cr = abs(ve * us_e + vn * us_n)
            if 1.0 <= dist <= 8.0 and dist < best_d and min(p_al, p_cr) < 0.40:
                best_d = dist
                end_to_end = (p_al > p_cr)

    perp_signed = d_cross_m if end_to_end else d_along_m
    chain_signed = d_along_m if end_to_end else d_cross_m
    eval_off = radial_m if is_first else abs(perp_signed)
    return {
        "cl_offset_m": round(eval_off, 3),
        "radial_offset_m": round(radial_m, 3),
        "perp_offset_m": round(abs(perp_signed), 3),
        "perp_signed_m": round(perp_signed, 3),
        "chain_signed_m": round(chain_signed, 3),
        "d_along_m": round(d_along_m, 3),
        "d_cross_m": round(d_cross_m, 3),
        "offset_mode": "RADIAL" if is_first else "PERP",
        "end_to_end_row": bool(end_to_end),
    }
# --- MTI_PERP_CL_OFFSET_HELPER_END ---

def compute_long_axis_bearing_4c(pts):
    d01 = math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
    d12 = math.hypot(pts[2][0] - pts[1][0], pts[2][1] - pts[1][1])
    d23 = math.hypot(pts[3][0] - pts[2][0], pts[3][1] - pts[2][1])
    d30 = math.hypot(pts[0][0] - pts[3][0], pts[0][1] - pts[3][1])
    if (d12 + d30) > (d01 + d23):
        be, bn = (pts[2][0] + pts[3][0]) / 2.0, (pts[2][1] + pts[3][1]) / 2.0
        fe, fn = (pts[0][0] + pts[1][0]) / 2.0, (pts[0][1] + pts[1][1]) / 2.0
    else:
        be, bn = (pts[1][0] + pts[2][0]) / 2.0, (pts[1][1] + pts[2][1]) / 2.0
        fe, fn = (pts[0][0] + pts[3][0]) / 2.0, (pts[0][1] + pts[3][1]) / 2.0
    hdg = round((math.degrees(math.atan2(fe - be, fn - bn)) + 360.0) % 360.0, 3) % 360.0
    return round(hdg + 180.0, 3) if hdg < 180.0 else hdg

def _box_corners_cw(ce, cn, az_deg, length=6.0, width=3.0):
    rad = math.radians(float(az_deg) % 360.0)
    ul = np.array([math.sin(rad), math.cos(rad)], dtype=float)
    us = np.array([math.cos(rad), -math.sin(rad)], dtype=float)
    c = np.array([float(ce), float(cn)], dtype=float)
    pts = [c + sL * (length / 2.0) * ul + sW * (width / 2.0) * us for sL, sW in [(-1, -1), (1, -1), (1, 1), (-1, 1)]]
    return np.array(pts, dtype=float), ul, us

def parse_bathy_xyz_text(raw_text, bounds=None, max_pts=4500):
    pts = []
    e_lo, e_hi, n_lo, n_hi = bounds if bounds else (-1e12, 1e12, -1e12, 1e12)
    for ln in str(raw_text or "").splitlines():
        s = ln.strip()
        if not s or s[0] in ("#", "/", "E", "e", "X", "x", "P", "p"):
            continue
        ps = s.replace(",", " ").replace(";", " ").split()
        if len(ps) >= 3:
            try:
                v0, v1, v2 = float(ps[0]), float(ps[1]), float(ps[2])
                if len(ps) >= 4 and abs(v0) < 50000 and abs(v1) > 100000 and abs(v2) > 100000:
                    e, n, z = v1, v2, float(ps[3])
                else:
                    e, n, z = v0, v1, v2
                if abs(e) < 50000 or abs(n) < 50000:
                    continue
                if n < e and e > 1000000:
                    e, n = n, e
                if e < e_lo or e > e_hi or n < n_lo or n > n_hi:
                    continue
                z = float(z)
                pts.append([round(e, 3), round(n, 3), round(z, 3)])
            except Exception:
                pass
    if not pts:
        return np.zeros((0, 3), dtype=float)
    arr = np.array(pts, dtype=float)
    if len(arr) > max_pts:
        step = max(1, len(arr) // max_pts)
        arr = arr[::step]
    return arr

def parse_design_catalog_text(raw_text, default_crossing="CR-A1_L1"):
    entries = []
    for ln in str(raw_text or "").splitlines():
        s = ln.strip()
        if not s or s.lower().startswith(("crossing", "box", "location", "#")):
            continue
        tokens = [t.strip() for t in re.split(r"[\s,;|\t]+", s) if t.strip()]
        nums, str_toks = [], []
        for t in tokens:
            if re.match(r"^[+-]?\d+(?:\.\d+)?$", t):
                nums.append(float(t))
            else:
                str_toks.append(t)
        if len(nums) >= 3 and len(str_toks) >= 1:
            if len(str_toks) >= 2:
                xing, bid = str_toks[0], str_toks[1]
            else:
                bid = str_toks[0]
                xing = bid.split("_M")[0] if "_M" in bid else default_crossing
            de, dn, brg = nums[0], nums[1], nums[2]
            if dn < de and de > 1000000:
                de, dn = dn, de
            entries.append({"layer": xing, "name": bid, "design_e": round(de, 3), "design_n": round(dn, 3), "bearing": round(brg % 360.0, 3)})
    return entries

def parse_dxf_background(raw_dxf_text):
    lines = [l.strip() for l in str(raw_dxf_text or "").splitlines()]
    polylines = []
    n = len(lines)
    i = 0
    in_entities = False
    cur_ent = None
    cur_pts = []
    poly_pts = []
    is_closed = False
    x_tmp, x2_tmp = None, None

    def _flush_lw(pts, closed):
        if len(pts) >= 2:
            if closed and (pts[0][0] != pts[-1][0] or pts[0][1] != pts[-1][1]):
                pts = pts + [pts[0]]
            polylines.append(pts)

    while i + 1 < n:
        code, val = lines[i], lines[i + 1]
        i += 2
        if code == "2" and val.upper() == "ENTITIES":
            in_entities = True
            continue
        if code == "0" and val.upper() == "ENDSEC" and in_entities:
            _flush_lw(cur_pts, is_closed)
            if len(poly_pts) >= 2:
                _flush_lw(poly_pts, is_closed)
            cur_ent, cur_pts, poly_pts = None, [], []
            in_entities = False
            continue
        if code == "0":
            if cur_ent == "LWPOLYLINE":
                _flush_lw(cur_pts, is_closed)
            elif cur_ent == "LINE" and len(cur_pts) == 2:
                polylines.append(cur_pts)
            elif cur_ent == "VERTEX" and len(cur_pts) >= 1:
                poly_pts.append(cur_pts[0])
            elif cur_ent == "SEQEND" and len(poly_pts) >= 2:
                _flush_lw(poly_pts, is_closed)
                poly_pts = []
            uval = val.upper()
            if uval == "POLYLINE":
                cur_ent, poly_pts, is_closed = "POLYLINE", [], False
            elif uval == "VERTEX":
                cur_ent, cur_pts = "VERTEX", []
            else:
                cur_ent, cur_pts = uval, []
                if uval != "SEQEND":
                    is_closed = False
            x_tmp, x2_tmp = None, None
        elif cur_ent == "LWPOLYLINE":
            if code == "70":
                try: is_closed = bool(int(val) & 1)
                except Exception: pass
            elif code == "10":
                try: x_tmp = float(val)
                except Exception: x_tmp = None
            elif code == "20" and x_tmp is not None:
                try:
                    cur_pts.append([round(x_tmp, 3), round(float(val), 3)])
                    x_tmp = None
                except Exception: pass
        elif cur_ent == "POLYLINE":
            if code == "70":
                try: is_closed = bool(int(val) & 1)
                except Exception: pass
        elif cur_ent == "VERTEX":
            if code == "10":
                try: x_tmp = float(val)
                except Exception: x_tmp = None
            elif code == "20" and x_tmp is not None:
                try:
                    cur_pts = [[round(x_tmp, 3), round(float(val), 3)]]
                    x_tmp = None
                except Exception: pass
        elif cur_ent == "LINE":
            if code == "10":
                try: x_tmp = float(val)
                except Exception: pass
            elif code == "20" and x_tmp is not None:
                try: cur_pts.append([round(x_tmp, 3), round(float(val), 3)])
                except Exception: pass
            elif code == "11":
                try: x2_tmp = float(val)
                except Exception: pass
            elif code == "21" and x2_tmp is not None:
                try: cur_pts.append([round(x2_tmp, 3), round(float(val), 3)])
                except Exception: pass
    if cur_ent == "LWPOLYLINE":
        _flush_lw(cur_pts, is_closed)
    elif cur_ent == "LINE" and len(cur_pts) == 2:
        polylines.append(cur_pts)
    elif len(poly_pts) >= 2:
        _flush_lw(poly_pts, is_closed)
    return polylines

def load_custom_catalog(workspace_dir="workspace"):
    p = os.path.join(workspace_dir, "custom_design_catalog.json")
    if os.path.exists(p):
        try: return json.loads(open(p, "r", encoding="utf-8").read())
        except Exception: pass
    return []

_CAD_BG_CACHE = {}
_SEABED_NPY_CACHE = {}

def load_cad_bg_polylines(workspace_dir, crossing_id):
    for fn in (f"{crossing_id}_cad_bg.json", f"{crossing_id.split('_')[0]}_L1_cad_bg.json"):
        p = os.path.join(workspace_dir, fn)
        if os.path.exists(p):
            try:
                ap = os.path.abspath(p)
                st_f = os.stat(ap)
                sig = (st_f.st_mtime_ns, st_f.st_size)
                hit = _CAD_BG_CACHE.get(ap)
                if hit and hit[0] == sig:
                    return hit[1]
                with open(ap, "r", encoding="utf-8") as fh:
                    data = json.loads(fh.read())
                polys = (data.get("polylines") or []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
                if len(_CAD_BG_CACHE) > 64: _CAD_BG_CACHE.clear()
                _CAD_BG_CACHE[ap] = (sig, polys)
                return polys
            except Exception:
                pass
    return []

def build_crossing_boxes_from_catalog(catalog_list, crossing_id="CR-A1_L1", target_box_id="CR-A1_M15", workspace_dir="workspace"):
    base_cats = list(catalog_list.values()) if isinstance(catalog_list, dict) else list(catalog_list or [])
    custom_cats = load_custom_catalog(workspace_dir)
    merged_map = {str(b.get("name") or b.get("design_box_id")): dict(b) for b in base_cats if (b.get("name") or b.get("design_box_id"))}
    for cb in custom_cats:
        bid = str(cb.get("name") or cb.get("design_box_id") or "")
        if bid:
            merged_map[bid] = dict(cb)
    cats = list(merged_map.values())
    t_hit = next((b for b in cats if str(b.get("name") or b.get("design_box_id")) == str(target_box_id)), None)
    if t_hit and t_hit.get("layer"):
        crossing_id = str(t_hit["layer"])
    layer_boxes = [b for b in cats if str(b.get("layer", "")) == str(crossing_id)] or cats
    boxes_dict = {}
    for b in layer_boxes:
        bid = str(b.get("name") or b.get("design_box_id") or "CR-A1_M15")
        de, dn = float(b.get("design_e", 194541.443)), float(b.get("design_n", 2702613.394))
        s_brg = float(b.get("bearing", 195.854))
        s_brg = (s_brg + 180.0) % 360.0 if s_brg < 180.0 else s_brg
        az = (s_brg - 180.0) % 360.0
        corners, ul, us = _box_corners_cw(de, dn, az, 6.0, 3.0)
        boxes_dict[bid] = {
            "id": bid, "layer": str(b.get("layer", crossing_id)), "design_e": round(de, 3), "design_n": round(dn, 3),
            "bearing": round(s_brg, 3), "azimuth": round(az, 3), "length": 6.0, "width": 3.0,
            "corners": corners, "u_long": ul, "u_short": us,
            "neighbors": {"NNE": None, "SSW": None, "WNW": None, "ESE": None}
        }
    if target_box_id not in boxes_dict and boxes_dict:
        target_box_id = next(iter(boxes_dict.keys()))
    if target_box_id in boxes_dict:
        tb = boxes_dict[target_box_id]
        t_c = np.array([tb["design_e"], tb["design_n"]])
        best_d = {"NNE": 999.0, "SSW": 999.0, "WNW": 999.0, "ESE": 999.0}
        for oid, ob in boxes_dict.items():
            if oid == target_box_id:
                continue
            v = np.array([ob["design_e"], ob["design_n"]]) - t_c
            dist = float(np.hypot(v[0], v[1]))
            if dist <= 12.0:
                al, cr = float(v @ tb["u_long"]), float(v @ tb["u_short"])
                k = ("NNE" if al > 0 else "SSW") if abs(al) >= abs(cr) else ("ESE" if cr > 0 else "WNW")
                if dist < best_d[k]:
                    best_d[k], tb["neighbors"][k] = dist, oid
    return boxes_dict

def idw_interpolate(src_xy, src_z, query_xy, power=2.0):
    src_xy, src_z, query_xy = np.asarray(src_xy, float), np.asarray(src_z, float), np.asarray(query_xy, float)
    if len(src_xy) == 0:
        return np.zeros(len(query_xy), dtype=float)
    if len(src_xy) > 800:
        step = max(1, len(src_xy) // 800)
        src_xy, src_z = src_xy[::step], src_z[::step]
    dx = query_xy[:, 0:1] - src_xy[:, 0][None, :]
    dy = query_xy[:, 1:2] - src_xy[:, 1][None, :]
    d2 = dx * dx + dy * dy
    np.maximum(d2, 1e-8, out=d2)
    w = (1.0 / d2) if power == 2.0 else (1.0 / (d2 ** (power / 2.0)))
    return (w @ src_z) / np.sum(w, axis=1)

def get_or_build_seabed_xyz(workspace_dir, crossing_id, boxes_dict, ref_depth_m=None):
    os.makedirs(workspace_dir, exist_ok=True)
    base_area = str(crossing_id or "CR-A1_L1").split("_")[0]
    candidates = [
        f"{crossing_id}_seabed.npy",
        f"{base_area}_L1_seabed.npy",
        f"{base_area}_seabed.npy",
        "GLOBAL_seabed.npy"
    ]
    for fn in candidates:
        npy_p = os.path.join(workspace_dir, fn)
        if os.path.exists(npy_p):
            try:
                ap = os.path.abspath(npy_p)
                st_f = os.stat(ap)
                sig = (st_f.st_mtime_ns, st_f.st_size)
                hit = _SEABED_NPY_CACHE.get(ap)
                if hit and hit[0] == sig:
                    return hit[1].copy(), "SURVEY_BATHY"
                arr = np.load(ap)
                if arr.ndim == 2 and arr.shape[1] >= 3 and len(arr) >= 1:
                    arr3 = np.ascontiguousarray(arr[:, :3], dtype=float)
                    if len(_SEABED_NPY_CACHE) > 64: _SEABED_NPY_CACHE.clear()
                    _SEABED_NPY_CACHE[ap] = (sig, arr3)
                    return arr3.copy(), "SURVEY_BATHY"
            except Exception:
                pass
    return np.zeros((0, 3), dtype=float), "NO_BATHY_UPLOADED"

def _is_legacy_placeholder_z(val):
    try:
        v = -abs(float(val))
        return abs(v) < 2.0 or abs(v - (-18.20)) < 0.05 or abs(v - (-18.35)) < 0.05 or abs(v - (-18.45)) < 0.05
    except Exception:
        return True

def run_rov_4panel_verification(fix_data, catalog_list, workspace_dir="workspace", cl_tol=0.50, gap_tol=0.50):
    xing_id = str(fix_data.get("crossing_id") or "CR-A1_L1").strip()
    loc_id = str(fix_data.get("design_box_id") or fix_data.get("location_id") or "CR-A1_M15").strip()
    mat_id = str(fix_data.get("physical_tag") or fix_data.get("mattress_id") or "#A046").strip()
    dt_str = str(fix_data.get("install_date") or datetime.utcnow().strftime("%Y-%m-%d %H:%M")).strip()
    usbl_s = str(fix_data.get("usbl_sensor") or "Survey Pole").strip()
    surv_name = resolve_full_surveyor_name(str(fix_data.get("surveyor_name") or fix_data.get("surveyor") or fix_data.get("logged_by") or "Duty Surveyor").strip())
    unit_no = int(float(fix_data.get("unit_no") or (1 if loc_id.endswith("_M15") else 2)))
    boxes_dict = build_crossing_boxes_from_catalog(catalog_list, xing_id, loc_id, workspace_dir)
    tb = boxes_dict.get(loc_id) or next(iter(boxes_dict.values()))
    loc_id, xing_id = tb["id"], tb["layer"]
    des_e, des_n, des_brg, des_az, ul, us = tb["design_e"], tb["design_n"], tb["bearing"], tb["azimuth"], tb["u_long"], tb["u_short"]

    # 1. Load real bathy seabed FIRST so we know the true seabed elevation at the mattress location
    seabed_full_xyz, bathy_src = get_or_build_seabed_xyz(workspace_dir, xing_id, boxes_dict)
    if len(seabed_full_xyz) > 0:
        sb_d = seabed_full_xyz[:, :2] - np.array([des_e, des_n])
        sb_x, sb_y = sb_d @ us, sb_d @ ul
        m_loc = (np.abs(sb_x) <= 24.0) & (np.abs(sb_y) <= 20.0)
        seabed_local_xyz = np.column_stack([sb_x[m_loc], sb_y[m_loc], seabed_full_xyz[m_loc, 2]]) if np.any(m_loc) else np.column_stack([sb_x, sb_y, seabed_full_xyz[:, 2]])
        b_zmin, b_zmax = round(float(np.min(seabed_full_xyz[:, 2])), 2), round(float(np.max(seabed_full_xyz[:, 2])), 2)
        sb_near_global = seabed_full_xyz[m_loc] if np.any(m_loc) else seabed_full_xyz
        seabed_at_center = float(idw_interpolate(sb_near_global[:, :2], sb_near_global[:, 2], np.array([[des_e, des_n]]))[0])
    else:
        seabed_local_xyz = np.zeros((0, 3), dtype=float)
        sb_near_global = np.zeros((0, 3), dtype=float)
        b_zmin, b_zmax = 0.0, 0.0
        seabed_at_center = -54.00

    # Concrete Mattress Thickness = 30 cm (0.30 m) above seabed by default
    try:
        mat_thick = float(fix_data.get("mat_thickness_m") if fix_data.get("mat_thickness_m") is not None and str(fix_data.get("mat_thickness_m")).strip() != "" else 0.30)
        thick_signed = mat_thick if seabed_at_center <= 0 else -mat_thick
    except Exception:
        mat_thick = 0.30
    thick_signed = mat_thick if seabed_at_center <= 0 else -mat_thick

    as_e, as_n = float(fix_data.get("aslaid_e") or fix_data.get("qaqc_e") or des_e), float(fix_data.get("aslaid_n") or fix_data.get("qaqc_n") or des_n)
    raw_z = fix_data.get("aslaid_z")
    wrov_raw_z = None
    if raw_z is not None and str(raw_z).strip() != "" and not _is_legacy_placeholder_z(raw_z):
        try:
            wrov_raw_z = round(-abs(float(raw_z)), 2)
        except Exception:
            wrov_raw_z = None
    if len(sb_near_global) > 0:
        as_z = round(seabed_at_center + thick_signed, 3)
        use_seabed_drape = True
    elif wrov_raw_z is not None:
        as_z = wrov_raw_z
        use_seabed_drape = False
    else:
        as_z = round(seabed_at_center + thick_signed, 3)
        use_seabed_drape = True

    hdg = float(fix_data.get("heading_deg") or fix_data.get("qaqc_brg") or des_brg)
    hdg = round((hdg + 180.0) % 360.0, 3) if hdg < 180.0 else hdg

    c_pts = []
    for i in (1, 2, 3, 4):
        ce, cn, cz = fix_data.get(f"c{i}_e"), fix_data.get(f"c{i}_n"), fix_data.get(f"c{i}_z")
        if ce is not None and cn is not None and str(ce).strip() != "" and str(cn).strip() != "":
            try:
                fe_i, fn_i = float(ce), float(cn)
                if cz is not None and str(cz).strip() != "" and not _is_legacy_placeholder_z(cz) and not use_seabed_drape:
                    zv = -abs(float(cz))
                elif len(sb_near_global) > 0:
                    zv = float(idw_interpolate(sb_near_global[:, :2], sb_near_global[:, 2], np.array([[fe_i, fn_i]]))[0]) + thick_signed
                else:
                    zv = as_z
                c_pts.append([round(fe_i, 3), round(fn_i, 3), round(zv, 3)])
            except Exception:
                pass
    if len(c_pts) != 4:
        c2d, _, _ = _box_corners_cw(as_e, as_n, (hdg - 180.0) % 360.0, 6.0, 3.0)
        if len(sb_near_global) > 0 and use_seabed_drape:
            cz_arr = idw_interpolate(sb_near_global[:, :2], sb_near_global[:, 2], c2d) + thick_signed
            c_pts = [[round(float(p[0]), 3), round(float(p[1]), 3), round(float(z_i), 3)] for p, z_i in zip(c2d, cz_arr)]
        else:
            c_pts = [[round(float(p[0]), 3), round(float(p[1]), 3), round(as_z, 3)] for p in c2d]
    c_arr = np.array(c_pts, dtype=float)
    as_e, as_n, as_z = float(np.mean(c_arr[:, 0])), float(np.mean(c_arr[:, 1])), float(np.mean(c_arr[:, 2]))
    hdg = compute_long_axis_bearing_4c(c_arr)
    act_az = round((hdg - 180.0) % 360.0, 3)

    ug, vg = np.meshgrid(np.linspace(0.0, 1.0, 20), np.linspace(0.0, 1.0, 35))
    uf, vf = ug.ravel(), vg.ravel()
    cleaned_xyz = (np.outer((1 - uf) * (1 - vf), c_arr[0]) + np.outer((1 - uf) * vf, c_arr[1]) + np.outer(uf * vf, c_arr[2]) + np.outer(uf * (1 - vf), c_arr[3]))
    if len(sb_near_global) > 0 and use_seabed_drape:
        seabed_at_center = float(idw_interpolate(sb_near_global[:, :2], sb_near_global[:, 2], np.array([[as_e, as_n]]))[0])
        cleaned_xyz[:, 2] = idw_interpolate(sb_near_global[:, :2], sb_near_global[:, 2], cleaned_xyz[:, :2]) + thick_signed
        as_z = float(np.mean(cleaned_xyz[:, 2]))

    d_en = cleaned_xyz[:, :2] - np.array([des_e, des_n])
    x_local, y_local, z_vals = d_en @ us, d_en @ ul, cleaned_xyz[:, 2]
    c_loc_d = c_arr[:, :2] - np.array([des_e, des_n])
    corners_local = np.column_stack([c_loc_d @ us, c_loc_d @ ul])

    d_brg = round(((hdg - des_brg + 180.0) % 360.0) - 180.0, 3)
    pct_in = float(np.mean((np.abs(x_local) <= 1.50) & (np.abs(y_local) <= 3.00)) * 100.0)

    is_first = bool(fix_data.get("is_first_in_array")) or (unit_no == 1) or ("1st unit" in str(fix_data.get("gap_labels", "")).lower()) or (str(loc_id).endswith("_M15") and str(mat_id).replace("#", "") == "A046")
    off_info = compute_cl_offset_metrics(as_e, as_n, des_e, des_n, des_brg, is_first=is_first, box_id=loc_id, catalog_map=boxes_dict)
    d_along, d_cross = off_info["d_along_m"], off_info["d_cross_m"]
    cl_off = off_info["cl_offset_m"]
    gaps = {k: str(fix_data.get(f"gap_{k}", "") or "").strip() for k in ("nw", "ne", "sw", "se")}
    if not is_first and not any(gaps.values()):
        g1, g2 = float(fix_data.get("gap1_m") or 0.0), float(fix_data.get("gap2_m") or 0.0)
        if g1 > 0: gaps["nw"] = f"{g1:.2f}"
        if g2 > 0: gaps["sw"] = f"{g2:.2f}"
    gap_vals = []
    for k in ("nw", "ne", "sw", "se"):
        if gaps[k]:
            try: gap_vals.append(float(re.sub(r"[^0-9.]", "", gaps[k])))
            except Exception: pass
    max_gap = max(gap_vals) if gap_vals else float(fix_data.get("gap_m") or 0.0)
    gap_lbl_parts = [f"{k.upper()}:{gaps[k]}m" for k in ("nw", "ne", "sw", "se") if gaps[k]]
    gap_labels = "1st Unit (N/A)" if is_first else (" | ".join(gap_lbl_parts) if gap_lbl_parts else str(fix_data.get("gap_labels") or "N/A"))

    verdict = ("VERIFIED - WITHIN DESIGN TOLERANCE" if is_first else "VERIFIED - WITHIN DESIGN & GAP TOLERANCE") if (cl_off <= float(cl_tol) and (is_first or max_gap <= float(gap_tol))) else "ADVISORY - CHECK OFFSET OR GAP TOLERANCE"

    cad_polylines = load_cad_bg_polylines(workspace_dir, xing_id)
    all_grp_c = np.vstack([b["corners"] for b in boxes_dict.values()]) if boxes_dict else np.array([[des_e, des_n]])
    grp_ce = round(0.5 * (float(np.min(all_grp_c[:, 0])) + float(np.max(all_grp_c[:, 0]))), 3)
    grp_cn = round(0.5 * (float(np.min(all_grp_c[:, 1])) + float(np.max(all_grp_c[:, 1]))), 3)
    p1_grp_mode = is_group_centered_crossing(xing_id)

    metrics = {
        "unit_no": unit_no, "crossing_id": xing_id, "location_id": loc_id, "mattress_id": mat_id, "install_date": dt_str, "usbl_sensor": usbl_s, "surveyor_name": surv_name,
        "status": str(fix_data.get("status") or "Completed"), "base_filename": build_base_filename(loc_id, mat_id, dt_str, surv_name),
        "design_e": des_e, "design_n": des_n, "group_center_e": grp_ce, "group_center_n": grp_cn, "p1_group_centered": p1_grp_mode, "design_brg": des_brg, "design_az": des_az,
        "qaqc_e": float(fix_data.get("qaqc_e") or as_e), "qaqc_n": float(fix_data.get("qaqc_n") or as_n), "qaqc_brg": float(fix_data.get("qaqc_brg") or hdg),
        "aslaid_e": round(as_e, 3), "aslaid_n": round(as_n, 3), "aslaid_z": round(as_z, 2),
        "seabed_at_center_z": round(seabed_at_center, 2), "mat_thickness_m": round(mat_thick, 2), "wrov_raw_z": wrov_raw_z, "z_draped": bool(len(sb_near_global) > 0 and use_seabed_drape),
        "heading_deg": hdg, "act_az": act_az, "brg_diff_deg": d_brg,
        "cl_offset_m": round(cl_off, 3), "radial_offset_m": off_info["radial_offset_m"], "perp_offset_m": off_info["perp_offset_m"], "perp_signed_m": off_info["perp_signed_m"], "chain_signed_m": off_info["chain_signed_m"], "offset_mode": off_info["offset_mode"], "end_to_end_row": off_info["end_to_end_row"], "d_along_m": round(d_along, 3), "d_cross_m": round(d_cross, 3), "pct_inside": round(pct_in, 1),
        "corners_enz": c_arr.tolist(), "corners_local": corners_local.tolist(),
        "edge_nne": round(float(np.max(y_local)) - 3.0, 3), "edge_ssw": round(-3.0 - float(np.min(y_local)), 3),
        "edge_ese": round(float(np.max(x_local)) - 1.5, 3), "edge_wnw": round(-1.5 - float(np.min(x_local)), 3),
        "is_first_in_array": is_first, "gaps": gaps, "gap_labels": gap_labels,
        "max_gap_m": round(max_gap, 3), "cl_tol": cl_tol, "gap_tol": gap_tol,
        "bathy_source": bathy_src, "bathy_count": int(len(seabed_full_xyz)),
        "bathy_z_min": b_zmin, "bathy_z_max": b_zmax,
        "cad_polylines": cad_polylines, "cad_poly_count": len(cad_polylines),
        "neighbors": tb["neighbors"], "verdict": verdict,
        "env_wind": fmt_knots(fix_data.get("env_wind")), "env_current": fmt_knots(fix_data.get("env_current")), "remarks": format_remarks_knots(fix_data.get("remarks") or "")
    }
    return boxes_dict, metrics, cleaned_xyz, x_local, y_local, z_vals, seabed_local_xyz, seabed_full_xyz
