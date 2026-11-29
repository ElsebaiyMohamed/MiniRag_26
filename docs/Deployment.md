# Deployment and hardening

The Docker Compose stack is set up for easy local use. Before you expose it to other people or the internet, work through this checklist.

> **Authentication is opt-in in this release.** It is disabled by default for backward compatibility, and the API logs a warning while disabled. Enable built-in API-key authentication before exposing the service. Network isolation, TLS, and secret management are still required.

## Checklist

- [ ] Remove published ports for internal services ([Ports](#ports))
- [ ] Use strong, unique secrets and keep them out of git ([Secrets](#secrets))
- [ ] Add TLS and an upload limit to Nginx ([Nginx](#nginx))
- [ ] Add authentication in front of the API ([Authentication](#authentication))
- [ ] Configure the worker count and metrics mode ([Workers](#workers))
- [ ] Back up the database and the uploads volume ([Backups](#backups))
- [ ] Protect Grafana and Prometheus ([Monitoring access](#monitoring-access))

## Ports

`docker/docker-compose.yml` publishes every service to the host for convenience. In production, only Nginx should be reachable from outside. Remove the `ports:` entries for these services, because other containers reach them over the internal `bakend` network by service name:

| Service | Published today | Production |
|---|---|---|
| `nginx` | `80` | Keep (and add `443`) |
| `fastapi` | `8000` | Remove. Reach it through Nginx |
| `pgvector` | `5432` | Remove |
| `postgres-exporter` | `9187` | Remove |
| `node-exporter` | `9100` | Remove |
| `prometheus` | `9090` | Remove, or restrict to a private network |
| `grafana` | `3000` | Remove and serve through Nginx, or restrict to a private network |

If you must reach a service from the host, bind it to localhost only, for example `"127.0.0.1:5432:5432"`.

A published database port combined with a weak password is the most common way a stack like this gets compromised.

## Secrets

- Real env files (`docker/envv/.env.*`, `src/.env.app`) and the local `src/models/db_schemas/minirag26/alembic.ini` are git-ignored. Keep them that way and never commit them. The Docker image uses the tracked `docker/minirag/alembic.example.ini`; no host-side Docker Alembic INI file is needed.
- Replace every placeholder password: Postgres, Grafana (`GF_SECURITY_ADMIN_PASSWORD`), and the postgres-exporter credentials.
- Use one database password in all four places listed in [Configuration](Configuration.md#database-credentials-must-match-everywhere).
- Treat `COHERE_API_KEY` and `OPENAI_API_KEY` as money. Restrict them in the provider's dashboard where possible, and rotate them if they leak.
- For shared or production hosts, prefer Docker secrets or a secrets manager over plain env files.
- Keep `GF_USERS_ALLOW_SIGN_UP=false`.

## Nginx

The bundled config (`docker/nginx/default.conf`) proxies everything to `fastapi:8000` and nothing else. Two changes are needed for real use.

### Upload size

Nginx rejects request bodies above 1 MB by default, so uploads larger than that fail with `413` when sent through port 80. Set a limit at least as large as `FILE_MAX_SIZE_IN_MB`:

```nginx
server {
    listen 80;
    server_name localhost;

    client_max_body_size 10m;

    location / {
        proxy_pass http://fastapi:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Answers can take a while with slower models, so you may also want `proxy_read_timeout 120s;` inside `location /`.

### TLS

Terminate TLS at Nginx. A minimal example, assuming your certificate files are mounted into the container (for instance obtained with certbot):

```nginx
server {
    listen 80;
    server_name your.domain;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl;
    server_name your.domain;

    ssl_certificate     /etc/nginx/certs/fullchain.pem;
    ssl_certificate_key /etc/nginx/certs/privkey.pem;

    client_max_body_size 10m;

    location / {
        proxy_pass http://fastapi:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Add `"443:443"` to the `nginx` ports and mount the certificates as a volume.

## Authentication

Built-in API-key authentication is disabled by default. Enable it in `src/.env.app` or `docker/envv/.env.app`:

```ini
AUTH_ENABLED=true
API_KEYS="<sha256-hash-1>,<sha256-hash-2>"
AUTH_HEADER="X-API-Key"
AUTH_PROTECT_DOCS=true
METRICS_TOKEN="<separate-prometheus-token>"
```

From the repository root, generate an API key and its SHA-256 hash:

```bash
python -m src.tools.make_api_key
```

Give the printed key to the client and put only its hash in `API_KEYS`. Clients can send it using `X-API-Key` (or the configured `AUTH_HEADER`) or `Authorization: Bearer <key>`. Every base, data, and NLP route is protected; `/health` remains public. `/metrics` accepts an API key or the separate `METRICS_TOKEN`. Set `AUTH_PROTECT_DOCS=false` only if you intentionally want `/docs`, `/redoc`, and `/openapi.json` to remain public.

For rotation, add the new hash alongside the old one, deploy, move clients and Prometheus to the new credentials, then remove the old hash. The server logs the matching key index (for example, `key#2`) and never logs key material or hashes.

Authentication does not replace network controls. Keep the API behind TLS and a trusted reverse proxy, and do not publish the FastAPI container port in production. For Prometheus credentials, see [Monitoring](Monitoring.md#scraping-when-api-authentication-is-enabled).

You can add Nginx basic authentication as an additional access-control layer if required.

## Workers

The Docker image starts `uvicorn` with four workers (`--workers 4`).

**Metrics.** Docker sets `PROMETHEUS_MULTIPROC_DIR` and the entrypoint prepares it before starting workers, allowing `/metrics` to aggregate across workers. See [Monitoring](Monitoring.md#multiple-workers).

To change the worker count, edit the `CMD` in `docker/minirag/DockerFile` and rebuild.

## Backups

State lives in named Docker volumes. Back up the first two together, because uploaded files and database rows reference each other:

| Volume | Contents |
|---|---|
| `pgvector_data` | PostgreSQL: projects, assets, chunks, and (with pgvector) the vectors |
| `fast_api_data` | Uploaded files under `/app/assets` |
| `grafana_data`, `prometheus_data` | Dashboards and metrics history (optional) |

Logical database backup and restore:

```bash
# backup (run from docker/)
docker compose exec -T pgvector pg_dump -U postgres minirag26 > minirag26.sql

# restore into an empty database
docker compose exec -T pgvector psql -U postgres minirag26 < minirag26.sql
```

Vectors can always be rebuilt from chunks with `index/push` and `"do_reset": 1`, so the chunks and the uploaded files are the data that matters most.

## Upgrades and migrations

Database migrations run automatically on container start (`alembic upgrade head` in `entrypoint.sh`). To upgrade:

```bash
git pull
cd docker
docker compose up -d --build
```

### Database migrations in Docker

The Docker image uses the canonical Alembic configuration template:

`src/models/db_schemas/minirag26/alembic.ini.example`

During image construction, the template is copied into the runtime image as `alembic.ini`.

Alembic resolves the database connection using the application's environment settings. Under Docker Compose, the database host is `pgvector`, which is the PostgreSQL service name.

This keeps the migration configuration consistent between local development and Docker deployments without maintaining separate Alembic templates.

Read `Changelog.md` first. If a release changes the embedding setup, re-index your projects with `"do_reset": 1`.

## Monitoring access

Prometheus has no authentication, and Grafana is protected only by its login. Keep both on a private network, or serve Grafana through Nginx with TLS. When Prometheus scrapes the API directly over the internal Docker network, configure its dedicated scrape credential as described in [Monitoring](Monitoring.md#scraping-when-api-authentication-is-enabled). To prevent external clients from reaching metrics through the public Nginx proxy, add:

```nginx
location = /metrics {
    return 404;
}
```

## Resource planning

- The API itself is light. Cost and latency come from the embedding and generation providers.
- Indexing a large project sends many embedding requests, so expect provider rate limits.
- Local models through Ollama need enough RAM or VRAM for both the generation and the embedding model.
- Postgres memory settings matter once collections grow. Keep the pgvector index threshold in mind. See [Configuration](Configuration.md#vector-database).

## Releasing

1. Move the *Unreleased* entries in `Changelog.md` under a new version heading with the date.
2. Update the version in `pyproject.toml`.
3. Commit, then tag: `git tag vX.Y.Z && git push --tags`.
4. Publish a GitHub release with the changelog section as the notes.

`pyproject.toml` is the single source of truth for the application version.
Do not update version values in environment files or application code manually.

Versioning follows [Semantic Versioning](https://semver.org).
