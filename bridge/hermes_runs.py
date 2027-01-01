"""Mock-only M2 run adapter. Live transport is deliberately unavailable.

The local journal records admission before dispatch, and never automatically
replays uncertain submissions. It stores identifiers and a payload hash,
not instruction text, gateway credentials or output.
"""
import hashlib
import json
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import httpx


class RunBlocked(RuntimeError):
    """The configured scope or current local state disallows the operation."""


class RunUncertain(RuntimeError):
    """An admission or execution outcome requires reconciliation."""


_IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,200}\Z")
_TERMINAL = ("executed", "failed", "cancelled")
_STATUS = {
    "started": "running", "queued": "queued", "running": "running",
    "stopping": "stopping", "completed": "executed", "failed": "failed",
    "cancelled": "cancelled", "waiting_for_approval": "waiting_for_approval",
    "waiting_for_clarification": "waiting_for_clarification",
}


def _identifier(value):
    return isinstance(value, str) and bool(_IDENTIFIER.fullmatch(value))


class HermesRunAdapter:
    """Prototype using the documented API contract and a simulated transport only."""

    def __init__(self, journal: Path, bindings: dict[tuple[str, str], str],
                 transport: httpx.MockTransport):
        if not isinstance(transport, httpx.MockTransport):
            raise RunBlocked("Live Hermes transport is disabled")
        if (not bindings or len({s for s, _ in bindings}) != 1
                or len(set(bindings.values())) != len(bindings)
                or not all(_identifier(x) for scope, session in bindings.items()
                           for x in (*scope, session))):
            raise RunBlocked("Explicit one-server, distinct project session bindings required")
        self.bindings = dict(bindings)
        self.transport = transport
        self.journal = Path(journal)
        self.journal.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            fd = os.open(self.journal, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            os.close(fd)
        except FileExistsError:
            pass
        if (self.journal.is_symlink() or not self.journal.is_file()
                or self.journal.stat().st_uid != os.getuid()
                or self.journal.stat().st_mode & 0o077):
            raise RunBlocked("Journal must be an owner-private regular file")
        with closing(self._db()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS runs (
                job TEXT PRIMARY KEY, server TEXT NOT NULL, project TEXT NOT NULL,
                session TEXT NOT NULL, payload_hash TEXT NOT NULL, request_key TEXT NOT NULL,
                state TEXT NOT NULL, run_id TEXT UNIQUE
            )""")

    def _db(self):
        db = sqlite3.connect(self.journal, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA synchronous=FULL")
        return db

    def _record(self, job):
        with closing(self._db()) as db:
            row = db.execute("SELECT * FROM runs WHERE job=?", (job,)).fetchone()
        if not row or self.bindings.get((row["server"], row["project"])) != row["session"]:
            raise RunBlocked("Unknown or changed project binding")
        return row

    def _state(self, job, state):
        with closing(self._db()) as db, db:
            # Never regress a terminal observation due to a late polling response.
            db.execute("""UPDATE runs SET state=? WHERE job=?
                       AND state NOT IN ('executed','failed','cancelled')""", (state, job))

    def _request(self, method, path, expected, *, payload=None, key=None):
        try:
            with httpx.Client(base_url="http://127.0.0.1:8642",
                              transport=self.transport, trust_env=False,
                              follow_redirects=False, timeout=5.0) as client:
                headers = {"Idempotency-Key": key} if key else {}
                with client.stream(method, path, json=payload, headers=headers) as response:
                    if response.status_code != expected:
                        raise RunUncertain(f"Unexpected gateway HTTP status {response.status_code}")
                    raw = bytearray()
                    for chunk in response.iter_bytes():
                        if len(raw) + len(chunk) > 131072:
                            raise RunUncertain("Gateway response exceeds limit")
                        raw.extend(chunk)
                body = json.loads(raw)
                if not isinstance(body, dict):
                    raise RunUncertain("Unrecognized gateway response")
                return body
        except (httpx.HTTPError, ValueError, UnicodeError):
            raise RunUncertain("Gateway operation outcome uncertain") from None

    def submit(self, job, server, project, instruction):
        session = self.bindings.get((server, project))
        if (not session or not _identifier(job) or not isinstance(instruction, str)
                or not 1 <= len(instruction.strip()) <= 10000 or len(instruction)>10000):
            raise RunBlocked("Explicit authorized project and bounded instruction required")
        payload = {"input": instruction, "session_id": session}
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        with closing(self._db()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT * FROM runs WHERE job=?", (job,)).fetchone()
            if old:
                if (old["server"],old["project"],old["session"],old["payload_hash"]) != (
                    server,project,session,digest):
                    raise RunBlocked("Existing job binding or payload differs")
                if old["run_id"]:
                    return old["run_id"]
                raise RunUncertain("Prior admission not reconciled; no replay")
            busy = db.execute("""SELECT 1 FROM runs WHERE server=? AND project=?
                              AND state NOT IN ('executed','failed','cancelled')""",
                              (server,project)).fetchone()
            if busy:
                raise RunBlocked("Project has an active or uncertain previous run")
            key = uuid4().hex
            db.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,'reserved',NULL)",
                       (job,server,project,session,digest,key))
        # Reservation is committed before the request. A crash leaves it blocked.
        try:
            body = self._request("POST", "/v1/runs", 202, payload=payload, key=key)
            run_id = body.get("run_id")
            if not _identifier(run_id):
                raise RunUncertain("Missing or invalid run identity")
            # Separate transaction; duplicate run identity fails closed.
            with closing(self._db()) as db, db:
                db.execute("UPDATE runs SET run_id=?,state='running' WHERE job=?", (run_id,job))
            return run_id
        except (RunUncertain, sqlite3.IntegrityError):
            self._state(job,"uncertain")
            raise RunUncertain("Run admission needs reconciliation; no replay") from None

    def status(self, job):
        row = self._record(job)
        if not row["run_id"]:
            raise RunUncertain("Run identity unavailable")
        try:
            body = self._request("GET", f"/v1/runs/{row['run_id']}", 200)
            if body.get("run_id") != row["run_id"] or body.get("session_id") != row["session"]:
                raise RunUncertain("Run/session identity mismatch")
            gateway_status = body.get("status")
            state = _STATUS.get(gateway_status, "uncertain") if isinstance(gateway_status, str) else "uncertain"
            if row["state"] in _TERMINAL and state != row["state"]:
                raise RunUncertain("Previously observed terminal result cannot be retrieved consistently")
            output = body.get("output","")
            if not isinstance(output,str):
                output = ""
            self._state(job,state)
            return {"state": state, "untrusted_output": output[:10000] if state=="executed" else "",
                    "verification": "not_verified"}
        except RunUncertain:
            self._state(job,"uncertain")
            raise

    def stop(self, job):
        state = self.status(job)["state"]
        if state in _TERMINAL or state == "stopping":
            return state
        if state not in ("running","waiting_for_approval","waiting_for_clarification"):
            raise RunBlocked("Run is not eligible for this stop control")
        row = self._record(job)
        try:
            body = self._request("POST", f"/v1/runs/{row['run_id']}/stop", 200)
            if body.get("status") != "stopping":
                # Stop response is not evidence of termination; poll instead.
                return self.status(job)["state"]
            self._state(job,"stopping")
            return "stopping"
        except RunUncertain:
            self._state(job,"uncertain")
            raise
