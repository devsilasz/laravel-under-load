"""Reproducible lab orchestration using Docker Compose and the Python standard library."""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import secrets
import subprocess
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from contract import verify

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "benchmarks" / "results"
COMPOSE = ["docker", "compose", "--project-directory", str(ROOT), "-f", str(ROOT / "compose.yaml")]

def run(args, capture=False, **kwargs):
    return subprocess.run(args, cwd=ROOT, text=True, encoding="utf-8", errors="replace",
                          check=True, stdout=subprocess.PIPE if capture else None, **kwargs)

def compose(*args, capture=False, **kwargs):
    return run(COMPOSE + list(args), capture, **kwargs)

def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def initialize():
    path = ROOT / ".env"
    if path.exists():
        print(".env already exists; preserving credentials.")
        return
    with path.open("x", encoding="utf-8") as stream:
        stream.write("DB_PASSWORD=" + secrets.token_hex(24) + "\n")
        stream.write("APP_KEY=base64:" + base64.b64encode(secrets.token_bytes(32)).decode() + "\n")
    if os.name != "nt":
        path.chmod(0o600)
    print("Created .env with random local credentials.")

def reset_database():
    sql = "\n".join((ROOT / "infrastructure" / name).read_text(encoding="utf-8")
                    for name in ["schema.sql", "reset.sql"])
    compose("exec", "-T", "db", "psql", "-v", "ON_ERROR_STOP=1", "-U", "laboratory", "-d", "laboratory",
            capture=True, input=sql)

def activate(target):
    compose("stop", "rust" if target == "php" else "php")
    compose("up", "-d", "--wait", "--no-build", target)

def contract_test(output):
    records = {}
    output.mkdir(parents=True, exist_ok=True)
    for target, port in [("php", 8081), ("rust", 8082)]:
        activate(target)
        reset_database()
        records[target] = verify(f"http://127.0.0.1:{port}")
        write_json(output / f"contract-{target}.json", records[target])
    assert records["php"] == records["rust"], "The APIs differ under the shared contract."
    reset_database()
    print(f"Contract equivalence confirmed: {len(records['php'])} cases per implementation.")

