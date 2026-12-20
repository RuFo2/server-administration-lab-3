#!/usr/bin/env python3
import argparse
import json
import signal
import subprocess
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread


class MetricsServer(ThreadingHTTPServer):
    snapshot = None


class MetricsHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/metrics":
            self.send_error(404)
            return

        snapshot = self.server.snapshot
        if snapshot is None or time.monotonic() - snapshot[0] > 5:
            self.send_error(503, "No recent sample from bpftrace")
            return

        _, forks, execs = snapshot
        metrics = (
            "# HELP ebpf_sched_forks_total Tasks created since the tracer started.\n"
            "# TYPE ebpf_sched_forks_total counter\n"
            f"ebpf_sched_forks_total {forks}\n"
            "# HELP ebpf_sched_execs_total Successful exec events since the tracer started.\n"
            "# TYPE ebpf_sched_execs_total counter\n"
            f"ebpf_sched_execs_total {execs}\n"
        ).encode("ascii")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
        self.send_header("Content-Length", str(len(metrics)))
        self.end_headers()
        self.wfile.write(metrics)

    def log_message(self, format, *args):
        # Prometheus scrapes every two seconds.
        pass


def stop(signum, frame):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description="Export Linux scheduler eBPF counters")
    parser.add_argument("--listen", default="127.0.0.1", help="IPv4 bind address")
    parser.add_argument("--port", type=int, default=9435, help="HTTP port")
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, stop)

    program = Path(__file__).with_name("processes.bt")
    command = ["bpftrace", "-q", "-B", "line", "-f", "json", str(program)]
    with MetricsServer((args.listen, args.port), MetricsHandler) as server:
        tracer = subprocess.Popen(command, stdout=subprocess.PIPE, text=True)
        try:
            Thread(target=server.serve_forever, daemon=True).start()
            print(f"Serving metrics on http://{args.listen}:{args.port}/metrics", flush=True)
            events = {}
            for line in tracer.stdout:
                if not line.strip():
                    continue
                message = json.loads(line)
                if message["type"] == "map":
                    events = message["data"]["@events"]
                elif message["type"] == "printf" and message["data"] == "tick\n":
                    # bpftrace omits the map record until the first event.
                    server.snapshot = (
                        time.monotonic(),
                        events.get("fork", 0),
                        events.get("exec", 0),
                    )
            raise SystemExit(f"bpftrace exited with status {tracer.wait()}")
        except KeyboardInterrupt:
            pass
        finally:
            tracer.terminate()
            try:
                tracer.wait(timeout=5)
            except subprocess.TimeoutExpired:
                tracer.kill()
                tracer.wait()
            tracer.stdout.close()


if __name__ == "__main__":
    main()
