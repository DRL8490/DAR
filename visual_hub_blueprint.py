import json
import base64, datetime, io, os, re
from flask import Blueprint, jsonify, request, render_template, Response
from flask_login import login_required, current_user

visual_hub_bp = Blueprint("visual_hub_bp", __name__, url_prefix="/visual-hub")

@visual_hub_bp.before_request
def _guard_visual_hub_capability():
    from flask import abort, jsonify, redirect, request, url_for
    from flask_login import current_user
    from permissions import user_has_any_perm, user_has_perm
    if not current_user.is_authenticated:
        if "/api/" in request.path or request.is_json:
            return jsonify({"status": "error", "error": "Authentication required"}), 401
        return redirect(url_for("login", next=request.url))
    is_wsr_preview_read = request.method == "GET" and (
        request.path.startswith("/visual-hub/image/")
        or request.path == "/visual-hub/api/assets"
    )
    allowed = (
        user_has_any_perm(current_user, ("image_portal", "wsr_studio"))
        if is_wsr_preview_read
        else user_has_perm(current_user, "image_portal")
    )
    if not allowed:
        if "/api/" in request.path or request.is_json:
            return jsonify({"status": "error", "error": "Forbidden", "required": ["image_portal"]}), 403
        abort(403)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PERSISTENT_IMAGE_DIR = os.path.join(BASE_DIR, "assets", "current_wsr_images")
os.makedirs(PERSISTENT_IMAGE_DIR, exist_ok=True)

ALLOWED_SCOPES = ("ONSHORE", "NEARSHORE", "OFFSHORE")
DELETED_SCOPE = "__DELETED__"
SCOPE_PREFIX = {"ONSHORE": "on", "NEARSHORE": "nr", "OFFSHORE": "off"}
MIME_BY_EXT = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}

CANONICAL_SLOTS = [
    {"id": "img_on_ahdd", "title": "Taichung AHDD Site", "scope": "ONSHORE", "kind": "chart", "default_date": "2026-October-13", "has_date": True},
    {"id": "img_on_tienli", "title": "Taichung Tienli Site", "scope": "ONSHORE", "kind": "chart", "default_date": "2026-September-20", "has_date": True},
    {"id": "img_on_tienli_photo", "title": "Taichung Tienli Site (Photo)", "scope": "ONSHORE", "kind": "photo", "default_date": "", "has_date": False},
    {"id": "img_on_b37", "title": "Taichung Berth 37 Site", "scope": "ONSHORE", "kind": "chart", "default_date": "2026-September-20", "has_date": True},
    {"id": "img_on_b37_photo", "title": "Taichung Berth 37 Site (Photo)", "scope": "ONSHORE", "kind": "photo", "default_date": "", "has_date": False},
    {"id": "img_on_tunghsiao", "title": "Tunghsiao Temp Platform AHDD", "scope": "ONSHORE", "kind": "chart", "default_date": "2026-September-20", "has_date": True},
    {"id": "img_on_tunghsiao_photo", "title": "Tunghsiao Temp Platform (Photo)", "scope": "ONSHORE", "kind": "photo", "default_date": "", "has_date": False},
    {"id": "img_nr_t1_float", "title": "Trench 1 Floatation CH-265 to CH180", "scope": "NEARSHORE", "kind": "chart", "default_date": "2026-Sept-28", "has_date": True},
    {"id": "img_nr_t1_main", "title": "Trench 1 CH180 to CH1340", "scope": "NEARSHORE", "kind": "chart", "default_date": "2026-Sept-28", "has_date": True},
    {"id": "img_nr_t8", "title": "Trench 8 Tunghsiao", "scope": "NEARSHORE", "kind": "chart", "default_date": "2026-Sept-27", "has_date": True},
    {"id": "img_nr_midline", "title": "Midline Tie-In Tunghsiao", "scope": "NEARSHORE", "kind": "chart", "default_date": "2026-September-27", "has_date": True},
    {"id": "img_nr_dump_tc", "title": "Dumping Area Taichung", "scope": "NEARSHORE", "kind": "chart", "default_date": "2026-September-28", "has_date": True},
    {"id": "img_nr_dump_ts", "title": "Dumping Area Tunghsiao", "scope": "NEARSHORE", "kind": "chart", "default_date": "2026-September-28", "has_date": True},
    {"id": "img_off_matt_1", "title": "Concrete Mattress Crossings A1,2 / B1,2", "scope": "OFFSHORE", "kind": "chart", "default_date": "2026-July-29", "has_date": True},
    {"id": "img_off_matt_3", "title": "Concrete Mattress Crossings A3 / B3", "scope": "OFFSHORE", "kind": "chart", "default_date": "2026-August-17", "has_date": True},
    {"id": "img_off_fengmiao", "title": "Fengmiao OEC1/OEC2 Crossings", "scope": "OFFSHORE", "kind": "chart", "default_date": "2026-August-30", "has_date": True},
]
CANONICAL_MAP = {s["id"]: s for s in CANONICAL_SLOTS}

