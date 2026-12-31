"""Shared helpers for the ticket-shop probes. Only talks to a local database."""
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

LAB = os.environ["CHAOS_LAB"]
BUILD = os.environ.get("SHOP_BUILD", "mvn -q -B -DskipTests package")
RUN = os.environ.get("SHOP_RUN", "java -jar target/ticket-shop.jar")
PSQL_URL = "postgresql://tickets:tickets@localhost:5432/tickets"


def sql(statement):
    done = subprocess.run(["psql", PSQL_URL, "-qAtX", "-v", "ON_ERROR_STOP=1", "-c", statement],
                          text=True, capture_output=True, check=True)
    return done.stdout.strip()


class Shop:
    def __enter__(self):
        sql("DROP TABLE IF EXISTS bookings, events")
        subprocess.run(BUILD, shell=True, cwd=LAB, check=True)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        env = dict(os.environ, PORT=str(self.port))
        env.pop("DB_URL", None)  # always the local default
        self.process = subprocess.Popen(RUN, shell=True, cwd=LAB, env=env, start_new_session=True)
        deadline = time.time() + 90
        while time.time() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError("the application stopped during startup")
            try:
                self.call("/events/0")
                return self
            except OSError:
                time.sleep(0.3)
        self.__exit__()
        raise RuntimeError("the application did not start in 90 s")

    def __exit__(self, *_):
        try:
            os.killpg(self.process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        self.process.wait()

    def call(self, path, body=None):
        """Return (status, text, seconds)."""
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data,
                                         {"Content-Type": "application/json"})
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(request, timeout=30) as reply:
                return reply.status, reply.read().decode(), time.perf_counter() - start
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode(), time.perf_counter() - start


def main(check):
    """Run a check that returns True when healthy. Exit 0 healthy, 1 symptom, 3 broken."""
    try:
        with Shop() as shop:
            healthy = check(shop)
    except Exception as error:  # a crash must never look like the symptom
        print(f"probe could not run: {error!r}", flush=True)
        sys.exit(3)
    sys.exit(0 if healthy else 1)
