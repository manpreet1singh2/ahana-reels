"""Official Instagram content publishing through graph.facebook.com.

Facebook Login (a Page or System User token) is required, because Meta offers
direct upload of a local file only on that route. No public file hosting is needed.
"""
from __future__ import annotations

from pathlib import Path

import requests

from . import db, net, secrets

SCOPES = {"instagram_basic", "instagram_content_publish", "pages_read_engagement", "pages_show_list"}


class ApiError(RuntimeError):
    """Meta answered and said no. Nothing was published by this call."""
    def __init__(self, status: int, err: dict):
        self.status, self.code, self.sub = status, err.get("code"), err.get("error_subcode")
        self.transient = bool(err.get("is_transient")) or self.code in (1, 2, 4, 17, 32, 613) or status >= 500
        self.auth = self.code in (102, 190) or status == 401
        self.limited = self.code in (4, 9, 17, 32, 613) or self.sub == 2207042
        super().__init__(secrets.redact(f"{err.get('message', 'error')} (code {self.code}/{self.sub}, HTTP {status})"))


class Unknown(RuntimeError):
    """No usable answer. The call may or may not have taken effect."""


class Processing(Unknown):
    """The upload host took the whole file and then answered 'ProcessingFailedError'.

    Meta processes the video inside the upload request and gives up after roughly half a
    minute, which longer Reels often exceed. The container is not lost by that answer: it
    stays IN_PROGRESS and usually finishes moments later, so it has to be watched, not replaced."""


class Client:
    def __init__(self, cfg: dict):
        self.c = cfg["instagram"]
        self.token = secrets.get("ig_token")
        if not self.token:
            raise PermissionError("No Instagram token saved. Run: ./factoryctl instagram connect")

    def call(self, method: str, path: str, **params) -> dict:
        kw = {"params": params} if method == "GET" else {"data": params}
        try:
            r = net.request(method, f"{self.c['graph_base']}/{self.c['api_version']}/{path}", headers={"Authorization": f"Bearer {self.token}"}, timeout=60, **kw)
            return self._read(r)
        except requests.RequestException as e:
            raise Unknown(secrets.redact(f"{type(e).__name__} on {method} {path}"))

    @staticmethod
    def _read(r) -> dict:
        try:
            j = r.json()
        except ValueError:
            raise Unknown(f"HTTP {r.status_code} without a readable answer")
        if "error" in j or r.status_code >= 400:
            e = j.get("error") if isinstance(j.get("error"), dict) else {"message": str(j)[:300]}
            if r.status_code >= 500:
                raise Unknown(secrets.redact(f"HTTP {r.status_code}: {e.get('message')}"))
            raise ApiError(r.status_code, e)
        return j

    # ---- account
    def accounts(self) -> list[dict]:
        out, after = [], None
        for _ in range(10):
            p = {"fields": "name,instagram_business_account{id,username}", "limit": 100, **({"after": after} if after else {})}
            j = self.call("GET", "me/accounts", **p)
            out += [{"page": a["name"], **a["instagram_business_account"]} for a in j.get("data", []) if a.get("instagram_business_account")]
            after = j.get("paging", {}).get("cursors", {}).get("after") if j.get("paging", {}).get("next") else None
            if not after:
                break
        return out

    def token_info(self) -> dict:
        return self.call("GET", "debug_token", input_token=self.token)["data"]

    # ---- publishing
    def create(self, caption: str, cover_ms: int = 1200) -> str:
        return self.call("POST", f"{db.get('ig_account')['id']}/media", media_type="REELS", upload_type="resumable", caption=caption, thumb_offset=cover_ms,
                         share_to_feed=str(self.c["share_to_feed"]).lower(), is_ai_generated=str(self.c["is_ai_generated"]).lower())["id"]

    def create_story(self, ai_label: bool = True) -> str:
        """A video Story. Stories take no caption, link or sticker through the API; Instagram's
        AI label is asked for like on a Reel."""
        kw = {"media_type": "STORIES", "upload_type": "resumable"}
        if ai_label and self.c["is_ai_generated"]:
            kw["is_ai_generated"] = "true"
        return self.call("POST", f"{db.get('ig_account')['id']}/media", **kw)["id"]

    def upload(self, container: str, path: Path) -> None:
        with open(path, "rb") as f:
            try:
                r = net.request("POST", f"{self.c['upload_base']}/ig-api-upload/{self.c['api_version']}/{container}", data=f, timeout=600,
                                headers={"Authorization": f"OAuth {self.token}", "offset": "0", "file_size": str(path.stat().st_size), "Content-Type": "application/octet-stream"})
            except requests.RequestException as e:
                raise Unknown(f"{type(e).__name__} during upload")
        try:
            ok = self._read(r).get("success")
        except ApiError as e:
            # The upload host answers with its own error shape. Nothing is public at this
            # stage, so a failed upload is always safe to repeat with a fresh container.
            kind = Processing if "ProcessingFailedError" in r.text else Unknown
            raise kind(f"upload refused (HTTP {r.status_code}): {secrets.redact(r.text)[:300]}") from e
        if not ok:
            raise Unknown("upload was not confirmed")

    def status(self, container: str) -> tuple[str, str]:
        j = self.call("GET", container, fields="status_code,status")
        return j["status_code"], j.get("status", "")

    def publish(self, container: str) -> str:
        return self.call("POST", f"{db.get('ig_account')['id']}/media_publish", creation_id=container)["id"]

    def quota(self) -> tuple[int | None, int]:
        """API posts in the last 24 hours, and how many Instagram allows this account. Meta's own
        pages give both 50 and 100 for the allowance, so the account's figure is read when it is
        there and 50 is assumed when it is not. (None, 50) when Instagram does not say."""
        try:
            d = self.call("GET", f"{db.get('ig_account')['id']}/content_publishing_limit", fields="quota_usage,config").get("data", [])
        except (ApiError, Unknown):
            return None, 50
        if not d:
            return None, 50
        total = (d[0].get("config") or {}).get("quota_total")
        return d[0].get("quota_usage"), total if isinstance(total, int) and total > 0 else 50

    def used_today(self) -> int | None:
        return self.quota()[0]

    def recent(self) -> list[dict]:
        return self.call("GET", f"{db.get('ig_account')['id']}/media", fields="id,caption,permalink,timestamp", limit=25).get("data", [])

    # What Instagram says about how a Reel did. The names changed between API versions, so the list is tried whole and
    # then one metric at a time; a metric the token or the version does not give is simply left out.
    METRICS = ("views", "reach", "likes", "comments", "shares", "saved", "ig_reels_avg_watch_time")

    def insights(self, media: str) -> dict:
        out: dict = {}
        for m in self.METRICS:
            try:
                for d in self.call("GET", f"{media}/insights", metric=m).get("data", []):
                    v = (d.get("values") or [{}])[0].get("value", (d.get("total_value") or {}).get("value"))
                    if isinstance(v, (int, float)):
                        out[d.get("name", m)] = v
            except ApiError as e:
                if e.status in (400, 403) and "permission" in str(e).lower():
                    raise PermissionError("the token has no permission to read insights (instagram_manage_insights)")
            except Unknown:
                pass
        return out

    def permalink(self, media: str) -> str | None:
        try:
            return self.call("GET", media, fields="permalink").get("permalink")
        except (ApiError, Unknown):
            return None