def _db_models():
    import app as app_mod
    return app_mod.db, app_mod.WsrImageAsset

def _actor_name() -> str:
    if current_user and getattr(current_user, "is_authenticated", False):
        return (getattr(current_user, "name", "") or getattr(current_user, "email", "") or "Surveyor").strip()
    return "Surveyor"

def is_excel_table_slot(img_id: str) -> bool:
    return str(img_id or "").strip().lower().startswith("img_tbl_")

def make_custom_slot_id(scope: str, title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", (title or "slot").lower()).strip("_")[:36] or "slot"
    return f"img_{SCOPE_PREFIX.get(scope, 'fld')}_{slug}"

def find_disk_image(img_id: str):
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        p = os.path.join(PERSISTENT_IMAGE_DIR, f"{img_id}{ext}")
        if os.path.exists(p):
            return p, ext
    return None, None

def write_disk_cache(img_id: str, ext: str, raw_bytes: bytes):
    for old_ext in (".png", ".jpg", ".jpeg", ".webp"):
        old_p = os.path.join(PERSISTENT_IMAGE_DIR, f"{img_id}{old_ext}")
        if old_ext != ext and os.path.exists(old_p):
            try: os.remove(old_p)
            except Exception: pass
    try:
        with open(os.path.join(PERSISTENT_IMAGE_DIR, f"{img_id}{ext}"), "wb") as f:
            f.write(raw_bytes)
    except Exception:
        pass

def optimize_image_bytes(raw_bytes: bytes, orig_ext: str = ".png"):
    ext = (orig_ext or ".png").lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp"): ext = ".png"
    try:
        from PIL import Image, ImageOps
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw_bytes)))
        if max(im.size) > 1800:
            im.thumbnail((1800, 1800), Image.Resampling.LANCZOS)
        has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
        buf = io.BytesIO()
        if ext in (".jpg", ".jpeg") or (not has_alpha and len(raw_bytes) > 650_000):
            if im.mode != "RGB": im = im.convert("RGB")
            im.save(buf, format="JPEG", quality=86, optimize=True)
            out, ext = buf.getvalue(), ".jpg"
        else:
            im.save(buf, format="PNG", optimize=True)
            out, ext = buf.getvalue(), ".png"
        return out, ext, MIME_BY_EXT[ext], max(1, round(len(out) / 1024))
    except Exception:
        return raw_bytes, ext, MIME_BY_EXT.get(ext, "image/png"), max(1, round(len(raw_bytes) / 1024))

def compute_freshness(updated_at, has_db_img: bool, has_disk_img: bool):
    if not has_db_img and not has_disk_img: return "empty", "No Image"
    if not has_db_img: return "disk_seed", "Disk Seed"
    if not updated_at: return "aging", "Aging"
    days = (datetime.datetime.utcnow() - updated_at).days
    return ("fresh", "Updated This Week") if days <= 7 else ("aging", f"Aging ({days}d)")

