"""Local simulation-only deployment entry points. No real Hermes or privilege changes."""
import argparse
import json
import os
import secrets
import stat
from pathlib import Path


class StagingError(RuntimeError):
    """Sanitized staging configuration error."""


def _write_private(path: Path, text: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())


def read_private_json(path: Path) -> dict:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as f:
            info = os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise StagingError("Configuration must be an owner-private regular file")
            raw = f.read(65537)
            if len(raw)>65536:
                raise StagingError("Configuration too large")
        value = json.loads(raw)
        if not isinstance(value,dict):
            raise StagingError("Invalid configuration format")
        return value
    except (OSError, ValueError, UnicodeError):
        raise StagingError("Cannot read private configuration") from None


def initialize(directory: Path, port: int = 8765) -> Path:
    directory = Path(directory)
    if os.getuid()==0 or os.getgid()==0:
        raise StagingError("Initialize as an ordinary non-root user")
    if type(port) is not int or not 1024<=port<=65535:
        raise StagingError("Choose a non-privileged local port")
    try:
        directory.mkdir(mode=0o700)
    except OSError:
        raise StagingError("Runtime directory already exists or cannot be created; no overwrite") from None
    owner,worker,admin,db_password = (secrets.token_hex(32) for _ in range(4))
    projects = [["staging-local","simulation"]]
    url=f"http://127.0.0.1:{port}"
    config={
        "mode":"simulation_only",
        "dsn":f"postgresql://bridge:{db_password}@db:5432/bridge",
        "projects":projects,
        "grants":{
            owner:{"role":"owner","scopes":projects},
            admin:{"role":"owner","scopes":projects,"enrollment_delegate":owner},
            worker:{"role":"worker","scopes":projects},
        }
    }
    try:
        for name,payload in {
            "controller.json":config,
            "owner.json":{"mode":"simulation_only","url":url,"token":owner},
            "admin.json":{"mode":"simulation_only","url":url,"token":admin},
            "worker.json":{"mode":"simulation_only","url":url,"token":worker},
        }.items():
            _write_private(directory/name,json.dumps(payload,indent=2)+"\n")
        _write_private(directory/"postgres_password",db_password+"\n")
        _write_private(directory/"compose.env",
                       f"BRIDGE_UID={os.getuid()}\nBRIDGE_GID={os.getgid()}\nBRIDGE_PORT={port}\n")
    except OSError:
        raise StagingError("Staging initialization incomplete; inspect private runtime directory; no overwrite") from None
    return directory


def _load(path):
    config=read_private_json(path)
    if config.get("mode") != "simulation_only":
        raise StagingError("Only simulation staging is supported")
    return config


def serve(path: Path, container_only: bool):
    import uvicorn
    from bridge.api import create_app, Principal
    if os.getuid()==0 or os.getgid()==0:
        raise StagingError("Controller must run non-root")
    if container_only and not Path("/.dockerenv").is_file():
        raise StagingError("Container-only bind refused outside container")
    cfg=_load(path)
    try:
        grants={token:Principal(v["role"],frozenset(tuple(x) for x in v["scopes"]),
                                enrollment_delegate=v.get("enrollment_delegate"))
                for token,v in cfg["grants"].items()}
        app=create_app(cfg["dsn"],[tuple(x) for x in cfg["projects"]],grants)
    except Exception:
        # Dependency errors can include database connection details.
        raise StagingError("Controller configuration or database initialization failed") from None
    uvicorn.run(app,host="0.0.0.0" if container_only else "127.0.0.1",port=8000,
                access_log=False)


def simulate(path: Path):
    import httpx
    from bridge.simulator import run_once
    from urllib.parse import urlsplit
    cfg=_load(path)
    try:
        url=urlsplit(cfg["url"])
        if (url.scheme!="http" or url.hostname!="127.0.0.1"
                or url.port is None or url.username is not None or url.password is not None
                or url.path not in ("","/") or url.query or url.fragment):
            raise ValueError
        token=cfg["token"]
        if not isinstance(token,str) or len(token)<32:
            raise ValueError
        with httpx.Client(base_url=cfg["url"],trust_env=False,follow_redirects=False,timeout=10) as c:
            return run_once(c,{"Authorization":"Bearer "+token})
    except (httpx.HTTPError,ValueError,KeyError):
        raise StagingError("Local simulated worker request blocked or unsuccessful") from None


def local_mcp(path: Path):
    from bridge.mcp_tools import create_mcp, ControllerError
    cfg=_load(path)
    try:
        create_mcp(cfg["url"],cfg["token"]).run(transport="stdio")
    except (KeyError,ControllerError):
        raise StagingError("Invalid local MCP configuration") from None


def main():
    parser=argparse.ArgumentParser(description="Simulation-only staging operations")
    commands=parser.add_subparsers(dest="command",required=True)
    init=commands.add_parser("init")
    init.add_argument("--directory",type=Path,required=True)
    init.add_argument("--port",type=int,default=8765)
    for name in ("serve","simulate","mcp"):
        sub=commands.add_parser(name)
        sub.add_argument("--config",type=Path,required=True)
        if name=="serve":
            sub.add_argument("--container-only",action="store_true")
    args=parser.parse_args()
    try:
        if args.command=="init":
            initialize(args.directory,args.port)
            print("Private staging configuration created (no secrets printed)")
        elif args.command=="serve":
            serve(args.config,args.container_only)
        elif args.command=="simulate":
            print(json.dumps({"simulated_job_processed":simulate(args.config)}))
        else:
            local_mcp(args.config)
    except StagingError as exc:
        parser.exit(1,f"Staging blocked: {exc}\n")


if __name__=="__main__":
    main()
