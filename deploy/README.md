# Disposable local staging package

This package intentionally supports simulation only. It does not start,
replace, upgrade or configure Hermes, expose an external MCP endpoint,
or grant sudo. Do not deploy to production. Use a disposable Linux host
or suitable local test environment with Python 3.12 and Docker Compose v2
already available for the ordinary authorized user. No installer runs sudo.

## Initialize (once)

From repository root, as a non-root user:

```sh
python -m bridge.staging init --directory deploy/runtime
```

An optional `--port 8765` selects a loopback port. Initialization fails if the
directory already exists; it never replaces existing credentials. Files are
owner-private and ignored by Git and excluded from the Docker build context.
The generated PostgreSQL password, owner token and worker token are distinct.
Do not paste or share any runtime file, token or database connection string.
Keep the files with their corresponding database volume.

## Start the disposable stack

```sh
docker compose --env-file deploy/runtime/compose.env -f deploy/compose.yaml up -d --build --wait
```

The controller container runs non-root, has no Docker socket, drops Linux
capabilities and uses a read-only root filesystem. The database uses an internal network with no
published port. The controller also uses a frontend bridge network solely
for the loopback-published port; this network does not enforce outbound egress
restrictions. Controller access is bound to the host loopback; do not
publish it via a reverse proxy or tunnel. The generated grants are local
test configuration, not production OAuth. Docker access itself is privileged
on many installations; use only an already authorized test host.

## Simulated local loop

With Python httpx available in a separate environment:

```sh
python -m deploy.smoke --phase create
```

This sends a harmless simulated job, retrieves the report, checks unauthenticated
and cross-role denial, and does not contact Hermes.

The local MCP process can also be launched with the project dependencies
installed in an isolated environment:

```sh
python -m bridge.staging mcp --config deploy/runtime/owner.json
```

This is local stdio only, not a public ChatGPT connection. To run another
single simulated worker poll, use:

```sh
python -m bridge.staging simulate --config deploy/runtime/worker.json
```

## Stop, recover, and rollback

```sh
docker compose --env-file deploy/runtime/compose.env -f deploy/compose.yaml down
docker compose --env-file deploy/runtime/compose.env -f deploy/compose.yaml up -d --wait
python -m deploy.smoke --phase recover
```

Normal down preserves the database volume; do not use `down -v` on any
non-disposable data. CI deletes only its temporary test volume. A fresh
configuration cannot recover an old database if credentials differ.
A production installer, backup/restore procedure, signed release, remote
enrollment/worker authentication, real Hermes worker, and upgrade/rollback
acceptance are still pending. This package is a stepping stone, not a
production installer.
