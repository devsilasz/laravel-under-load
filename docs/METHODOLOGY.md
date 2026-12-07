# Benchmark methodology

## Scope

The lab compares two complete implementations of the same small API: Laravel PHP behind Nginx/PHP-FPM and Laravel Rust on its native HTTP server. Both use PostgreSQL and the same seeded data, SQL behavior, request payloads, and prime-counting algorithm. This is not a language-only or ORM comparison, and it does not represent Laravel Octane.

## Workloads and defaults

The runner measures five isolated routes: `/health`, list posts, show one post, create a post, and CPU work. It uses k6's closed-loop `constant-vus` executor with 1, 10, and 50 virtual users. Each run has a 10-second warm-up and a 30-second measurement; the default matrix repeats each API/scenario/load combination three times. PHP and Rust run sequentially, with their order alternated across repetitions.

There are no artificial pauses between requests. A VU starts its next iteration after its current request and checks complete, so the offered request rate falls when a server slows down. The CPU route uses the same trial-division prime algorithm in both implementations.

## Controls

- Before each warm-up and measurement, the runner restores the schema and the same 10,000-post dataset.
- The contract suite runs against both APIs before a benchmark. k6 also checks response status and content during each run; errors stop the benchmark.
- Each application container has a 2-CPU quota and 512 MiB memory limit. PostgreSQL has 2 CPUs and 1 GiB; k6 has 2 CPUs and 512 MiB.
- PHP uses four FPM workers, OPcache, and no JIT. Rust runs a release build with two Tokio worker threads and a four-connection PostgreSQL pool.
- The manifest records arguments, versions, source hashes, container image IDs, and host details. Secrets are removed.

These controls make runs repeatable, not identical to dedicated hardware. CPU quotas do not reserve cores. Both applications share the Docker VM and host; PostgreSQL and k6 can become bottlenecks. The database reset also changes cache state, so the experiment is neither fully cold-cache nor perfectly warm-cache.

## Metrics

- **Throughput:** k6 requests per second.
- **Latency:** average, p50, p95, and p99 HTTP request duration for each run.
- **Errors:** failed HTTP requests, application errors, and failed response checks.
- **CPU and memory:** Docker container samples for the application, database, and k6 generator. PHP measurements include Nginx and all FPM workers; Rust measurements include the binary, runtime, and allocator.

The report keeps percentiles per run; it does not average p99 values across runs. Repetition summaries show median and min/max RPS, not confidence intervals. Resource sampling uses repeated `docker stats` calls and requires at least two samples per container.

## Interpreting results

Treat one-repetition or reduced matrices as pipeline checks. For conclusions, run the full matrix and examine tail latency, error rates, resource use, and variability together with throughput. The health route mostly reflects fixed server/runtime overhead; database routes may be limited by PostgreSQL; the CPU route reflects this algorithm and these configurations only.

No result from this lab alone establishes that one language or framework is universally faster, cheaper, or more efficient. Results depend on the host, Docker VM, server configuration, workload, and team requirements.