def _retry(fn, tries: int = 3, pause: float = 5):
    """A question to Meta that can be asked again: a dropped connection or a server error is tried twice more."""
    import time
    for i in range(tries):
        try:
            return fn()
        except Unknown:
            if i == tries - 1:
                raise
        except ApiError as e:
            if i == tries - 1 or not e.transient or e.auth:
                raise
        time.sleep(pause * (i + 1))


def is_blocked(cfg: dict, username: str) -> bool:
    """Accounts this system must never use. They are listed by name, or by the SHA-256 of the
    lower-case name so that the names need not be written into a repository others can read."""
    import hashlib
    u, b = username.lower().lstrip("@"), cfg["brand"]
    return (u in {x.lower().lstrip("@") for x in b.get("blocked_usernames") or []}
            or hashlib.sha256(u.encode()).hexdigest() in set(b.get("blocked_username_hashes") or []))


def verify(cfg: dict, username: str | None = None) -> dict:
    """Confirm token, permissions and that the account is the one named in config."""
    before = db.get("ig_verified")
    db.put("ig_verified", None)
    want = (username or cfg["brand"]["handle_expected"]).lower().lstrip("@")
    if not want:
        raise PermissionError("Set brand.handle_expected in config/config.yaml to the influencer's username first")
    if is_blocked(cfg, want):
        raise PermissionError(f"@{want} is on the blocked list and will never be used")
    c = Client(cfg)
    try:
        info, accounts = _retry(c.token_info), None
        if not info.get("is_valid"):
            raise PermissionError("Meta says this token is not valid")
        missing = SCOPES - set(info.get("scopes", []))
        if missing:
            raise PermissionError("Token is missing permissions: " + ", ".join(sorted(missing)))
        accounts = _retry(c.accounts)
    except (Unknown, ApiError) as e:
        # Meta could not be asked (a hiccup on their side, not an answer about the token): what was verified before still
        # stands, or one blip would silence a whole run. A real refusal (bad or revoked token) clears it as before.
        if before and not getattr(e, "auth", False) and (isinstance(e, Unknown) or e.transient):
            db.put("ig_verified", before)
            db.log("instagram", f"could not re-check the token just now ({str(e)[:120]}); the earlier check stands", "warn")
        raise
    acc = next((a for a in accounts if a["username"].lower() == want), None)
    if not acc:
        raise PermissionError(f"The token cannot reach a professional Instagram account named @{want}")
    db.put("ig_account", {"id": acc["id"], "username": acc["username"], "page": acc["page"]})
    exp = info.get("expires_at") or 0
    v = {"at": db.now(), "username": acc["username"], "expires_at": exp, "never_expires": exp == 0}
    db.put("ig_verified", v)
    db.log("instagram", f"verified @{acc['username']}")
    return v