# --- VISUAL_HUB_ROUTES_ANCHOR ---
def _serialize_slot(slot_id, title, scope, kind, has_date, default_date, rec, is_custom=False):
    has_db = bool(rec and rec.data_b64)
    disk_p, _ = find_disk_image(slot_id)
    has_disk = bool(disk_p)
    f_code, f_lbl = compute_freshness(rec.updated_at if rec else None, has_db, has_disk)
    ver = int(rec.updated_at.timestamp()) if (rec and rec.updated_at) else 0
    s_date = (rec.survey_date if (rec and rec.survey_date) else default_date) or ""
    kb = (rec.file_size_kb if (rec and rec.file_size_kb) else (max(1, round(os.path.getsize(disk_p) / 1024)) if has_disk else 0))
    return {
        "id": slot_id, "title": (rec.title if (rec and rec.title) else title), "scope": scope,
        "kind": kind, "has_date": has_date, "survey_date": s_date, "is_custom": bool(is_custom),
        "updated_by": (rec.updated_by if rec else "") or ("Disk Seed" if has_disk else ""),
        "updated_at": rec.updated_at.strftime("%Y-%m-%d %H:%M UTC") if (rec and rec.updated_at) else "",
        "freshness_code": f_code, "freshness_label": f_lbl, "file_size_kb": kb,
        "has_image": has_db or has_disk, "image_url": f"/visual-hub/image/{slot_id}?v={ver}" if (has_db or has_disk) else "",
    }

ORDER_STATE_KEY = "visual_hub_slot_order"

def _load_slot_order():
    try:
        import app as app_mod
        rec = app_mod.WsrState.query.filter_by(key=ORDER_STATE_KEY).first()
        if rec and rec.data_json:
            arr = json.loads(rec.data_json)
            if isinstance(arr, list):
                return [str(x).strip() for x in arr if str(x).strip()]
    except Exception:
        pass
    return []

def _save_slot_order(order_list):
    import app as app_mod
    db, WsrState = app_mod.db, app_mod.WsrState
    now, actor = datetime.datetime.utcnow(), _actor_name()
    rec = WsrState.query.filter_by(key=ORDER_STATE_KEY).first()
    if order_list is None:
        if rec:
            db.session.delete(rec)
            db.session.commit()
        return
    clean, seen = [], set()
    for x in order_list:
        s = str(x or "").strip()
        if s and (not is_excel_table_slot(s)) and (s not in seen):
            seen.add(s)
            clean.append(s)
    payload = json.dumps(clean)
    if not rec:
        db.session.add(WsrState(key=ORDER_STATE_KEY, data_json=payload, updated_by=actor, updated_at=now))
    else:
        rec.data_json, rec.updated_by, rec.updated_at = payload, actor, now
    db.session.commit()

def list_visual_hub_assets():
    _, WsrImageAsset = _db_models()
    recs = {r.img_id: r for r in WsrImageAsset.query.all() if not is_excel_table_slot(r.img_id)}
    items = []
    for s in CANONICAL_SLOTS:
        rec = recs.pop(s["id"], None)
        if rec and rec.scope == DELETED_SCOPE: continue
        items.append(_serialize_slot(s["id"], s["title"], s["scope"], s["kind"], s["has_date"], s["default_date"], rec, False))
    for r in sorted(recs.values(), key=lambda x: x.img_id):
        if r.scope == DELETED_SCOPE: continue
        if r.is_custom or (r.scope in ALLOWED_SCOPES):
            sc = r.scope if r.scope in ALLOWED_SCOPES else "ONSHORE"
            items.append(_serialize_slot(r.img_id, r.title or r.img_id, sc, "chart", True, "", r, True))
    saved_order = _load_slot_order()
    if saved_order:
        rank = {sid: idx for idx, sid in enumerate(saved_order)}
        items = [it for _, it in sorted(enumerate(items), key=lambda pair: (rank.get(pair[1]["id"], 100000 + pair[0]), pair[0]))]
    for idx, it in enumerate(items, 1):
        it["order_num"] = idx
    return items

@visual_hub_bp.route("", methods=["GET"])
@visual_hub_bp.route("/", methods=["GET"])
@login_required
def hub_index():
    return render_template("visual_hub.html", user=current_user)

