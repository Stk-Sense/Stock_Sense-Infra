# StockSense Infrastructure

Runs the whole StockSense platform on one machine with Docker Compose: datastores, migrations, services, dashboard and API gateway.

## Quick start

Clone the three repositories side by side. The compose file builds from `../Stock_Sense-Backend` and `../Stock_Sense-Frontend`.

```bash
cd Stock_Sense-Infra
cp .env.example .env      # optional: every value has a development default
make up                   # build and start, waiting until everything is healthy
```

Then open **http://localhost:8080**, and check the stack from end to end:

```bash
python3 scripts/smoke_test.py
```

The smoke test syncs real candles, creates a strategy and backtests it. It needs internet access, and it leaves a uniquely named strategy and a backtest run behind.

| Command | Purpose |
|---|---|
| `make up` | Build and start |
| `make down` | Stop, keeping data |
| `make logs` | Follow logs |
| `make ps` | Show status |
| `make config` | Validate the compose file |
| `make reset` | Stop and **delete all data** |

## Architecture

```mermaid
flowchart TD
    U["Browser"] -- "localhost:8080" --> GW["gateway (nginx)"]
    GW -- "/" --> FE["frontend (nginx)"]
    GW -- "/api/market" --> MD["market-data-service :8001"]
    GW -- "/api/strategy" --> ST["strategy-service :8002"]
    GW -- "/api/backtest" --> BT["backtest-service :8003"]

    BT --> ST
    BT --> RD[("redis")]
    RD --> WK["backtest-worker"]

    MD --> PG[("postgres")]
    ST --> PG
    BT --> PG
    WK --> PG
    MG["migrate (runs once per start)"] --> PG

    MD -- "read/write" --> VOL[("market_data_store volume")]
    WK -- "read only" --> VOL
    BT -- "read only" --> VOL
```

| Service | Image | Host port | Depends on |
|---|---|---|---|
| `postgres` | `postgres:16-alpine` | 127.0.0.1:5432 | |
| `migrate` | `postgres:16-alpine` | | postgres healthy |
| `redis` | `redis:7-alpine` | 127.0.0.1:6379 | |
| `market-data-service` | built from Backend | 127.0.0.1:8001 | migrate, redis |
| `strategy-service` | built from Backend | 127.0.0.1:8002 | migrate |
| `backtest-service` | built from Backend | 127.0.0.1:8003 | migrate, redis, strategy-service |
| `backtest-worker` | same as backtest-service | | backtest-service started |
| `frontend` | built from Frontend | | |
| `gateway` | `nginxinc/nginx-unprivileged:1.27-alpine` | 127.0.0.1:8080 | frontend and all services healthy |

Persistent volumes: `postgres_data`, `redis_data`, `market_data_store`.

## System design decisions

**A gateway gives one origin.** The browser only talks to the gateway, so there is no CORS and services can move without frontend changes. It strips the `/api/<service>` prefix before proxying.

**The gateway resolves upstreams per request.** Upstreams are nginx variables resolved through Docker's DNS, so restarting a service, which changes its IP, doesn't need a gateway restart.

| Gateway responsibility | Setting |
|---|---|
| Rate limit | 30 requests/s per client IP with a burst of 60, then 429 |
| Request size | 1 MB |
| Tracing | Passes on `X-Correlation-ID`, or creates one |
| Internal endpoints | `/v1/metrics` and `/v1/ready` return 404 from outside |
| Security headers | `nosniff`, `X-Frame-Options: DENY`, `no-referrer` |

**Migrations run on every start.** A one-shot `migrate` container applies every file in `migrations/` in order. They are all idempotent, and unlike `/docker-entrypoint-initdb.d` this also upgrades a database that already has data. Add a change as a new numbered file written with `IF NOT EXISTS`.

| Migration | Tables |
|---|---|
| `001_init_market_data.sql` | `sync_state`, `sync_runs` |
| `002_strategies.sql` | `strategies`, `strategy_versions` |
| `003_backtests.sql` | `backtest_runs` |

**Host ports bind to localhost.** Nothing is authenticated until Phase 6, so nothing is reachable from the network by default.

**The data lake is shared by volume.** Only the Market Data Service writes it, and its atomic writes let the worker read at any time. Workers mount it read-only. This ties them to one host, so scaling out needs object storage (Phase 11).

**Containers run unprivileged.** Every image built here, and the gateway, runs as a non-root user.

## Configuration

See [`.env.example`](.env.example) for everything.

| Variable | Default | Notes |
|---|---|---|
| `EXCHANGE_ID` | `binance` | Any CCXT exchange. Binance blocks some regions; try `kraken` or `bybit` if syncs fail |
| `ADMIN_API_KEY` | `dev-admin-secret-key-12345` | Required to start syncs. **Change it** outside local development |
| `POSTGRES_PASSWORD` | `postgres` | **Change it** outside local development |
| `DEFAULT_SYMBOLS` | `BTC/USDT,ETH/USDT` | Synced automatically every 5 minutes |
| `DEFAULT_TIMEFRAMES` | `1h,1d,15m,4h` | First sync of each downloads 2 years, which takes a while |
| `ENABLE_SCHEDULER` | `true` | Set `false` to sync only on request |
| `BACKTEST_WORKER_CONCURRENCY` | `2` | Simultaneous backtests per worker container |
| `BACKTEST_TIMEOUT_SECONDS` | `1800` | Per-run limit |
| `GATEWAY_PORT` | `8080` | Change it if the port is taken |

## CI

Each repository has its own workflow in `.github/workflows/ci.yml`, because a workflow only runs for the repository that contains it.

| Repository | Checks |
|---|---|
| Infra | Compose file valid, gateway config valid, migrations apply twice on a real Postgres |
| Backend | Ruff, all test suites, contracts up to date, all images build |
| Frontend | ESLint, tests, production build, image builds |

The workflows have not yet run on GitHub. They are first exercised when these changes are pushed.

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| `Cannot connect to the Docker daemon` | Docker isn't running. With Docker Desktop on Linux, run `systemctl --user start docker-desktop` and `docker context use desktop-linux` |
| `port is already allocated` | Change the matching `*_PORT` in `.env` |
| Sync fails with a restricted-location error | Change `EXCHANGE_ID` |
| Backtest fails with "No candles" | Sync that symbol and timeframe in the Data console first |
| Runs stay `QUEUED` | Check the worker with `docker compose logs backtest-worker` |
| Tracing a request | Search all logs for the trace ID shown in the UI: `docker compose logs \| grep <id>` |

## Not production ready

This setup is for local development and demos. Before exposing it, it still needs authentication (Phase 6), TLS, real secrets management, backups, monitoring and resource limits (Phases 10 and 11).
