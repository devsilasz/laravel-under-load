# Laravel Under Load

**Same API. Same data. Different runtimes.**

A reproducible lab comparing a Laravel PHP API with Laravel Rust across HTTP, PostgreSQL, and CPU-bound workloads. It measures two complete application stacks; it does not isolate programming languages or predict performance for every Laravel application.

## What it runs

- PHP 8.5.2, Laravel 13.45, Nginx, PHP-FPM, and OPcache.
- Rust 1.99, Laravel Rust 0.2.0 (beta), Axum, and Tokio.
- PostgreSQL 18.7, seeded with 10,000 deterministic posts.
- k6 scenarios for health checks, list, show, create, and CPU work.

The APIs share the same routes and response contract. Only one API is load-tested at a time. Docker applies the same CPU and memory limits to each application container.

## Requirements

- Docker Engine with Linux containers and a current Docker Compose that supports `up --wait` and `pull_policy: build`.
- Python 3.11 or later.
- Internet access and disk space for the first image builds and Rust compilation.

PHP, Composer, Rust, and k6 run in containers. Local ports are 8081 (PHP) and 8082 (Rust); PostgreSQL is internal to the Compose network. Local credentials are generated in `.env`, which is ignored by Git.

## Quick start

From the repository root:

```sh
python3 scripts/lab.py init
docker compose up -d --wait
```

Compose builds the PHP and Rust images, starts PostgreSQL, and waits for the services to become healthy. The `k6` image is pulled when a benchmark runs.

Check the APIs:

```sh
curl http://localhost:8081/health
curl http://localhost:8082/health
```

Stop the lab and retain the database volume:

```sh
python3 scripts/lab.py down
```

## API

| Method | Route | Purpose |
|---|---|---|
| GET | `/health` | Health check; no database query |
| GET | `/posts?page=1&per_page=20` | Paginated posts and total count |
| GET | `/posts/{id}` | Fetch one post |
| POST | `/posts` | Create a post from JSON `title` and `body` |
| GET | `/cpu?limit=50000` | Count and sum primes up to the limit |

## Validate and compare

Run the functional checks first:

```sh
python3 scripts/lab.py test
python3 scripts/test_tools.py
```

`lab.py test` runs the PHP algorithm checks and sends the same HTTP cases to both APIs, comparing status codes and JSON responses. Rust tests run during its image build. `test_tools.py` checks resource-unit parsing used by reports.

Run the default performance matrix:

```sh
python3 scripts/lab.py benchmark
```

The default matrix has five scenarios, 1/10/50 virtual users, a 10-second warm-up, a 30-second measurement, and three repetitions for each API (90 measured runs). It can take over an hour.

For a shorter pipeline check:

```sh
python3 scripts/lab.py benchmark --cases health cpu --vus 1 10 --duration 30 --warmup 10 --repeats 1
```

A one-repetition run is useful for checking the pipeline, not for drawing broad conclusions. See [the methodology](docs/METHODOLOGY.md) before interpreting results.

## Results

Each benchmark writes a run directory under `benchmarks/results/` with a manifest, raw k6 summaries and logs, Docker resource samples, `comparison.csv`, and `REPORT.md`. The report is generated automatically; run `python3 scripts/report.py` to regenerate the latest complete report. Optional plots require `matplotlib` and `--plot`.

Benchmark output is ignored by Git, so no performance measurements are included in this repository. RPS should be read alongside p95/p99 latency, errors, CPU, and memory. The PHP container includes Nginx and all FPM workers; Rust includes its runtime and allocator. Database, Docker VM, host load, and the k6 generator can affect the measurements.
