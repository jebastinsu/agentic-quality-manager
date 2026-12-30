"""Execute bounded HTTP functional checks and persist minimal evidence."""
from __future__ import annotations

import hashlib
import json
import math
import re
import time
import uuid
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

MAX_BODY_BYTES = 1_048_576
METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
JSON_PATH = re.compile(r"^\$(?:\.[A-Za-z_][A-Za-z0-9_]*|\.[0-9]+)*$")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("redirects are not permitted by the backend adapter")


def _validate(case: dict, target: dict) -> tuple[str, dict, list, float]:
    if not isinstance(case, dict) or not isinstance(target, dict):
        raise ValueError("case and target must be objects")
    if not isinstance(case.get("id"), str) or not case["id"]:
        raise ValueError("case id must be a nonempty string")
    if case.get("kind") != "backend" or case.get("platform") != "http":
        raise ValueError("unsupported backend kind or platform")
    if not isinstance(target.get("build_id"), str) or not target["build_id"]:
        raise ValueError("target build_id is required")
    base = urlsplit(target.get("base_url", ""))
    if base.scheme not in {"http", "https"} or not base.hostname or base.username or base.password:
        raise ValueError("base_url must be an HTTP origin without credentials")
    if base.query or base.fragment or base.path not in {"", "/"}:
        raise ValueError("base_url must identify an origin, not a path or query")
    request = case.get("request")
    if not isinstance(request, dict) or request.get("method") not in METHODS:
        raise ValueError("request method is unsupported")
    path = request.get("path")
    if not isinstance(path, str) or not path.startswith("/") or path.startswith("//"):
        raise ValueError("request path must be origin-relative")
    if any(ord(char) < 32 for char in path) or "\\" in path:
        raise ValueError("request path contains invalid characters")
    parsed = urlsplit(path)
    if parsed.scheme or parsed.netloc or parsed.fragment:
        raise ValueError("request path cannot select another origin or fragment")
    url = urljoin(target["base_url"], path)
    if urlsplit(url).netloc != base.netloc:
        raise ValueError("request origin mismatch")
    headers = request.get("headers", {})
    if not isinstance(headers, dict):
        raise ValueError("request headers must be an object")
    for name, value in headers.items():
        if not isinstance(name, str) or not isinstance(value, str):
            raise ValueError("header names and values must be strings")
        if name.lower() in {"host", "content-length", "transfer-encoding", "proxy-authorization"}:
            raise ValueError("routing and framing headers cannot be overridden")
        if not re.fullmatch(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+", name) or "\r" in value or "\n" in value:
            raise ValueError("invalid header")
    timeout = request.get("timeout_seconds", 5)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or not 0 < timeout <= 30:
        raise ValueError("timeout_seconds must be greater than zero and at most 30")
    assertions = case.get("assertions")
    if not isinstance(assertions, list) or not assertions:
        raise ValueError("at least one assertion is required")
    for assertion in assertions:
        if not isinstance(assertion, dict) or "equals" not in assertion:
            raise ValueError("assertions must have type and equals")
        kind = assertion.get("type")
        if kind == "status":
            if type(assertion["equals"]) is not int or not 100 <= assertion["equals"] <= 599:
                raise ValueError("status assertion requires a valid integer HTTP status")
        elif kind == "json":
            if not isinstance(assertion.get("path"), str) or not JSON_PATH.fullmatch(assertion["path"]):
                raise ValueError("JSON path must use $.field or $.items.0 syntax")
            json.dumps(assertion["equals"], allow_nan=False)
        else:
            raise ValueError("unsupported assertion type")
    return url, request, assertions, float(timeout)


def _lookup(document, path):
    value = document
    for token in path.split(".")[1:]:
        if isinstance(value, list) and token.isdigit():
            value = value[int(token)]
        elif isinstance(value, dict):
            value = value[token]
        else:
            raise KeyError(token)
    return value


def _fingerprint(value) -> str:
    serialized = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(serialized.encode()).hexdigest()


def execute(case: dict, target: dict, evidence_dir: Path) -> dict:
    """Return passed, failed, or error; HTTP failures remain assertable responses.

    The caller controls which origin is authorized. Redirects and ambient proxies
    are disabled. Evidence excludes headers, request payloads, and response bodies.
    """
    started = time.monotonic()
    result = {
        "case_id": case.get("id", "invalid") if isinstance(case, dict) else "invalid",
        "platform": "http", "status": "error", "assertions": [], "artifacts": [],
    }
    try:
        url, request, assertions, timeout = _validate(case, target)
        data = None
        if "json" in request:
            data = json.dumps(request["json"], allow_nan=False).encode()
            if len(data) > MAX_BODY_BYTES:
                raise ValueError("request payload exceeds size limit")
        headers = dict(request.get("headers", {}))
        if data is not None:
            headers.setdefault("Content-Type", "application/json")
        outbound = Request(url, data=data, headers=headers, method=request["method"])
        opener = build_opener(ProxyHandler({}), _NoRedirect())
        try:
            response = opener.open(outbound, timeout=timeout)
        except HTTPError as error:
            response = error
        with response:
            body = bytearray()
            deadline = time.monotonic() + timeout
            while True:
                if time.monotonic() > deadline:
                    raise TimeoutError("response read deadline exceeded")
                chunk = response.read1(min(65536, MAX_BODY_BYTES + 1 - len(body)))
                body.extend(chunk)
                if len(body) > MAX_BODY_BYTES:
                    raise ValueError("response exceeds size limit")
                if not chunk:
                    break
            status = response.code
        document = None
        if any(assertion["type"] == "json" for assertion in assertions):
            document = json.loads(body)
        for index, assertion in enumerate(assertions):
            outcome = {"index": index, "type": assertion["type"], "passed": False}
            try:
                actual = status if assertion["type"] == "status" else _lookup(document, assertion["path"])
                outcome["passed"] = _fingerprint(actual) == _fingerprint(assertion["equals"])
                if assertion["type"] == "status":
                    outcome["observed_status"] = status
                else:
                    outcome["observed_sha256"] = _fingerprint(actual)
            except (KeyError, IndexError):
                outcome["reason"] = "JSON path missing"
            result["assertions"].append(outcome)
        result["status"] = "passed" if all(item["passed"] for item in result["assertions"]) else "failed"
    except (ValueError, TypeError, KeyError, OSError, URLError, HTTPException) as error:
        # Exception messages may contain request URLs or server-controlled content.
        result["error"] = {"type": type(error).__name__, "message": "HTTP execution or case validation failed"}
    result["duration_ms"] = round((time.monotonic() - started) * 1000, 2)
    try:
        evidence_dir = Path(evidence_dir)
        evidence_dir.mkdir(parents=True, exist_ok=True)
        artifact = evidence_dir / f"backend-{uuid.uuid4().hex}.json"
        evidence = {**result, "build_id": target.get("build_id") if isinstance(target, dict) else None}
        artifact.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
        result["artifacts"].append(str(artifact.resolve()))
    except OSError:
        result["status"] = "error"
        result["error"] = {"type": "EvidenceWriteError", "message": "Could not persist execution evidence"}
    return result
