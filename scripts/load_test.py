"""Send steady traffic to the API and report every failed request.

python scripts/load_test.py https://nqi.ziadco.com --seconds 180 --rate 20
"""

import argparse
import threading
import time
from collections import Counter

import requests

SESSION = {"region": "Cairo", "operator": "Operator A", "latency_ms": 60, "throughput": 40}


def user(url: str, end: float, pause: float, results: list) -> None:
    """One simulated user: predict, wait, predict again."""
    with requests.Session() as http:
        while time.time() < end:
            start = time.time()
            try:
                status = str(http.post(f"{url}/predict", json=SESSION, timeout=10).status_code)
            except requests.RequestException as error:
                status = type(error).__name__
            took = time.time() - start
            results.append((start, status, took))
            if status != "200":
                print(f"{time.strftime('%H:%M:%S')}  failed: {status}", flush=True)
            time.sleep(max(0, pause - took))


def main(url: str, seconds: int, rate: int) -> None:
    users, results = 20, []
    end = time.time() + seconds
    print(f"{time.strftime('%H:%M:%S')}  start: about {rate} requests per second for {seconds} s")
    threads = [
        threading.Thread(target=user, args=(url, end, users / rate, results)) for _ in range(users)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    times = sorted(took for _, _, took in results)
    failed = sum(status != "200" for _, status, _ in results)
    print(f"{time.strftime('%H:%M:%S')}  done")
    print(f"requests: {len(results)}, failed: {failed} ({failed / len(results):.2%})")
    print(f"answers:  {dict(Counter(status for _, status, _ in results))}")
    print(f"half faster than {times[len(times) // 2] * 1000:.0f} ms, ", end="")
    print(f"95% faster than {times[int(len(times) * 0.95)] * 1000:.0f} ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("--seconds", type=int, default=180)
    parser.add_argument("--rate", type=int, default=20)
    args = parser.parse_args()
    main(args.url.rstrip("/"), args.seconds, args.rate)