def metadata(args):
    info = json.loads(run(["docker", "info", "--format", "{{json .}}"], True).stdout)
    config = json.loads(compose("--profile", "tools", "config", "--format", "json", capture=True).stdout)
    k6_version = compose("run", "--rm", "--no-deps", "k6", "version", capture=True).stdout
    for service in config.get("services", {}).values():
        for key in list(service.get("environment", {})):
            if key in {"APP_KEY", "DB_PASSWORD", "POSTGRES_PASSWORD", "DATABASE_URL"}:
                service["environment"][key] = "[REMOVIDO]"
    sources = {}
    for folder in ["laravel-php", "laravel-rust", "infrastructure", "scripts", "benchmarks/k6"]:
        for path in (ROOT / folder).rglob("*"):
            if path.is_file() and not any(part in {"vendor", "target", "storage", "__pycache__", "cache"} for part in path.parts):
                sources[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    images = json.loads(compose("images", "--format", "json", capture=True).stdout)
    image_ids = sorted({item["ID"] for item in images if item.get("ID")} | {config["services"]["k6"]["image"]})
    image_details = json.loads(run(["docker", "image", "inspect", *image_ids], True).stdout) if image_ids else []
    return {
        "started_at": datetime.now(timezone.utc).isoformat(), "status": "running",
        "host": {"platform": platform.platform(), "processor": platform.processor(), "logical_cpus": os.cpu_count()},
        "docker": {key: info.get(key) for key in ["ServerVersion", "OperatingSystem", "KernelVersion", "NCPU", "MemTotal", "Architecture"]},
        "compose_version": compose("version", capture=True).stdout.strip(),
        "configuration": config, "arguments": vars(args), "source_sha256": sources,
        "images": [{"id": image["Id"], "digests": image.get("RepoDigests", [])} for image in image_details],
        "versions": {
            "php": compose("exec", "-T", "php", "php", "-v", capture=True).stdout,
            "laravel_php": compose("exec", "-T", "php", "php", "artisan", "--version", capture=True).stdout,
            "postgres": compose("exec", "-T", "db", "postgres", "--version", capture=True).stdout,
            "rust_framework": "0.2.0", "rust_compiler": "1.99.0",
            "k6": k6_version,
        },
    }

def k6_arguments(target, case, vus, duration, limit, summary):
    return ["run", "--no-deps", "-e", f"BASE_URL=http://{target}:8000", "-e", f"CASE={case}",
            "-e", f"VUS={vus}", "-e", f"DURATION={duration}s", "-e", f"CPU_LIMIT={limit}",
            "-e", f"SUMMARY=/benchmarks/results/{summary}"]

def sample_stats(ids, stop, path, failures):
    try:
        with path.open("w", encoding="utf-8") as output:
            while not stop.is_set():
                result = run(["docker", "stats", "--no-stream", "--format", "{{json .}}", *ids], True, timeout=15)
                timestamp = datetime.now(timezone.utc).isoformat()
                for line in result.stdout.splitlines():
                    output.write(json.dumps({"timestamp": timestamp, **json.loads(line)}) + "\n")
                output.flush()
                stop.wait(0.25)
    except Exception as error:
        failures.append(str(error))

def measurement(target, case, vus, repeat, args, folder):
    stem = f"{target}-{case}-vu{vus}-r{repeat}"
    relative = folder.relative_to(RESULTS).as_posix()
    reset_database()
    with (folder / f"{stem}-warmup.log").open("w", encoding="utf-8") as log:
        command = k6_arguments(target, case, vus, args.warmup, args.cpu_limit, f"{relative}/{stem}-warmup.json")
        subprocess.run(
                COMPOSE + command[:1] + ["--rm"] + command[1:] + ["k6", "run", "/benchmarks/k6/scenario.js"],
                cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=True)
    reset_database()
    name = "lab-k6-" + secrets.token_hex(6)
    command = k6_arguments(target, case, vus, args.duration, args.cpu_limit, f"{relative}/{stem}.json")
    compose(*command[:1], "-d", "--name", name, *command[1:], "k6", "run", "/benchmarks/k6/scenario.js", capture=True)
    ids = [compose("ps", "-q", service, capture=True).stdout.strip() for service in [target, "db"]] + [name]
    stop, failures = threading.Event(), []
    sampler = threading.Thread(target=sample_stats, args=(ids, stop, folder / f"{stem}-resources.jsonl", failures))
    sampler.start()
    try:
        exit_code = run(["docker", "wait", name], True).stdout.strip()
        (folder / f"{stem}.log").write_text(run(["docker", "logs", name], True, stderr=subprocess.STDOUT).stdout, encoding="utf-8")
        if exit_code != "0":
            raise RuntimeError(f"k6 exited with code {exit_code}: {stem}")
    finally:
        stop.set()
        sampler.join(timeout=30)
        run(["docker", "rm", "-f", name], True)
    if sampler.is_alive() or failures:
        raise RuntimeError(f"Falha na coleta de recursos: {failures}")
    if not (folder / f"{stem}.json").exists():
        raise RuntimeError(f"Resumo k6 ausente: {stem}")
    write_json(folder / f"{stem}-run.json", {"target": target, "case": case, "vus": vus, "repeat": repeat,
               "duration_seconds": args.duration, "cpu_limit": args.cpu_limit, "containers": dict(zip([target, "db", "k6"], ids))})

def benchmark(args):
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    folder = RESULTS / (timestamp + "-" + secrets.token_hex(3))
    folder.mkdir(parents=True)
    manifest = {"status": "preflight", "arguments": vars(args)}
    write_json(folder / "manifest.json", manifest)
    try:
        contract_test(folder)
        compose("up", "-d", "--wait", "--no-build", "php", "rust")
        manifest = metadata(args)
        write_json(folder / "manifest.json", manifest)
        for repeat in range(1, args.repeats + 1):
            order = ["php", "rust"] if repeat % 2 else ["rust", "php"]
            for case in args.cases:
                for vus in args.vus:
                    for target in order:
                        print(f"Run {repeat}: {target}, {case}, {vus} VUs", flush=True)
                        activate(target)
                        measurement(target, case, vus, repeat, args, folder)
        manifest["status"] = "complete"
        write_json(folder / "manifest.json", manifest)
        run([sys.executable, str(ROOT / "scripts" / "report.py"), "--directory", str(folder)])
    except BaseException as error:
        manifest["status"] = "failed"
        manifest["error"] = str(error)
        raise
    finally:
        manifest["finished_at"] = datetime.now(timezone.utc).isoformat()
        write_json(folder / "manifest.json", manifest)
    print(f"Resultados: {folder}")

def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("Value must be positive.")
    return number

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["init", "build", "up", "down", "reset", "test", "benchmark"])
    parser.add_argument("--vus", type=positive, nargs="+", default=[1, 10, 50])
    parser.add_argument("--duration", type=positive, default=30)
    parser.add_argument("--warmup", type=positive, default=10)
    parser.add_argument("--repeats", type=positive, default=3)
    parser.add_argument("--cpu-limit", type=positive, default=50000)
    parser.add_argument("--cases", nargs="+", choices=["health", "list", "show", "create", "cpu"],
                        default=["health", "list", "show", "create", "cpu"])
    args = parser.parse_args()
    if args.cpu_limit > 100000:
        parser.error("--cpu-limit must be <= 100000")
    if args.action == "init":
        initialize()
        return
    compose("config", "--quiet")
    if args.action == "build":
        compose("build")
    elif args.action == "up":
        compose("up", "-d", "--wait", "php", "rust")
    elif args.action == "down":
        compose("down")
    elif args.action == "reset":
        reset_database()
    elif args.action == "test":
        compose("up", "-d", "--wait", "--no-build", "php")
        compose("exec", "-T", "php", "php", "tests/unit.php")
        contract_test(RESULTS / ("contract-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")))
    elif args.action == "benchmark":
        benchmark(args)

if __name__ == "__main__":
    main()
