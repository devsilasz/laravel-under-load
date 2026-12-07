FROM rust:1.99.0-bookworm AS build
WORKDIR /app
COPY laravel-rust/ /app/
RUN cargo build --release --locked && cargo test --locked

FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl libgcc-s1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 app
WORKDIR /app
COPY --from=build /app/target/release/posts-lab /usr/local/bin/posts-lab
RUN mkdir -p public resources/views storage/logs && chown -R app:app /app
USER app
EXPOSE 8000
CMD ["posts-lab"]