@visual_hub_bp.route("/api/assets", methods=["GET"])
@login_required
def api_list_assets():
    items = list_visual_hub_assets()
    counts = {"ALL": len(items), "FRESH": sum(1 for x in items if x["freshness_code"] == "fresh"),
              "AGING": sum(1 for x in items if x["freshness_code"] in ("aging", "disk_seed")),
              "EMPTY": sum(1 for x in items if x["freshness_code"] == "empty")}
    for sc in ALLOWED_SCOPES:
        counts[sc] = sum(1 for x in items if x["scope"] == sc)
    return jsonify({"slots": items, "counts": counts})

@visual_hub_bp.route("/image/<img_id>", methods=["GET"])
@login_required
def serve_image(img_id):
    if is_excel_table_slot(img_id): return jsonify({"error": "Excel tables are managed inside WSR only"}), 403
    _, WsrImageAsset = _db_models()
    rec = WsrImageAsset.query.filter_by(img_id=img_id).first()
    if rec and rec.scope == DELETED_SCOPE: return jsonify({"error": "Slot deleted"}), 404
    if rec and rec.data_b64:
        raw = base64.b64decode(rec.data_b64)
        mime = rec.mime_type or MIME_BY_EXT.get((rec.ext or ".png").lower(), "image/png")
        return Response(raw, mimetype=mime, headers={"Cache-Control": "no-store"})
    disk_p, ext = find_disk_image(img_id)
    if disk_p:
        with open(disk_p, "rb") as f:
            return Response(f.read(), mimetype=MIME_BY_EXT.get(ext, "image/png"), headers={"Cache-Control": "no-store"})
    return jsonify({"error": "Image not found"}), 404

@visual_hub_bp.route("/api/upload/<img_id>", methods=["POST"])
@login_required
def api_upload_slot(img_id):
    if is_excel_table_slot(img_id): return jsonify({"error": "Excel tables are managed inside WSR only"}), 403
    db, WsrImageAsset = _db_models()
    canon, rec = CANONICAL_MAP.get(img_id), WsrImageAsset.query.filter_by(img_id=img_id).first()
    if not canon and not rec: return jsonify({"error": "Unknown slot"}), 404
    data = request.form if request.form else (request.get_json(silent=True) or {})
    f = request.files.get("file")
    now, actor = datetime.datetime.utcnow(), _actor_name()
    if f and f.filename:
        opt, ext, mime, kb = optimize_image_bytes(f.read(), os.path.splitext(f.filename)[1].lower() or ".png")
        b64_str = base64.b64encode(opt).decode("ascii")
        write_disk_cache(img_id, ext, opt)
    elif rec and rec.data_b64:
        b64_str, ext, mime, kb = rec.data_b64, rec.ext or ".png", rec.mime_type or "image/png", rec.file_size_kb or 0
    else:
        disk_p, d_ext = find_disk_image(img_id)
        if disk_p:
            with open(disk_p, "rb") as df: raw = df.read()
            b64_str, ext, mime, kb = base64.b64encode(raw).decode("ascii"), d_ext, MIME_BY_EXT.get(d_ext, "image/png"), max(1, round(len(raw) / 1024))
        else:
            b64_str, ext, mime, kb = "", ".png", "image/png", 0
    s_date = data.get("survey_date").strip() if "survey_date" in data else ((rec.survey_date if rec else "") or (canon["default_date"] if canon else ""))
    title = (data.get("title") or "").strip() or (rec.title if rec else "") or (canon["title"] if canon else img_id)
    scope = (canon["scope"] if canon else (rec.scope or "ONSHORE"))
    if not rec:
        rec = WsrImageAsset(img_id=img_id, ext=ext, data_b64=b64_str, updated_by=actor, updated_at=now,
                            survey_date=s_date, scope=scope, title=title, mime_type=mime, file_size_kb=kb, is_custom=False)
        db.session.add(rec)
    else:
        rec.ext, rec.data_b64, rec.updated_by, rec.updated_at = ext, b64_str, actor, now
        rec.survey_date, rec.scope, rec.title, rec.mime_type, rec.file_size_kb = s_date, scope, title, mime, kb
    db.session.commit()
    slot_out = _serialize_slot(img_id, title, scope, canon["kind"] if canon else "chart", canon["has_date"] if canon else True, canon["default_date"] if canon else "", rec, bool(rec.is_custom))
    return jsonify({"ok": True, "slot": slot_out})

