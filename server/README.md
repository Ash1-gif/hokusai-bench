# Hokusai Bench Live (server)

Small server for the live link: friends' PCs send progress and results, the owner watches them at `/admin`.
Standard library only (Python 3.12, SQLite). One container, one volume.

## Coolify

1. New resource → this Git repo, build pack **Dockerfile**, base directory `/server`.
2. Environment: `ADMIN_TOKEN` = long random string (`python -c "import secrets;print(secrets.token_urlsafe(32))"`),
   optional `SERVER_NAME`.
3. Persistent storage: volume at `/data`.
4. Domain with HTTPS, port 8000. Healthcheck: `/health`.

Then open `https://<domain>/admin`, log in with the token, press **New invite link** and send the link.
In the app: **Leaderboard → Live link** → paste → **Connect**. CLI: `bench live join <link>`.

## Local

```bash
ADMIN_TOKEN=test DATA_DIR=/tmp/live python server/live_server.py   # http://127.0.0.1:8000/admin
```

## What is stored

Per PC: a chosen name, hardware profile without paths, user name or host name, progress states,
result rows of each session (`runs.jsonl` lines), PC score, report files. No IP addresses (no access log).
