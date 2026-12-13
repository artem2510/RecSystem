"""Навантажувальне тестування API: сценарії Load, Stress і Spike (NFR-01, NFR-02).

Модель навантаження закрита: кожен віртуальний користувач (VU) по черзі виконує запити
з паузою 0.5–1.5 с між ними. Частки запитів: 50 % підбірка з наміром, 20 % каталог,
15 % сторінка фільму, 10 % оцінка, 5 % аналітика профілю. Сервер запускається окремим
процесом на тимчасовій копії БД, його CPU та пам'ять вимірює psutil.

    python -m tests.load.run             # повний прогін (~6 хв) → data/artifacts/load_test.json
    python -m tests.load.run --quick     # перевірка працездатності (~40 с), без запису результату
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import random
import subprocess
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import httpx
import numpy as np
import psutil

BACKEND = Path(__file__).resolve().parents[2]
OUTPUT = BACKEND / "data" / "artifacts" / "load_test.json"
PORT = 8101
API = f"http://127.0.0.1:{PORT}/api/v1"
CONTEXTS = ("uplifting", "relax", "thrill", "inspire", "romance", "catharsis", "escape", "think")
MIX = (("recommendations", 0.50), ("catalog", 0.20), ("movie", 0.15), ("rating", 0.10), ("analytics", 0.05))

# Сценарій — послідовність етапів (секунди, кількість VU наприкінці етапу)
SCENARIOS = {
    "load": ("Load: очікуване навантаження", [(10, 20), (50, 20)]),
    "stress": ("Stress: поступове зростання", [(25, 25), (25, 50), (25, 100), (25, 150), (25, 200)]),
    "spike": ("Spike: різкий сплеск", [(15, 10), (2, 150), (25, 150), (2, 10), (20, 10)]),
}
QUICK = {"load": ("Load", [(3, 5), (7, 5)])}


@dataclass
class Sample:
    at: float
    name: str
    ms: float
    ok: bool


@dataclass
class Run:
    samples: list[Sample] = field(default_factory=list)
    errors: Counter = field(default_factory=Counter)
    usage: list[tuple[float, int, float, float]] = field(default_factory=list)  # час, VU, CPU %, RAM МБ


def target_vus(stages: list[tuple[int, int]], t: float) -> int:
    start = 0
    for seconds, vus in stages:
        if t < seconds:
            return round(start + (vus - start) * t / seconds)
        t, start = t - seconds, vus
    return 0


async def virtual_user(http: httpx.AsyncClient, token: str, movie_ids: list[int], run: Run, t0: float,
                       stop: asyncio.Event, rng: random.Random) -> None:
    http_headers = {"Authorization": f"Bearer {token}"}
    names, shares = zip(*MIX)
    while not stop.is_set():
        name = rng.choices(names, shares)[0]
        movie = rng.choice(movie_ids)
        request = {
            "recommendations": ("GET", f"/recommendations?limit=12&context={rng.choice(CONTEXTS)}", None),
            "catalog": ("GET", f"/movies?page={rng.randint(1, 20)}", None),
            "movie": ("GET", f"/movies/{movie}", None),
            "rating": ("POST", "/ratings", {"movie_id": movie, "rating_value": rng.randint(2, 10) / 2}),
            "analytics": ("GET", "/me/analytics", None),
        }[name]
        start = time.perf_counter()
        try:
            r = await http.request(request[0], API + request[1], json=request[2], headers=http_headers)
            ok = r.status_code == 200
            if not ok:
                run.errors[f"{name}: HTTP {r.status_code}"] += 1
        except httpx.HTTPError as e:
            ok = False
            run.errors[f"{name}: {type(e).__name__}"] += 1
        now = time.perf_counter()
        run.samples.append(Sample(now - t0, name, (now - start) * 1000, ok))
        try:
            await asyncio.wait_for(stop.wait(), rng.uniform(0.5, 1.5))
        except asyncio.TimeoutError:
            pass


async def run_scenario(stages, tokens: list[str], movie_ids: list[int], server: psutil.Process) -> Run:
    run, total = Run(), sum(s for s, _ in stages)
    limits = httpx.Limits(max_connections=400, max_keepalive_connections=400)
    async with httpx.AsyncClient(timeout=30, limits=limits) as http:
        users: list[tuple[asyncio.Task, asyncio.Event]] = []
        t0 = time.perf_counter()
        server.cpu_percent()
        while (t := time.perf_counter() - t0) < total:
            want = max(target_vus(stages, t), 1)
            while len(users) < want:
                stop, i = asyncio.Event(), len(users)
                task = asyncio.create_task(virtual_user(http, tokens[i % len(tokens)], movie_ids, run, t0, stop,
                                                        random.Random(i)))
                users.append((task, stop))
            while len(users) > want:
                users.pop()[1].set()
            await asyncio.sleep(0.5)
            run.usage.append((t, len(users), server.cpu_percent(), server.memory_info().rss / 2**20))
        for _, stop in users:
            stop.set()
        await asyncio.gather(*(task for task, _ in users))
    return run


def percentiles(ms: list[float]) -> dict:
    return {k: round(float(np.percentile(ms, q)), 1) for k, q in (("p50", 50), ("p95", 95), ("p99", 99), ("max", 100))}


def summarize(label: str, stages, run: Run) -> dict:
    total = sum(s for s, _ in stages)
    by_name, timeline = defaultdict(list), []
    for s in run.samples:
        by_name[s.name].append(s.ms)
    for left in range(0, total, 5):
        chunk = [s for s in run.samples if left <= s.at < left + 5]
        usage = [u for u in run.usage if left <= u[0] < left + 5]
        if chunk and usage:
            timeline.append({"t": left, "vus": max(u[1] for u in usage), "rps": round(len(chunk) / 5, 1),
                             "p95": percentiles([s.ms for s in chunk])["p95"],
                             "cpu": round(float(np.mean([u[2] for u in usage])), 1)})
    failed = sum(not s.ok for s in run.samples)
    return {"label": label, "stages": stages, "duration_s": total, "max_vus": max(u[1] for u in run.usage),
            "requests": len(run.samples), "rps": round(len(run.samples) / max(s.at for s in run.samples), 1),
            "peak_rps": max(p["rps"] for p in timeline), "error_rate": failed / len(run.samples),
            "errors": dict(run.errors), "latency_ms": percentiles([s.ms for s in run.samples]),
            "endpoints": {n: {"requests": len(v), **percentiles(v)} for n, v in by_name.items()},
            "cpu_percent": {"mean": round(float(np.mean([u[2] for u in run.usage])), 1),
                            "max": round(max(u[2] for u in run.usage), 1)},
            "memory_mb": {"start": round(run.usage[0][3]), "max": round(max(u[3] for u in run.usage))},
            "timeline": timeline}


def server_process(popen: subprocess.Popen) -> psutil.Process:
    """На Windows python з venv — лише запускач: справжній сервер є його дочірнім процесом."""
    root = psutil.Process(popen.pid)
    return max([root, *root.children(recursive=True)], key=lambda p: p.memory_info().rss)


def prepare(n_users: int) -> tuple[list[str], list[int]]:
    """Реєструє користувачів з різною кількістю оцінок (0…30) і повертає їхні токени."""
    rng = random.Random(7)
    with httpx.Client(timeout=60) as http:
        movies = [m["id"] for p in range(1, 4) for m in
                  http.get(f"{API}/movies", params={"size": 100, "page": p}).json()["items"]]
        tokens = []
        for i in range(n_users):
            r = http.post(f"{API}/auth/register", json={"email": f"load{i}@example.com", "password": "load-password",
                                                        "display_name": f"VU {i}"})
            r.raise_for_status()
            tokens.append(r.json()["access_token"])
            for m in rng.sample(movies, i % 31):
                http.post(f"{API}/ratings", json={"movie_id": m, "rating_value": rng.randint(4, 10) / 2},
                          headers={"Authorization": f"Bearer {tokens[-1]}"})
    return tokens, movies


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    env = {**os.environ, "RETRAIN_EVERY_N_RATINGS": "1000000" if args.quick else "200"}
    popen = subprocess.Popen([sys.executable, "-m", "tests.isolated_server", "--port", str(PORT)], cwd=BACKEND, env=env)
    try:
        for _ in range(120):
            try:
                if httpx.get(f"http://127.0.0.1:{PORT}/health", timeout=2).json()["status"] == "ok":
                    break
            except httpx.HTTPError:
                time.sleep(1)
        else:
            raise SystemExit("Сервер не запустився")
        tokens, movies = prepare(10 if args.quick else 60)
        server = server_process(popen)
        result = {"generated_at": datetime.now().isoformat(timespec="seconds"),
                  "environment": {"cpu": platform.processor(), "logical_cores": psutil.cpu_count(),
                                  "ram_gb": round(psutil.virtual_memory().total / 2**30, 1),
                                  "os": platform.platform(), "python": platform.python_version(),
                                  "server": "uvicorn, 1 процес, SQLite, SBERT вимкнено",
                                  "note": "генератор навантаження працює на тому самому комп'ютері"},
                  "mix": dict(MIX), "scenarios": {}}
        for key, (label, stages) in (QUICK if args.quick else SCENARIOS).items():
            s = summarize(label, stages, asyncio.run(run_scenario(stages, tokens, movies, server)))
            result["scenarios"][key] = s
            print(f"{label:34s} VU≤{s['max_vus']:3d}  {s['requests']:6d} запитів  {s['rps']:6.1f} RPS  "
                  f"p95={s['latency_ms']['p95']} мс  p99={s['latency_ms']['p99']} мс  помилок {s['error_rate']:.2%}  "
                  f"CPU {s['cpu_percent']['mean']}%  RAM {s['memory_mb']['max']} МБ  {s['errors'] or ''}")
            time.sleep(0 if args.quick else 5)
        if not args.quick:
            OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"→ {OUTPUT}")
    finally:
        for child in psutil.Process(popen.pid).children(recursive=True):
            child.terminate()
        popen.terminate()
        popen.wait(15)


if __name__ == "__main__":
    main()
