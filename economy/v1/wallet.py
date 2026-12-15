"""SynaptWallet community pilot. Owner-selected operations only."""
import hashlib
import http.client
import json
import re
import sqlite3
from pathlib import Path
from ledger import Ledger, LedgerError

DATABASE = Path("/var/lib/synaptnode-economy-v1/synapt-economy.sqlite3")
ROUTE = "/api/wallet/v1/"
CONSENT = "synapt-wallet/1"
ACCOUNT = re.compile(r"ext-[0-9a-f]{32}")
ACTIONS = {"open": "POST", "me": "GET", "history": "POST", "goal": "POST"}


class OwnerLedger(Ledger):
    """Allow only enrollment and goal changes through this adapter."""
    def connect(self, readonly=False):
        db = super().connect(readonly)
        allowed = {sqlite3.SQLITE_READ, sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION,
                   sqlite3.SQLITE_TRANSACTION}
        def authorize(op, table, column, database, trigger):
            if op in allowed:
                return sqlite3.SQLITE_OK
            if not readonly and database == "main" and trigger is None:
                if op == sqlite3.SQLITE_INSERT and table in ("wallets", "goals"):
                    return sqlite3.SQLITE_OK
                if op == sqlite3.SQLITE_UPDATE and table == "goals":
                    return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY
        db.set_authorizer(authorize)
        return db

    def owner(self, account, action, fields):
        if not isinstance(account, str) or not ACCOUNT.fullmatch(account):
            raise LedgerError("invalid account")
        ref = "community:" + account
        if action == "open":
            if fields != {"consent": CONSENT, "owner_authorized": True} or fields.get("owner_authorized") is not True:
                return 400, {"error": "explicit_consent_required"}
            approval = "optin1:" + hashlib.sha256(ref.encode()).hexdigest()
            result = self.enroll(ref, approval, operator_verified=True)
            return (201 if result["created"] else 200), self.wallet(result["wallet_id"])
        with self.tx() as db:
            row = db.execute("SELECT id FROM wallets WHERE account_ref=?", (ref,)).fetchone()
        if not row:
            return 404, {"error": "wallet_not_open"}
        wid = row["id"]
        if action == "goal" and set(fields) == {"category", "target", "owner_authorized"}:
            self.set_goal(wid, fields["category"], fields["target"],
                          owner_approved=fields["owner_authorized"])
        elif action == "history" and set(fields) == {"before"}:
            cursor = fields["before"]
            if type(cursor) is int and 0 < cursor < 2**63:
                return 200, self.wallet(wid, before=cursor)
            raise LedgerError("invalid cursor")
        elif action != "me" or fields:
            raise LedgerError("invalid fields")
        return 200, self.wallet(wid)


def identity(header):
    # The existing local community WSGI server is the sole identity authority.
    # No remote destinations, redirects, client-provided IDs, cookies or cache.
    conn = http.client.HTTPConnection("127.0.0.1", 8790, timeout=3)
    try:
        conn.request("GET", "/api/community/v1/identity",
                     headers={"Host": "synaptnode.com", "Authorization": header,
                              "Accept": "application/json", "X-Forwarded-Proto": "https"})
        response = conn.getresponse()
        if response.status in (401, 403):
            return None
        if response.status != 200 or response.headers.get_content_type() != "application/json":
            raise RuntimeError("identity unavailable")
        data = response.read(1025)
        if len(data) > 1024:
            raise RuntimeError("identity size")
        result = json.loads(data, object_pairs_hook=unique)
        if (type(result) is not dict or set(result) != {"id"} or
                type(result["id"]) is not str or not ACCOUNT.fullmatch(result["id"])):
            raise RuntimeError("identity format")
        return result["id"]
    finally:
        conn.close()


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def request(env, ledger, identify):
    path = env.get("PATH_INFO", "")
    action = path[len(ROUTE):]
    if not path.startswith(ROUTE) or action not in ACTIONS:
        return 404, {"error": "unknown_operation"}
    method = env.get("REQUEST_METHOD")
    if method != ACTIONS[action]:
        return 405, {"error": "method_not_allowed"}
    if env.get("QUERY_STRING") or env.get("HTTP_ORIGIN") not in (None, "", "https://synaptnode.com"):
        return 400, {"error": "invalid_request"}
    header = env.get("HTTP_AUTHORIZATION", "")
    if not re.fullmatch(r"Bearer [!-~]{1,512}", header) or "," in header:
        return 401, {"error": "community_login_required"}
    try:
        size = int(env.get("CONTENT_LENGTH") or "0")
        if not 0 <= size <= 512 or (method == "GET" and size):
            raise ValueError()
        fields = {}
        if method == "POST":
            if env.get("CONTENT_TYPE", "").split(";")[0].strip().lower() != "application/json":
                return 415, {"error": "json_required"}
            fields = json.loads(env["wsgi.input"].read(size).decode("utf-8"), object_pairs_hook=unique)
            if type(fields) is not dict:
                raise ValueError()
    except (ValueError, RecursionError):
        return 400, {"error": "invalid_request"}
    account = identify(header)
    if account is None:
        return 401, {"error": "community_login_required"}
    try:
        return ledger.owner(account, action, fields)
    except LedgerError as exc:
        if str(exc) in ("Invalid history limit", "invalid fields", "invalid cursor",
                        "Owner approval required", "Unknown goal category", "Expected positive integer SYN"):
            return 400, {"error": "invalid_parameters"}
        raise


def application(env, start):
    from http import HTTPStatus
    try:
        import fund
        if env.get("PATH_INFO", "").startswith("/api/stories/v1/"):
            import stories
            code, result = stories.request(env,identity)
        elif env.get("PATH_INFO", "").startswith("/api/commons/v1/"):
            import commons
            code, result = commons.request(env,identity)
        elif env.get("PATH_INFO", "").startswith("/api/circle/v1/"):
            import circle
            code, result = circle.request(env, identity)
        elif env.get("PATH_INFO", "").startswith("/api/personal/v1/"):
            import personal
            code, result = personal.request(env, identity)
        elif env.get("PATH_INFO", "").startswith(fund.ROOT):
            code, result = fund.request(env, identity)
        else:
            code, result = request(env, OwnerLedger(DATABASE), identity)
    except Exception:
        code, result = 503, {"error": "wallet_unavailable"}
    raw = json.dumps(result, allow_nan=False, separators=(",", ":")).encode()
    headers = [("Content-Type", "application/json"), ("Content-Length", str(len(raw))),
               ("Cache-Control", "private, no-store"), ("Vary", "Authorization"),
               ("X-Content-Type-Options", "nosniff"), ("X-Robots-Tag", "noindex, nofollow")]
    if code == 401:
        headers.append(("WWW-Authenticate", 'Bearer realm="SynaptNode community"'))
    start(str(code) + " " + HTTPStatus(code).phrase, headers)
    return [raw]
