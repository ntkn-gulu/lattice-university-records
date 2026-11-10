"""Security Auditor: audit log, chain verification, access-control configuration.
All read-only; the Auditor has no permission that changes data."""
from flask import Blueprint, current_app, redirect, request, url_for

from .. import audit
from ..authz import require, route_access_table
from ..db import run_query
from ..errors import wants_json
from ..policy import (CONDITIONS, EXPLICIT_DENIALS, GRANTS, PERMISSIONS, ROLE_LABELS,
                      SCOPE_LABELS, SOD_CONFLICTS, Role)
from ..security_model import THREATS
from ..validation import EVENT_RE, USERNAME_RE, ValidationError, clean_text, parse_int
from .common import respond

bp = Blueprint("audit", __name__)

RESULTS = ("SUCCESS", "DENIED", "FAILURE")

AUDIT_QUERY_SQL = """
    SELECT id, occurred_at, actor_user_id, actor_username, event_type, target, result,
           details, request_id, encode(prev_hash, 'hex') AS prev_hash, encode(row_hash, 'hex') AS row_hash
    FROM audit_log
    WHERE (%s::text   IS NULL OR event_type = %s)
      AND (%s::text   IS NULL OR result = %s)
      AND (%s::text   IS NULL OR actor_username = %s)
      AND (%s::bigint IS NULL OR id > %s)
    ORDER BY id DESC
    LIMIT %s"""


@bp.get("/audit")
@require("audit.read")
def audit_log():
    event = clean_text(request.args.get("event"), "event", 40, required=False)
    result = clean_text(request.args.get("result"), "result", 10, required=False)
    actor = clean_text(request.args.get("actor"), "actor", 32, required=False)
    if event and not EVENT_RE.match(event):
        raise ValidationError("event", "Unknown event type.")
    if result and result not in RESULTS:
        raise ValidationError("result", "Choose SUCCESS, DENIED or FAILURE.")
    if actor and not USERNAME_RE.match(actor):
        raise ValidationError("actor", "Unknown username format.")
    after_id = parse_int(request.args.get("after"), "after", 0, 10**12)
    limit = parse_int(request.args.get("limit"), "limit", 1, 500, default=100)

    rows = run_query(AUDIT_QUERY_SQL, (event, event, result, result, actor, actor,
                                       after_id, after_id, limit))
    if after_id is not None:                               # live polling: only the new rows
        return respond("audit.html", entries=rows)
    event_types = [r["event_type"] for r in
                   run_query("SELECT DISTINCT event_type FROM audit_log ORDER BY 1")]
    stats = run_query(
        """SELECT count(*) AS total,
                  count(*) FILTER (WHERE result = 'SUCCESS') AS success,
                  count(*) FILTER (WHERE result = 'DENIED')  AS denied,
                  count(*) FILTER (WHERE result = 'FAILURE') AS failure,
                  coalesce(max(id), 0) AS last_id
           FROM audit_log""")[0]
    return respond("audit.html", entries=rows, event_types=event_types, stats=stats,
                   filters={"event": event, "result": result, "actor": actor})


@bp.post("/audit/verify")
@require("audit.verify")
def verify_chain():
    rows = run_query("SELECT id, ok, reason FROM audit_verify()")
    broken = [r for r in rows if not r["ok"]]
    audit_id = audit.write_audit(audit.AUDIT_CHAIN_VERIFIED,
                                 audit.SUCCESS if not broken else audit.FAILURE,
                                 target="audit_log",
                                 details={"rows_checked": len(rows), "broken": len(broken)})
    if not wants_json():                                   # plain form post: back to the log
        return redirect(url_for("audit.audit_log", verified=1))
    return respond("audit.html", ok=not broken, checked=len(rows),
                   broken=broken[:50], rows=[{"id": r["id"], "ok": r["ok"]} for r in rows[-200:]],
                   audit_id=audit_id)


@bp.get("/policy")
@require("policy.read")
def access_policy():
    matrix = [{"permission": p, "resource": res, "operation": op,
               "grants": {role.value: (GRANTS.get(role, {}).get(p).value
                                       if p in GRANTS.get(role, {}) else None) for role in Role},
               "condition": CONDITIONS.get(p)}
              for p, (res, op) in PERMISSIONS.items()]
    assignments = run_query(
        """SELECT u.username, u.display_name, u.is_disabled,
                  array_agg(ur.role_code ORDER BY ur.role_code) AS roles
           FROM users u LEFT JOIN user_roles ur ON ur.user_id = u.id
           GROUP BY u.id ORDER BY u.username""")
    return respond(
        "policy.html",
        roles={r.value: ROLE_LABELS[r] for r in Role},
        scopes={s.value: label for s, label in SCOPE_LABELS.items()},
        matrix=matrix,
        explicit_denials=[{"role": r.value, "permission": p, "reason": why}
                          for r, p, why in EXPLICIT_DENIALS],
        sod_conflicts=[{"roles": [a.value, b.value], "reason": why} for a, b, why in SOD_CONFLICTS],
        routes=route_access_table(current_app),
        assignments=assignments,
        threats=THREATS)
