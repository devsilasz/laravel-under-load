"""Generate tables only from complete benchmark runs."""
import argparse
import csv
from collections import defaultdict
import json
from pathlib import Path
import re
import statistics

ROOT = Path(__file__).resolve().parents[1]

def memory_bytes(value):
    match = re.fullmatch(r"([0-9.]+)\s*([A-Za-z]+)", value.strip())
    if not match:
        raise ValueError(f"Unknown memory unit: {value}")
    amount, unit = match.groups()
    units = {"B": 1, "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3,
             "kB": 1000, "KB": 1000, "MB": 1000**2, "GB": 1000**3}
    return float(amount) * units[unit]

def resources(path, containers):
    groups = defaultdict(list)
    for line in path.read_text(encoding="utf-8").splitlines():
        sample = json.loads(line)
        for role, identifier in containers.items():
            if sample.get("Name") == identifier or identifier.startswith(sample.get("ID", "!")):
                groups[role].append((float(sample["CPUPerc"].rstrip("%")),
                                    memory_bytes(sample["MemUsage"].split("/")[0])))
                break
    output = {}
    for role in containers:
        samples = groups[role]
        if len(samples) < 2:
            raise ValueError(f"Fewer than two resource samples for {role}: {path.name}")
        cpu, memory = zip(*samples)
        output[role] = {"samples": len(samples), "cpu_mean_percent": statistics.mean(cpu),
                        "cpu_peak_percent": max(cpu), "memory_mean_mib": statistics.mean(memory) / 1024**2,
                        "memory_peak_mib": max(memory) / 1024**2}
    return output

def rows_for(directory):
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if manifest["status"] != "complete":
        raise ValueError(f"Incomplete run ({manifest['status']}): {directory}")
    rows = []
    for run_path in sorted(directory.glob("*-run.json")):
        config = json.loads(run_path.read_text(encoding="utf-8"))
        stem = run_path.name.removesuffix("-run.json")
        summary = json.loads((directory / f"{stem}.json").read_text(encoding="utf-8"))
        metrics = summary["metrics"]
        latency = metrics["http_req_duration"]["values"]
        app_error = metrics["application_errors"]["values"]["rate"]
        http_error = metrics["http_req_failed"]["values"]["rate"]
        if metrics["http_reqs"]["values"]["count"] < 1 or app_error or http_error:
            raise ValueError(f"Run has no valid requests or contains errors: {stem}")
        if metrics.get("dropped_iterations", {}).get("values", {}).get("count", 0):
            raise ValueError(f"Run has dropped iterations: {stem}")
        if metrics["checks"]["values"]["rate"] != 1:
            raise ValueError(f"Contract check failed: {stem}")
        resource = resources(directory / f"{stem}-resources.jsonl", config["containers"])
        row = {key: config[key] for key in ["target", "case", "vus", "repeat"]}
        row.update({"requests": metrics["http_reqs"]["values"]["count"],
                    "rps": metrics["http_reqs"]["values"]["rate"], "mean_ms": latency["avg"],
                    "p50_ms": latency["med"], "p95_ms": latency["p(95)"], "p99_ms": latency["p(99)"],
                    "http_error_rate": http_error, "application_error_rate": app_error})
        for role, values in resource.items():
            prefix = "app" if role == config["target"] else role
            row.update({f"{prefix}_{key}": value for key, value in values.items()})
        rows.append(row)
    expected = len(manifest["arguments"]["cases"]) * len(manifest["arguments"]["vus"]) * manifest["arguments"]["repeats"] * 2
    if len(rows) != expected:
        raise ValueError(f"Incomplete matrix: {len(rows)} of {expected} runs")
    return rows

def generate(directory, plot=False):
    rows = rows_for(directory)
    with (directory / "comparison.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    lines = ["# Measured results", "",
             "Metrics are reported per run. 100% CPU is approximately one logical core. Memory covers the whole container, as reported by Docker stats.",
             "PHP includes Nginx and all FPM processes. Warm-up is excluded. Percentiles are not combined across runs.", "",
             "| API | Scenario | VUs | Run | RPS | Mean ms | p50 ms | p95 ms | p99 ms | HTTP/application errors | Mean CPU % | Peak memory MiB |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        lines.append(f"| {r['target']} | {r['case']} | {r['vus']} | {r['repeat']} | {r['rps']:.2f} | {r['mean_ms']:.3f} | {r['p50_ms']:.3f} | {r['p95_ms']:.3f} | {r['p99_ms']:.3f} | {r['http_error_rate']:.3%}/{r['application_error_rate']:.3%} | {r['app_cpu_mean_percent']:.2f} | {r['app_memory_peak_mib']:.2f} |")
    lines += ["", "## Variation", "", "Median, minimum, and maximum RPS across repetitions; these are not confidence intervals.", "",
              "| API | Scenario | VUs | Repetitions | Median RPS | Minimum | Maximum |", "|---|---|---:|---:|---:|---:|---:|"]
    groups = defaultdict(list)
    for row in rows:
        groups[(row["target"], row["case"], row["vus"])].append(row["rps"])
    for (target, case, vus), values in sorted(groups.items()):
        lines.append(f"| {target} | {case} | {vus} | {len(values)} | {statistics.median(values):.2f} | {min(values):.2f} | {max(values):.2f} |")
    lines += ["", "PostgreSQL and k6 CPU and memory are included in the CSV. Check for generator or database saturation before attributing differences to the framework.",
              "This report does not automatically decide which technology is better. See docs/METHODOLOGY.md.", ""]
    (directory / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")
    if plot:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        cases = sorted({row["case"] for row in rows})
        fig, axes = plt.subplots(len(cases), 1, figsize=(8, 3.5 * len(cases)), squeeze=False)
        for ax, case in zip(axes.flat, cases):
            for target in ["php", "rust"]:
                vus = sorted({row["vus"] for row in rows if row["case"] == case})
                values = [groups[(target, case, count)] for count in vus]
                medians = [statistics.median(value) for value in values]
                ax.errorbar(vus, medians, yerr=[[m-min(v) for m, v in zip(medians, values)],
                            [max(v)-m for m, v in zip(medians, values)]], marker="o", capsize=4, label=target)
            ax.set(title=case, xlabel="Virtual users", ylabel="Requests per second")
            ax.legend()
            ax.grid(alpha=0.25)
        fig.tight_layout()
        fig.savefig(directory / "rps.png", dpi=180)
        plt.close(fig)
    print(f"Report and CSV written to {directory}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--plot", action="store_true", help="Requires matplotlib; plots measured data only.")
    args = parser.parse_args()
    directory = args.directory
    if directory is None:
        candidates = sorted(path.parent for path in (ROOT / "benchmarks/results").glob("*/manifest.json"))
        if not candidates:
            parser.exit(1, "No benchmark results found. Run the benchmark first.\n")
        directory = candidates[-1]
    generate(directory, args.plot)