@visual_hub_bp.route("/api/slots", methods=["POST"])
@login_required
def api_create_slot():
    db, WsrImageAsset = _db_models()
    data = request.form if request.form else (request.get_json(silent=True) or {})
    title, scope = (data.get("title") or "").strip(), (data.get("scope") or "").strip().upper()
    if not title or scope not in ALLOWED_SCOPES: return jsonify({"error": "Valid title and scope (ONSHORE/NEARSHORE/OFFSHORE) required"}), 400
    base_id, img_id, n = make_custom_slot_id(scope, title), "", 2
    img_id = base_id
    while img_id in CANONICAL_MAP or WsrImageAsset.query.filter_by(img_id=img_id).first():
        img_id = f"{base_id}_{n}"; n += 1
    f = request.files.get("file")
    if f and f.filename:
        opt, ext, mime, kb = optimize_image_bytes(f.read(), os.path.splitext(f.filename)[1].lower() or ".png")
        b64_str = base64.b64encode(opt).decode("ascii")
        write_disk_cache(img_id, ext, opt)
    else:
        b64_str, ext, mime, kb = "", ".png", "image/png", 0
    rec = WsrImageAsset(img_id=img_id, ext=ext, data_b64=b64_str, updated_by=_actor_name(), updated_at=datetime.datetime.utcnow(),
                        survey_date=(data.get("survey_date") or "").strip(), scope=scope, title=title, mime_type=mime, file_size_kb=kb, is_custom=True)
    db.session.add(rec); db.session.commit()
    return jsonify({"ok": True, "slot": _serialize_slot(img_id, title, scope, "chart", True, "", rec, True)}), 201

@visual_hub_bp.route("/api/slots/<img_id>", methods=["DELETE"])
@login_required
def api_delete_slot(img_id):
    if is_excel_table_slot(img_id): return jsonify({"error": "Excel table slots are managed inside WSR only"}), 403
    db, WsrImageAsset = _db_models()
    rec = WsrImageAsset.query.filter_by(img_id=img_id).first()
    if img_id in CANONICAL_MAP:
        now, actor = datetime.datetime.utcnow(), _actor_name()
        if not rec:
            rec = WsrImageAsset(img_id=img_id, ext=".png", data_b64="", updated_by=actor, updated_at=now,
                                survey_date="", scope=DELETED_SCOPE, title="", mime_type="", file_size_kb=0, is_custom=False)
            db.session.add(rec)
        else:
            rec.data_b64, rec.survey_date, rec.scope, rec.file_size_kb = "", "", DELETED_SCOPE, 0
            rec.updated_by, rec.updated_at = actor, now
        db.session.commit()
    else:
        if not rec or rec.scope == DELETED_SCOPE: return jsonify({"error": "Slot not found"}), 404
        db.session.delete(rec); db.session.commit()
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        p = os.path.join(PERSISTENT_IMAGE_DIR, f"{img_id}{ext}")
        if os.path.exists(p):
            try: os.remove(p)
            except Exception: pass
    return jsonify({"ok": True, "deleted": img_id})

@visual_hub_bp.route("/api/reorder", methods=["POST"])
@login_required
def api_reorder_slots():
    data = request.get_json(silent=True) or {}
    if data.get("reset"):
        _save_slot_order(None)
        return jsonify({"ok": True, "slots": list_visual_hub_assets()})
    order = data.get("order")
    if not isinstance(order, list) or not order:
        return jsonify({"error": "Non-empty order list required"}), 400
    _save_slot_order(order)
    return jsonify({"ok": True, "slots": list_visual_hub_assets()})
