"""A stand-in for Meta's API that enforces the real call order and can misbehave."""
import json
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


class Meta:
    def __init__(self):
        self.containers, self.posts, self.stories, self.fail, self.calls, self.n = {}, [], [], {}, [], 0
        self.token = {"is_valid": True, "scopes": ["instagram_basic", "instagram_content_publish", "pages_read_engagement", "pages_show_list"], "expires_at": 0}
        self.accounts = [("Ahana Page", "111", "ahana.test"), ("Personal", "222", "private_person")]
        m = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def out(self, code, j):
                b = json.dumps(j).encode(); self.send_response(code); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

            def err(self, msg, code=100, http=400, **k): self.out(http, {"error": {"message": msg, "code": code, **k}})

            def go(self, method):
                u = urlparse(self.path); body = self.rfile.read(int(self.headers.get("Content-Length") or 0)); parts = u.path.strip("/").split("/")
                p = {k: v[0] for k, v in parse_qs(u.query).items()}
                if "ig-api-upload" in parts:
                    m.calls.append("upload"); c = m.containers.get(parts[-1])
                    if m.fail.get("upload", 0): m.fail["upload"] -= 1; return self.connection.close()
                    if not self.headers["Authorization"].startswith("OAuth ") or int(self.headers["file_size"]) != len(body): return self.err("bad upload")
                    if c["bytes"] and not m.fail.get("resend_ok"): return self.err("The ig container is not in the status to upload a video.")
                    c["bytes"] = len(body)
                    if m.fail.get("slow", 0):   # Meta took the file, but its processing outlasted the upload request
                        m.fail["slow"] -= 1; c["polls_left"], c["ends"] = m.fail.get("finish_after", 2), m.fail.get("ends", "FINISHED")
                        return self.out(400, {"debug_info": {"retriable": False, "type": "ProcessingFailedError", "message": "Request processing failed"}})
                    c["status"] = m.fail.get("processing", "FINISHED"); return self.out(200, {"success": True})
                if method == "POST": p.update({k: v[0] for k, v in parse_qs(body.decode()).items()})
                if not self.headers.get("Authorization", "").startswith("Bearer "): return self.err("no token", 190, 401)
                path = "/".join(parts[1:])
                if path == "debug_token": return self.out(200, {"data": m.token})
                if path == "me/accounts": return self.out(200, {"data": [{"name": a, "id": "p" + b, "instagram_business_account": {"id": b, "username": c}} for a, b, c in m.accounts]})
                if path.endswith("/content_publishing_limit"):
                    row = {"quota_usage": m.fail.get("quota", len(m.posts))}
                    if m.fail.get("quota_total"): row["config"] = {"quota_total": m.fail["quota_total"], "quota_duration": 86400}
                    return self.out(200, {"data": [row]})
                if path.endswith("/media") and method == "POST":
                    m.calls.append("create")
                    if m.fail.get("auth"): return self.err("token expired", 190, 401)
                    if p.get("media_type") == "STORIES":
                        if m.fail.get("no_stories"): return self.err("Stories cannot be published for this account type", 10)
                        if p.get("upload_type") != "resumable" or "caption" in p: return self.err("bad story container")
                        if m.fail.get("story_no_ai") and "is_ai_generated" in p: return self.err("is_ai_generated is not supported for this media type", 100)
                        m.n += 1; m.containers[f"c{m.n}"] = {"status": "IN_PROGRESS", "story": True, "ai": p.get("is_ai_generated"), "bytes": 0}; return self.out(200, {"id": f"c{m.n}"})
                    if p.get("media_type") != "REELS" or p.get("upload_type") != "resumable" or p.get("is_ai_generated") != "true": return self.err("bad container")
                    m.n += 1; m.containers[f"c{m.n}"] = {"status": "IN_PROGRESS", "caption": p["caption"], "bytes": 0}; return self.out(200, {"id": f"c{m.n}"})
                if path.endswith("/media"): return self.out(200, {"data": m.posts[::-1]})
                if path.endswith("/media_publish"):
                    m.calls.append("publish"); c = m.containers[p["creation_id"]]; mode = m.fail.pop("publish", None)
                    if c["status"] != "FINISHED": return self.err("media not ready", 9007, sub=2207027)
                    if c.get("story"):
                        c["status"] = "PUBLISHED"; m.stories.append(p["creation_id"]); return self.out(200, {"id": f"s{len(m.stories)}"})
                    if mode == "lost_before": return self.connection.close()
                    if mode == "refused": return self.err("caption rejected", 100)
                    m.posts.append({"id": f"m{len(m.posts) + 1}", "caption": c["caption"], "permalink": f"https://www.instagram.com/reel/{len(m.posts) + 1}/", "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")})
                    c["status"] = "PUBLISHED"
                    if mode == "lost_after": return self.connection.close()
                    if mode == "500_after": return self.err("server error", 1, 500)
                    return self.out(200, {"id": m.posts[-1]["id"]})
                if path in m.containers:
                    c = m.containers[path]
                    if c["status"] == "IN_PROGRESS" and c.get("polls_left") is not None:
                        c["polls_left"] -= 1
                        if c["polls_left"] <= 0: c["status"] = c["ends"]
                    return self.out(200, {"status_code": c["status"], "status": ""})
                x = next((x for x in m.posts if x["id"] == path), None)
                return self.out(200, x) if x else self.err("unknown")

            def do_GET(self): self.go("GET")
            def do_POST(self): self.go("POST")
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H); self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
