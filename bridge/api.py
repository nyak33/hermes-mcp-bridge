"""M1 local-only instruction/report controller. No shell or Hermes access."""
from dataclasses import dataclass, field
from hashlib import sha256
from secrets import compare_digest, token_urlsafe
from typing import Annotated, Literal
from uuid import uuid4

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Instruction = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000)]
Evidence = Annotated[str, StringConstraints(max_length=2000)]
LEASE_SECONDS = 60
SERVER_STALE_SECONDS = 120


@dataclass(frozen=True)
class Principal:
    role: Literal["owner", "worker"]
    scopes: frozenset[tuple[str, str]]
    enrollment_delegate: str | None = field(default=None, repr=False)
    credential_hash: str | None = field(default=None, repr=False)


def digest(token: str) -> str:
    return sha256(token.encode('ascii')).hexdigest()


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class JobInput(Input):
    server: Name
    project: Name
    request_key: Name
    instruction: Instruction
    deadline_seconds: int = Field(ge=1, le=3600)


Slug = Annotated[str, StringConstraints(min_length=1, max_length=64, pattern=r'^[a-zA-Z0-9_-]+$')]


class EnrollInput(Input):
    server: Slug
    projects: list[Slug] = Field(min_length=1, max_length=20)


class RotateInput(Input):
    reenable: bool = Field(default=False, strict=True)


class ClaimInput(Input):
    claim: Name


class ReportInput(ClaimInput):
    outcome: Literal["succeeded", "failed", "cancelled"]
    summary: Instruction
    evidence: list[Evidence] = Field(max_length=20)
    verification: Literal["not_verified"]


SCHEMA = """
CREATE TABLE IF NOT EXISTS servers (
  server text PRIMARY KEY, enabled boolean NOT NULL DEFAULT TRUE, last_seen timestamptz
);
CREATE TABLE IF NOT EXISTS projects (
  server text NOT NULL, project text NOT NULL, PRIMARY KEY(server, project)
);
CREATE TABLE IF NOT EXISTS worker_credentials (
  token_hash text PRIMARY KEY, server text NOT NULL REFERENCES servers(server),
  project_ids text[] NOT NULL, revoked boolean NOT NULL DEFAULT false
);
CREATE INDEX IF NOT EXISTS worker_credentials_server_idx ON worker_credentials(server);
CREATE TABLE IF NOT EXISTS owner_project_grants (
  owner_hash text NOT NULL, server text NOT NULL, project text NOT NULL,
  PRIMARY KEY(owner_hash,server,project),
  FOREIGN KEY(server,project) REFERENCES projects(server,project)
);
CREATE TABLE IF NOT EXISTS jobs (
  id text PRIMARY KEY, server text NOT NULL, project text NOT NULL,
  request_key text NOT NULL, instruction text NOT NULL,
  deadline_seconds integer NOT NULL CHECK (deadline_seconds BETWEEN 1 AND 3600),
  created_at timestamptz NOT NULL DEFAULT now(),
  deadline timestamptz NOT NULL, lease_until timestamptz,
  state text NOT NULL DEFAULT 'queued' CHECK (state IN (
    'queued','running','cancel_requested','succeeded','failed','cancelled','expired','uncertain'
  )),
  claim text, report jsonb,
  FOREIGN KEY(server,project) REFERENCES projects(server,project),
  UNIQUE(server,project,request_key)
);
CREATE INDEX IF NOT EXISTS jobs_queue_idx ON jobs(server,state,created_at);
CREATE INDEX IF NOT EXISTS jobs_history_idx ON jobs(server,project,created_at DESC,id DESC);
"""

PUBLIC_FIELDS = ("id", "server", "project", "instruction", "state", "report",
                 "created_at", "deadline")


def public(row):
    return {key: row[key] for key in PUBLIC_FIELDS}


