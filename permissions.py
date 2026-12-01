import json
from functools import wraps
from flask import abort, jsonify, redirect, request, url_for
from flask_login import current_user

SUPER_ADMIN_EMAILS = {"daryll.enano@nmdc-group.com"}

CAPABILITY_GROUPS = [
    ("reporting", "Reporting & Visuals"),
    ("operations", "Operations & Tracking"),
    ("governance", "Admin & Governance"),
    ("system", "System / High-Privilege"),
]

CAPABILITY_REGISTRY = [
    {"key": "wsr_studio", "label": "WSR V13 Studio", "group": "reporting", "url": "/wsr", "high_priv": False},
    {"key": "reports_gen", "label": "Reports Generator", "group": "reporting", "url": "/reports", "high_priv": False},
    {"key": "image_portal", "label": "Image Portal", "group": "reporting", "url": "/visual-hub", "high_priv": False},
    {"key": "mti_tracker", "label": "MTI Mattress Tracker", "group": "operations", "url": "/mti", "high_priv": False},
    {"key": "live_analytics", "label": "Live Analytics", "group": "operations", "url": "/admin_dashboard#analytics", "high_priv": False},
    {"key": "kpi_preview", "label": "Preview KPI Register", "group": "operations", "url": "/admin_dashboard#kpi", "high_priv": False},
    {"key": "task_archive", "label": "Task Archive", "group": "operations", "url": "/archive", "high_priv": False},
    {"key": "admin_board", "label": "Admin Task Board", "group": "governance", "url": "/admin_dashboard", "high_priv": False},
    {"key": "system_config", "label": "System Config", "group": "system", "url": "/system_config_hidden", "high_priv": True},
    {"key": "manage_users", "label": "Manage Users & Roles", "group": "system", "url": "/manage_users", "high_priv": True},
    {"key": "db_cleanup", "label": "DB Cleanup", "group": "system", "url": "/cleanup", "high_priv": True},
    {"key": "legacy_migrate", "label": "Legacy Excel Migrate", "group": "system", "url": "/migrate", "high_priv": True},
    {"key": "wipe_presets", "label": "Wipe All Presets", "group": "system", "url": "/wipe_all_presets", "high_priv": True},
]

CAPABILITY_BY_KEY = {c["key"]: c for c in CAPABILITY_REGISTRY}
VALID_CAPABILITY_KEYS = [c["key"] for c in CAPABILITY_REGISTRY]

QUICK_STAMP_PRESETS = {
    "field_surveyor": {"label": "Field Surveyor", "perms": ["image_portal", "mti_tracker"]},
    "offshore_lead": {"label": "Offshore Lead", "perms": ["image_portal", "mti_tracker", "reports_gen", "wsr_studio", "kpi_preview"]},
    "chief_reliever": {"label": "Chief Reliever", "perms": ["wsr_studio", "reports_gen", "image_portal", "mti_tracker", "live_analytics", "kpi_preview", "task_archive", "admin_board"]},
    "clear_all": {"label": "Clear All", "perms": []},
}

def is_super_admin_user(user):
    if not user or not getattr(user, "is_authenticated", True):
        return False
    email = (getattr(user, "email", "") or "").strip().lower()
    return bool(getattr(user, "is_super_admin", False) or email in SUPER_ADMIN_EMAILS)

def get_user_perms(user):
    if not user:
        return []
    if is_super_admin_user(user):
        return list(VALID_CAPABILITY_KEYS)
    raw = getattr(user, "permissions_json", None) or "[]"
    try:
        parsed = json.loads(raw) if isinstance(raw, str) else list(raw)
    except Exception:
        parsed = []
    allowed = {k for k in parsed if k in CAPABILITY_BY_KEY}
    return [k for k in VALID_CAPABILITY_KEYS if k in allowed]

def set_user_perms_json(perms):
    allowed = {k for k in (perms or []) if k in CAPABILITY_BY_KEY}
    ordered = [k for k in VALID_CAPABILITY_KEYS if k in allowed]
    return json.dumps(ordered)

def user_has_perm(user, perm_key):
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if not getattr(user, "is_active", True) or not getattr(user, "is_approved", True):
        return False
    if is_super_admin_user(user):
        return True
    return perm_key in get_user_perms(user)

def user_has_any_perm(user, perm_keys):
    return any(user_has_perm(user, k) for k in perm_keys)

def can_manage_target_user(actor, target, allow_super_meta=False):
    if not user_has_perm(actor, "manage_users"):
        return False, "Missing Manage Users & Roles permission."
    if not target:
        return False, "Target user not found."
    if is_super_admin_user(target):
        if allow_super_meta and is_super_admin_user(actor):
            return True, ""
        return False, "Super Admin accounts are protected and cannot be modified or stripped of access."
    return True, ""

def _deny_access(missing):
    if request.path.startswith("/api/") or request.is_json:
        return jsonify({"status": "error", "error": "Forbidden", "required": list(missing)}), 403
    abort(403)

def require_perm(*perm_keys):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                if request.path.startswith("/api/") or request.is_json:
                    return jsonify({"status": "error", "error": "Authentication required"}), 401
                return redirect(url_for("login", next=request.url))
            if not user_has_any_perm(current_user, perm_keys):
                return _deny_access(perm_keys)
            return fn(*args, **kwargs)
        return wrapper
    return decorator

def require_super_admin(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("login", next=request.url))
        if not is_super_admin_user(current_user):
            return _deny_access(("super_admin",))
        return fn(*args, **kwargs)
    return wrapper