def create_app(dsn: str, projects: list[tuple[str, str]],
               grants: dict[str, Principal]) -> FastAPI:
    """Construct a local prototype from explicit, externally provided configuration."""
    registered = set(projects)
    if not grants or any(
        not 32 <= len(token) <= 512 or not token.isascii()
        or p.role not in ("owner", "worker")
        or not p.scopes or not p.scopes <= registered
        or (p.role == "worker" and len({s for s, _ in p.scopes}) != 1)
        for token, p in grants.items()
    ):
        raise ValueError("Invalid explicit credentials or project scopes")
    grants = dict(grants)
    for token,p in grants.items():
        if p.enrollment_delegate is not None:
            delegate = grants.get(p.enrollment_delegate)
            if (p.role != "owner" or p.enrollment_delegate == token or not delegate
                    or delegate.role != "owner" or delegate.enrollment_delegate is not None
                    or p.scopes != delegate.scopes):
                raise ValueError("Invalid dedicated enrollment administrator")


    def connect():
        return psycopg.connect(dsn, row_factory=dict_row)

    with connect() as db:
        db.execute(SCHEMA)
        for server, project in projects:
            db.execute("INSERT INTO servers(server) VALUES (%s) ON CONFLICT DO NOTHING",(server,))
            db.execute("INSERT INTO projects VALUES (%s,%s) ON CONFLICT DO NOTHING",
                       (server, project))

        # Bootstrap configured worker credentials once per server. Never
        # restore a revoked token from an old config after rotation/restart.
        for server in sorted({s for s,_ in registered}):
            db.execute("SELECT server FROM servers WHERE server=%s FOR UPDATE",(server,))
            exists = db.execute("SELECT 1 FROM worker_credentials WHERE server=%s LIMIT 1",(server,)).fetchone()
            if exists:
                continue
            for token,p in grants.items():
                if p.role == "worker" and server in {s for s,_ in p.scopes}:
                    db.execute("INSERT INTO worker_credentials(token_hash,server,project_ids) VALUES (%s,%s,%s)",
                               (digest(token),server,sorted(j for _,j in p.scopes)))

    app = FastAPI(title="Hermes MCP Bridge M1 — local prototype",
                  docs_url=None, redoc_url=None, openapi_url=None)

    def authenticate(authorization: Annotated[str | None, Header()] = None) -> Principal:
        if authorization and authorization.startswith("Bearer "):
            given = authorization[7:]
            if 32 <= len(given) <= 512 and given.isascii():
                key = digest(given)
                with connect() as db:
                    for token,p in grants.items():
                        if p.role == "owner" and compare_digest(token,given):
                            delegated_key = digest(p.enrollment_delegate) if p.enrollment_delegate else key
                            rows = db.execute("SELECT server,project FROM owner_project_grants WHERE owner_hash=%s",
                                              (delegated_key,)).fetchall()
                            scopes = p.scopes | frozenset((r["server"],r["project"]) for r in rows)
                            return Principal("owner",scopes,p.enrollment_delegate,key)
                    row = db.execute("SELECT * FROM worker_credentials WHERE token_hash=%s",(key,)).fetchone()
                    if row:
                        if row["revoked"]:
                            raise HTTPException(403,"Worker credential revoked")
                        return Principal("worker",frozenset((row["server"],j) for j in row["project_ids"]),
                                         credential_hash=key)
        raise HTTPException(401, "Unauthorized")

    def owner(p: Annotated[Principal, Depends(authenticate)]):
        if p.role != "owner":
            raise HTTPException(403, "Owner scope required")
        return p

    def worker(p: Annotated[Principal, Depends(authenticate)]):
        if p.role != "worker":
            raise HTTPException(403, "Worker scope required")
        return p

    def reconcile(db, server=None):
        scope = " AND server=%s" if server is not None else ""
        args = (server,) if server is not None else ()
        db.execute("UPDATE jobs SET state='expired' WHERE state='queued' AND deadline<=clock_timestamp()"+scope,args)
        db.execute("""UPDATE jobs SET state='uncertain'
                      WHERE state IN ('running','cancel_requested')
                      AND (lease_until<=clock_timestamp() OR deadline<=clock_timestamp())"""+scope,args)

    def touch_worker(db,p):
        server = next(iter(p.scopes))[0]
        row = db.execute("""UPDATE servers SET last_seen=clock_timestamp()
                        WHERE server=%s AND enabled RETURNING server""",(server,)).fetchone()
        if not row:
            raise HTTPException(403,"Server enrollment disabled")
        # Recheck after the server row lock: auth may have raced rotation.
        credential = db.execute("SELECT 1 FROM worker_credentials WHERE token_hash=%s AND server=%s AND NOT revoked",
                                (p.credential_hash,server)).fetchone()
        if not credential:
            raise HTTPException(403,"Worker credential revoked")
        return server

    def require_enabled(db,server):
        row=db.execute("SELECT enabled FROM servers WHERE server=%s FOR SHARE",(server,)).fetchone()
        if not row or not row["enabled"]:
            raise HTTPException(409,"Server enrollment disabled")

    def scoped_row(db, p, job_id, lock=False):
        row = db.execute("SELECT * FROM jobs WHERE id=%s" + (" FOR UPDATE" if lock else ""),
                         (job_id,)).fetchone()
        if not row or (row["server"], row["project"]) not in p.scopes:
            raise HTTPException(404, "Job not found")
        return row

    def active_claim(db, p, job_id, claim):
        row = scoped_row(db, p, job_id, lock=True)
        if row["state"] not in ("running", "cancel_requested") or row["claim"] != claim:
            raise HTTPException(409, "Invalid or inactive claim")
        return row

    @app.get("/healthz")
    def healthz():
        try:
            with connect() as db:
                db.execute("SELECT 1")
        except psycopg.Error:
            raise HTTPException(503,"Controller not ready") from None
        return {"status":"ok"}

    @app.get("/projects")
    def list_projects(p: Annotated[Principal, Depends(owner)]):
        return [{"server": s, "project": j} for s, j in sorted(p.scopes)]

    @app.get("/servers")
    def list_servers(p: Annotated[Principal, Depends(owner)]):
        with connect() as db:
            rows=db.execute("""SELECT server,enabled,last_seen,
                CASE WHEN NOT enabled THEN 'disabled'
                     WHEN last_seen IS NULL OR last_seen<=clock_timestamp()-%s*interval '1 second'
                     THEN 'offline' ELSE 'online' END AS status
                FROM servers WHERE server=ANY(%s) ORDER BY server""",
                (SERVER_STALE_SECONDS,sorted({s for s,_ in p.scopes}))).fetchall()
            return {"servers":rows}

    @app.post("/servers/{server}/disable")
    def disable_server(server: Name,p: Annotated[Principal, Depends(owner)]):
        if server not in {s for s,_ in p.scopes}:
            raise HTTPException(403,"Full server scope required")
        with connect() as db:
            row=db.execute("SELECT * FROM servers WHERE server=%s FOR UPDATE",(server,)).fetchone()
            projects=db.execute("SELECT project FROM projects WHERE server=%s",(server,)).fetchall()
            if not row or not {(server,x["project"]) for x in projects}<=p.scopes:
                raise HTTPException(403,"Full server scope required")
            row=db.execute("UPDATE servers SET enabled=false WHERE server=%s RETURNING *",(server,)).fetchone()
            db.execute("UPDATE worker_credentials SET revoked=true WHERE server=%s",(server,))
            # Existing executions may still be active remotely: don't report a cancellation.
            db.execute("""UPDATE jobs SET state='uncertain' WHERE server=%s
                        AND state IN ('running','cancel_requested')""",(server,))
            return {**row,"status":"disabled"}

    def enrollment_admin(p: Annotated[Principal, Depends(owner)]):
        if not p.enrollment_delegate:
            raise HTTPException(403,"Dedicated enrollment administrator required")
        return p

    def issue_worker(db,server,projects):
        token=token_urlsafe(32)
        db.execute("INSERT INTO worker_credentials(token_hash,server,project_ids) VALUES (%s,%s,%s)",
                   (digest(token),server,sorted(projects)))
        return token

    @app.post("/admin/servers/enroll",status_code=201)
    def enroll(body: EnrollInput,response: Response,p: Annotated[Principal,Depends(enrollment_admin)]):
        if len(set(body.projects)) != len(body.projects):
            raise HTTPException(422,"Duplicate project")
        with connect() as db:
            inserted=db.execute("INSERT INTO servers(server) VALUES (%s) ON CONFLICT DO NOTHING RETURNING server",
                                (body.server,)).fetchone()
            if not inserted:
                raise HTTPException(409,"Server already registered")
            for project in body.projects:
                db.execute("INSERT INTO projects VALUES (%s,%s)",(body.server,project))
                db.execute("INSERT INTO owner_project_grants VALUES (%s,%s,%s)",
                           (digest(p.enrollment_delegate),body.server,project))
            token=issue_worker(db,body.server,body.projects)
        response.headers["Cache-Control"]="no-store"
        return {"server":body.server,"projects":sorted(body.projects),"worker_token":token}

    @app.post("/admin/servers/{server}/rotate-worker")
    def rotate(server: Name,body: RotateInput,response: Response,p: Annotated[Principal,Depends(enrollment_admin)]):
        if server not in {s for s,_ in p.scopes}:
            raise HTTPException(403,"Full server scope required")
        with connect() as db:
            row=db.execute("SELECT * FROM servers WHERE server=%s FOR UPDATE",(server,)).fetchone()
            projects=db.execute("SELECT project FROM projects WHERE server=%s",(server,)).fetchall()
            if not row or not {(server,x["project"]) for x in projects}<=p.scopes:
                raise HTTPException(403,"Full server scope required")
            if not row["enabled"] and not body.reenable:
                raise HTTPException(409,"Explicit re-enable required")
            db.execute("UPDATE worker_credentials SET revoked=true WHERE server=%s",(server,))
            db.execute("UPDATE servers SET enabled=true,last_seen=NULL WHERE server=%s",(server,))
            db.execute("UPDATE jobs SET state='uncertain' WHERE server=%s AND state IN ('running','cancel_requested')",(server,))
            token=issue_worker(db,server,[x["project"] for x in projects])
        response.headers["Cache-Control"]="no-store"
        return {"server":server,"worker_token":token}

    @app.post("/worker/heartbeat")
    def server_heartbeat(p: Annotated[Principal, Depends(worker)]):
        with connect() as db:
            server=touch_worker(db,p)
            return {"server":server,"status":"online"}

    @app.post("/jobs")
    def submit(body: JobInput, p: Annotated[Principal, Depends(owner)]):
        if (body.server, body.project) not in p.scopes:
            raise HTTPException(403, "Project not authorized")
        with connect() as db:
            require_enabled(db,body.server)
            row = db.execute("""
                INSERT INTO jobs (id,server,project,request_key,instruction,deadline_seconds,deadline)
                VALUES (%s,%s,%s,%s,%s,%s,now()+%s*interval '1 second')
                ON CONFLICT(server,project,request_key) DO NOTHING RETURNING *
            """, (uuid4().hex, body.server, body.project, body.request_key,
                  body.instruction, body.deadline_seconds, body.deadline_seconds)).fetchone()
            if row is None:
                row = db.execute("""SELECT * FROM jobs WHERE server=%s
                       AND project=%s AND request_key=%s""",
                       (body.server, body.project, body.request_key)).fetchone()
                if (row["instruction"], row["deadline_seconds"]) != (
                    body.instruction, body.deadline_seconds
                ):
                    raise HTTPException(409, "Idempotency key already used with different payload")
            return public(row)

    @app.get("/jobs")
    def list_jobs(server: Name, project: Name, p: Annotated[Principal, Depends(owner)],
                  limit: Annotated[int, Query(ge=1,le=50)]=20,
                  before_id: Name | None=None):
        if (server,project) not in p.scopes:
            raise HTTPException(403,"Project not authorized")
        with connect() as db:
            reconcile(db)
            if before_id is None:
                rows = db.execute("""SELECT * FROM jobs WHERE server=%s AND project=%s
                    ORDER BY created_at DESC,id DESC LIMIT %s""",
                    (server,project,limit+1)).fetchall()
            else:
                cursor = scoped_row(db,p,before_id)
                if (cursor["server"],cursor["project"]) != (server,project):
                    raise HTTPException(404,"Job not found")
                rows = db.execute("""SELECT * FROM jobs WHERE server=%s AND project=%s
                    AND (created_at,id)<(%s,%s)
                    ORDER BY created_at DESC,id DESC LIMIT %s""",
                    (server,project,cursor["created_at"],cursor["id"],limit+1)).fetchall()
            # Leave large report bodies out of history; retrieve individually.
            return {"jobs":[{k:v for k,v in public(row).items() if k!="report"}
                            for row in rows[:limit]],
                    "next_cursor":rows[limit-1]["id"] if len(rows)>limit else None}

    @app.get("/jobs/{job_id}")
    def inspect_job(job_id: str, p: Annotated[Principal, Depends(owner)]):
        with connect() as db:
            reconcile(db)
            return public(scoped_row(db, p, job_id))

    @app.post("/jobs/{job_id}/cancel")
    def cancel(job_id: str, p: Annotated[Principal, Depends(owner)]):
        with connect() as db:
            reconcile(db)
            row = scoped_row(db, p, job_id, lock=True)
            state = {"queued": "cancelled", "running": "cancel_requested"}.get(row["state"])
            if state:
                row = db.execute("UPDATE jobs SET state=%s WHERE id=%s RETURNING *",
                                 (state, job_id)).fetchone()
            return public(row)

    @app.post("/worker/claim")
    def claim(p: Annotated[Principal, Depends(worker)]):
        server = next(iter(p.scopes))[0]
        project_ids = [project for _, project in p.scopes]
        with connect() as db:
            touch_worker(db,p)
            reconcile(db,server)
            # Serialize admissions by project, not merely by job. Separate
            # statements give the candidate query a fresh READ COMMITTED snapshot.
            locked_projects = db.execute(
                """
                SELECT project FROM projects WHERE server=%s AND project=ANY(%s)
                ORDER BY project FOR UPDATE SKIP LOCKED
                """, (server, project_ids)
            ).fetchall()
            project_ids = [row["project"] for row in locked_projects]
            if not project_ids:
                return None
            row = db.execute("""
                WITH candidate AS (
                  SELECT j.id FROM jobs j
                  WHERE j.state='queued' AND j.deadline>clock_timestamp()
                  AND j.server=%s AND j.project=ANY(%s)
                  AND NOT EXISTS (
                    SELECT 1 FROM jobs active
                    WHERE active.server=j.server AND active.project=j.project
                    AND active.state IN ('running','cancel_requested','uncertain')
                  )
                  ORDER BY j.created_at,j.id LIMIT 1 FOR UPDATE OF j SKIP LOCKED
                )
                UPDATE jobs SET state='running',claim=%s,
                  lease_until=LEAST(deadline,clock_timestamp()+%s*interval '1 second')
                FROM candidate WHERE jobs.id=candidate.id
                RETURNING jobs.*
            """, (server, project_ids, token_urlsafe(24), LEASE_SECONDS)).fetchone()
            return None if not row else {**public(row), "claim": row["claim"]}

    @app.post("/worker/{job_id}/heartbeat")
    def heartbeat(job_id: str, body: ClaimInput, p: Annotated[Principal, Depends(worker)]):
        with connect() as db:
            server=touch_worker(db,p)
            reconcile(db,server)
            row = active_claim(db, p, job_id, body.claim)
            row = db.execute("""UPDATE jobs SET
                      lease_until=LEAST(deadline,clock_timestamp()+%s*interval '1 second')
                      WHERE id=%s AND lease_until>clock_timestamp() AND deadline>clock_timestamp() RETURNING *""",
                      (LEASE_SECONDS, row["id"])).fetchone()
            if not row:
                raise HTTPException(409, "Expired claim")
            return public(row)

    @app.post("/worker/{job_id}/report")
    def report(job_id: str, body: ReportInput, p: Annotated[Principal, Depends(worker)]):
        with connect() as db:
            server=touch_worker(db,p)
            reconcile(db,server)
            row = active_claim(db, p, job_id, body.claim)
            if body.outcome == "cancelled" and row["state"] != "cancel_requested":
                raise HTTPException(409, "Cancellation not requested")
            row = db.execute("""UPDATE jobs SET state=%s,report=%s
                        WHERE id=%s AND lease_until>clock_timestamp() AND deadline>clock_timestamp() RETURNING *""",
                        (body.outcome, Jsonb(body.model_dump(exclude={"claim"})), job_id)).fetchone()
            if not row:
                raise HTTPException(409, "Expired claim")
            return public(row)

    return app
