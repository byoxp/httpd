#!/usr/bin/env python3
import argparse
import concurrent.futures
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BINARY_PATH = ROOT_DIR / "build" / "byohttp"
RESULT_PATH = ROOT_DIR / "result.json"
PROJECT = "build-your-own-http-server"
GRADER_VERSION = "2.0"


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class ServerProcess:
    def __init__(self, port: int, docroot: str | None = None):
        self.port = port
        self.docroot = docroot
        self.proc = None

    def __enter__(self):
        cmd = [str(BINARY_PATH), str(self.port)]
        if self.docroot is not None:
            cmd.append(self.docroot)
        self.proc = subprocess.Popen(
            cmd,
            cwd=str(ROOT_DIR),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                stderr = self.proc.stderr.read().decode("utf-8", errors="replace").strip()
                raise RuntimeError(
                    f"Server exited early with code {self.proc.returncode}: {stderr}"
                )
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=0.1):
                    return self
            except OSError:
                time.sleep(0.05)
        raise RuntimeError(f"Server did not listen on port {self.port} within 2.0s")

    def __exit__(self, exc_type, exc, tb):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()


def read_http_response(sock: socket.socket, assume_keepalive: bool = False):
    buf = bytearray()
    while b"\r\n\r\n" not in buf:
        chunk = sock.recv(4096)
        if not chunk:
            raise EOFError("Connection closed before HTTP headers were complete")
        buf.extend(chunk)

    header_end = buf.index(b"\r\n\r\n")
    raw_headers = bytes(buf[:header_end]).decode("latin-1")
    rest = bytearray(buf[header_end + 4 :])

    lines = raw_headers.split("\r\n")
    status_line = lines[0]
    parts = status_line.split(" ", 2)
    if len(parts) < 2 or not parts[0].startswith("HTTP/"):
        raise ValueError(f"Invalid status line: {status_line!r}")
    status_code = int(parts[1])

    headers = {}
    for line in lines[1:]:
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        headers[k.strip().lower()] = v.strip()

    if "content-length" in headers:
        content_length = int(headers["content-length"])
        while len(rest) < content_length:
            chunk = sock.recv(4096)
            if not chunk:
                raise EOFError(
                    f"Connection closed early: expected {content_length} bytes, got {len(rest)}"
                )
            rest.extend(chunk)
        body = bytes(rest[:content_length])
    elif assume_keepalive:
        raise ValueError("Missing Content-Length header on keep-alive response")
    else:
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            rest.extend(chunk)
        body = bytes(rest)

    return status_code, headers, body


def send_raw_request(port: int, raw: bytes, timeout: float = 2.0):
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall(raw)
        return read_http_response(sock)


def elapsed(start: float) -> float:
    return round(time.monotonic() - start, 3)


def make_test_result(name: str, passed: bool, message: str, expected: str = "", actual: str = ""):
    # v2: status + reason (None on pass) + expected/actual (None when absent).
    # duration_seconds is added by run_case.
    return {
        "name": name,
        "status": "pass" if passed else "fail",
        "reason": None if passed else message,
        "expected": expected or None,
        "actual": actual or None,
    }


def run_case(name: str, fn):
    start = time.monotonic()
    try:
        res = fn(name)
    except Exception as e:
        res = make_test_result(name, False, str(e), actual=type(e).__name__)
    res["duration_seconds"] = elapsed(start)
    return res


def grade_stage_1():
    tests = []

    def test_basic_get(name):
        port = find_free_port()
        with ServerProcess(port):
            status, headers, body = send_raw_request(
                port, b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n"
            )
            if status != 200:
                return make_test_result(name, False, "Unexpected status", "200", str(status))
            if body != b"Hello, World!":
                return make_test_result(
                    name, False, "Unexpected body", "b'Hello, World!'", repr(body)
                )
            if headers.get("content-length") != "13":
                return make_test_result(
                    name,
                    False,
                    "Missing or wrong Content-Length",
                    "13",
                    str(headers.get("content-length")),
                )
            return make_test_result(name, True, "ok")

    def test_multiple_sequential_requests(name):
        port = find_free_port()
        with ServerProcess(port):
            for i in range(3):
                status, _, body = send_raw_request(
                    port, b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n"
                )
                if status != 200 or body != b"Hello, World!":
                    return make_test_result(
                        name,
                        False,
                        f"Failed on request #{i + 1}",
                        "200 Hello, World!",
                        f"{status} {body!r}",
                    )
            return make_test_result(name, True, "ok")

    def test_empty_disconnect_resilience(name):
        port = find_free_port()
        with ServerProcess(port):
            with socket.create_connection(("127.0.0.1", port), timeout=1.0):
                pass
            time.sleep(0.05)
            status, _, body = send_raw_request(
                port, b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n"
            )
            if status != 200 or body != b"Hello, World!":
                return make_test_result(
                    name,
                    False,
                    "Server failed after empty disconnect",
                    "200 Hello, World!",
                    f"{status} {body!r}",
                )
            return make_test_result(name, True, "ok")

    tests.append(run_case("basic_get_root", test_basic_get))
    tests.append(run_case("multiple_sequential_requests", test_multiple_sequential_requests))
    tests.append(run_case("empty_disconnect_resilience", test_empty_disconnect_resilience))
    return {
        "id": "01-tcp-listen",
        "name": "Stage 1: TCP ソケットの待ち受けと最小レスポンス",
        "passed": all(t["status"] == "pass" for t in tests),
        "tests": tests,
    }


def grade_stage_2():
    tests = []

    def test_routes(name):
        port = find_free_port()
        with ServerProcess(port):
            cases = [
                (b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n", 200, b"Hello, World!"),
                (b"GET /health HTTP/1.1\r\nHost: localhost\r\n\r\n", 200, b"ok"),
                (b"GET /echo/byohttp HTTP/1.1\r\nHost: localhost\r\n\r\n", 200, b"byohttp"),
            ]
            for req, exp_status, exp_body in cases:
                status, headers, body = send_raw_request(port, req)
                if status != exp_status or body != exp_body:
                    return make_test_result(
                        name,
                        False,
                        f"Route mismatch for {req.splitlines()[0]!r}",
                        f"{exp_status} {exp_body!r}",
                        f"{status} {body!r}",
                    )
                if headers.get("content-length") != str(len(exp_body)):
                    return make_test_result(
                        name,
                        False,
                        "Content-Length mismatch",
                        str(len(exp_body)),
                        str(headers.get("content-length")),
                    )
            return make_test_result(name, True, "ok")

    def test_not_found(name):
        port = find_free_port()
        with ServerProcess(port):
            status, _, _ = send_raw_request(
                port, b"GET /does-not-exist HTTP/1.1\r\nHost: localhost\r\n\r\n"
            )
            if status != 404:
                return make_test_result(name, False, "Expected 404", "404", str(status))
            return make_test_result(name, True, "ok")

    def test_method_not_allowed(name):
        port = find_free_port()
        with ServerProcess(port):
            status, _, _ = send_raw_request(
                port, b"DELETE /health HTTP/1.1\r\nHost: localhost\r\n\r\n"
            )
            if status != 405:
                return make_test_result(name, False, "Expected 405 for DELETE", "405", str(status))
            return make_test_result(name, True, "ok")

    def test_bad_request(name):
        port = find_free_port()
        with ServerProcess(port):
            bad_reqs = [
                b"INVALID_LINE\r\n\r\n",
                b"GET relative/path HTTP/1.1\r\n\r\n",
                b"GET / HTTP/2.0\r\n\r\n",
            ]
            for req in bad_reqs:
                status, _, _ = send_raw_request(port, req)
                if status != 400:
                    return make_test_result(
                        name,
                        False,
                        f"Expected 400 for {req.splitlines()[0]!r}",
                        "400",
                        str(status),
                    )
            return make_test_result(name, True, "ok")

    tests.append(run_case("routing_endpoints", test_routes))
    tests.append(run_case("not_found_404", test_not_found))
    tests.append(run_case("method_not_allowed_405", test_method_not_allowed))
    tests.append(run_case("bad_request_400", test_bad_request))
    return {
        "id": "02-request-routing",
        "name": "Stage 2: リクエスト行のパースとルーティング",
        "passed": all(t["status"] == "pass" for t in tests),
        "tests": tests,
    }


def grade_stage_3():
    tests = []

    def test_static_files_and_content_types(name):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "index.html").write_bytes(b"<h1>Home</h1>")
            (root / "hello.txt").write_bytes(b"hello text")
            (root / "sub").mkdir()
            (root / "sub" / "data.json").write_bytes(b'{"ok":true}')
            (root / "style.css").write_bytes(b"body{}")

            port = find_free_port()
            with ServerProcess(port, tmpdir):
                cases = [
                    ("/", b"<h1>Home</h1>", "text/html"),
                    ("/hello.txt", b"hello text", "text/plain"),
                    ("/sub/data.json", b'{"ok":true}', "application/json"),
                    ("/style.css", b"body{}", "text/css"),
                ]
                for path, exp_body, exp_ct in cases:
                    status, headers, body = send_raw_request(
                        port, f"GET {path} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode("ascii")
                    )
                    if status != 200 or body != exp_body:
                        return make_test_result(
                            name,
                            False,
                            f"Failed serving {path}",
                            f"200 {exp_body!r}",
                            f"{status} {body!r}",
                        )
                    ct = headers.get("content-type", "")
                    if not ct.startswith(exp_ct):
                        return make_test_result(
                            name, False, f"Wrong Content-Type for {path}", exp_ct, ct
                        )
            return make_test_result(name, True, "ok")

    def test_binary_and_large_file(name):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            payload = (b"\x89PNG\r\n\x1a\n\x00\x01\x02\x03" * 4000)
            (root / "img.png").write_bytes(payload)
            port = find_free_port()
            with ServerProcess(port, tmpdir):
                status, headers, body = send_raw_request(
                    port, b"GET /img.png HTTP/1.1\r\nHost: localhost\r\n\r\n", timeout=3.0
                )
                if status != 200:
                    return make_test_result(name, False, "Expected 200", "200", str(status))
                if body != payload:
                    return make_test_result(
                        name,
                        False,
                        "Binary payload mismatch",
                        f"{len(payload)} bytes",
                        f"{len(body)} bytes",
                    )
                if not headers.get("content-type", "").startswith("image/png"):
                    return make_test_result(
                        name,
                        False,
                        "Wrong Content-Type for .png",
                        "image/png",
                        headers.get("content-type", ""),
                    )
            return make_test_result(name, True, "ok")

    def test_directory_traversal_blocked(name):
        with tempfile.TemporaryDirectory() as tmpdir:
            parent_secret = Path(tmpdir).parent / "byohttp_secret_test.txt"
            parent_secret.write_text("secret", encoding="utf-8")
            try:
                port = find_free_port()
                with ServerProcess(port, tmpdir):
                    for path in ["/../byohttp_secret_test.txt", "/sub/../../etc/passwd"]:
                        status, _, body = send_raw_request(
                            port,
                            f"GET {path} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode("ascii"),
                        )
                        if status != 403:
                            return make_test_result(
                                name,
                                False,
                                f"Traversal not blocked for {path}",
                                "403",
                                f"{status} ({body!r})",
                            )
                return make_test_result(name, True, "ok")
            finally:
                parent_secret.unlink(missing_ok=True)

    def test_missing_and_directory_404(name):
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "dir").mkdir()
            port = find_free_port()
            with ServerProcess(port, tmpdir):
                for path in ["/missing.txt", "/dir"]:
                    status, _, _ = send_raw_request(
                        port, f"GET {path} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode("ascii")
                    )
                    if status != 404:
                        return make_test_result(
                            name, False, f"Expected 404 for {path}", "404", str(status)
                        )
            return make_test_result(name, True, "ok")

    tests.append(run_case("static_files_content_type", test_static_files_and_content_types))
    tests.append(run_case("binary_and_large_file", test_binary_and_large_file))
    tests.append(run_case("directory_traversal_403", test_directory_traversal_blocked))
    tests.append(run_case("missing_and_directory_404", test_missing_and_directory_404))
    return {
        "id": "03-static-files",
        "name": "Stage 3: 静的ファイル配信と Content-Type",
        "passed": all(t["status"] == "pass" for t in tests),
        "tests": tests,
    }


def grade_stage_4():
    tests = []

    def test_post_echo_basic_and_case_insensitive(name):
        port = find_free_port()
        with ServerProcess(port):
            payload = b"hello\x00world\nline2"
            req = (
                f"POST /echo HTTP/1.1\r\nHost: localhost\r\ncontent-length: {len(payload)}\r\n\r\n".encode(
                    "ascii"
                )
                + payload
            )
            status, headers, body = send_raw_request(port, req)
            if status != 200 or body != payload:
                return make_test_result(
                    name, False, "POST /echo mismatch", f"200 {payload!r}", f"{status} {body!r}"
                )
            if headers.get("content-length") != str(len(payload)):
                return make_test_result(
                    name,
                    False,
                    "Content-Length mismatch",
                    str(len(payload)),
                    str(headers.get("content-length")),
                )
            return make_test_result(name, True, "ok")

    def test_post_echo_split_body(name):
        port = find_free_port()
        with ServerProcess(port):
            payload = b"split-body-payload-12345"
            with socket.create_connection(("127.0.0.1", port), timeout=2.0) as sock:
                sock.settimeout(2.0)
                sock.sendall(
                    f"POST /echo HTTP/1.1\r\nHost: localhost\r\nContent-Length: {len(payload)}\r\n\r\n".encode(
                        "ascii"
                    )
                )
                time.sleep(0.05)
                sock.sendall(payload[:10])
                time.sleep(0.05)
                sock.sendall(payload[10:])
                status, _, body = read_http_response(sock)
                if status != 200 or body != payload:
                    return make_test_result(
                        name,
                        False,
                        "Split body failed",
                        f"200 {payload!r}",
                        f"{status} {body!r}",
                    )
            return make_test_result(name, True, "ok")

    def test_post_echo_empty_body(name):
        port = find_free_port()
        with ServerProcess(port):
            status, headers, body = send_raw_request(
                port, b"POST /echo HTTP/1.1\r\nHost: localhost\r\nContent-Length: 0\r\n\r\n"
            )
            if status != 200 or body != b"" or headers.get("content-length") != "0":
                return make_test_result(
                    name, False, "Empty POST body failed", "200 len=0", f"{status} {body!r}"
                )
            return make_test_result(name, True, "ok")

    def test_post_errors(name):
        port = find_free_port()
        with ServerProcess(port):
            s1, _, _ = send_raw_request(
                port, b"POST /echo HTTP/1.1\r\nHost: localhost\r\n\r\n"
            )
            if s1 != 400:
                return make_test_result(
                    name, False, "Missing Content-Length should return 400", "400", str(s1)
                )
            s2, _, _ = send_raw_request(
                port, b"POST /echo HTTP/1.1\r\nHost: localhost\r\nContent-Length: abc\r\n\r\n"
            )
            if s2 != 400:
                return make_test_result(
                    name, False, "Invalid Content-Length should return 400", "400", str(s2)
                )
            s3, _, _ = send_raw_request(
                port, b"POST /unknown HTTP/1.1\r\nHost: localhost\r\nContent-Length: 2\r\n\r\nhi"
            )
            if s3 != 404:
                return make_test_result(
                    name, False, "POST /unknown should return 404", "404", str(s3)
                )
            return make_test_result(name, True, "ok")

    tests.append(run_case("post_echo_basic", test_post_echo_basic_and_case_insensitive))
    tests.append(run_case("post_echo_split_body", test_post_echo_split_body))
    tests.append(run_case("post_echo_empty_body", test_post_echo_empty_body))
    tests.append(run_case("post_echo_errors", test_post_errors))
    return {
        "id": "04-post-body",
        "name": "Stage 4: リクエストボディと POST /echo",
        "passed": all(t["status"] == "pass" for t in tests),
        "tests": tests,
    }


def grade_stage_5():
    tests = []

    def test_slow_client_nonblocking(name):
        port = find_free_port()
        with ServerProcess(port):
            slow = socket.create_connection(("127.0.0.1", port), timeout=2.0)
            try:
                slow.sendall(b"GET /health ")
                start = time.monotonic()
                status, _, body = send_raw_request(
                    port, b"GET /health HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n",
                    timeout=1.5,
                )
                elapsed = time.monotonic() - start
                if status != 200 or body != b"ok":
                    return make_test_result(
                        name,
                        False,
                        "Concurrent request failed while slow client was open",
                        "200 ok",
                        f"{status} {body!r}",
                    )
                if elapsed > 1.0:
                    return make_test_result(
                        name, False, "Concurrent request took too long", "< 1.0s", f"{elapsed:.2f}s"
                    )
            finally:
                slow.close()
            return make_test_result(name, True, "ok")

    def test_parallel_requests(name):
        port = find_free_port()
        with ServerProcess(port):
            def worker(idx: int):
                msg = f"worker-{idx}".encode("ascii")
                s, _, b = send_raw_request(
                    port,
                    f"POST /echo HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\nContent-Length: {len(msg)}\r\n\r\n".encode(
                        "ascii"
                    )
                    + msg,
                    timeout=2.0,
                )
                return s == 200 and b == msg

            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(worker, range(16)))
            if not all(results):
                return make_test_result(
                    name, False, "Some parallel requests failed", "16/16", f"{sum(results)}/16"
                )
            return make_test_result(name, True, "ok")

    def test_keepalive_and_close(name):
        port = find_free_port()
        with ServerProcess(port):
            with socket.create_connection(("127.0.0.1", port), timeout=2.0) as sock:
                sock.settimeout(2.0)
                sock.sendall(b"GET /health HTTP/1.1\r\nHost: localhost\r\n\r\n")
                s1, _, b1 = read_http_response(sock, assume_keepalive=True)
                if s1 != 200 or b1 != b"ok":
                    return make_test_result(
                        name, False, "First keep-alive request failed", "200 ok", f"{s1} {b1!r}"
                    )

                sock.sendall(
                    b"POST /echo HTTP/1.1\r\nHost: localhost\r\nContent-Length: 4\r\n\r\nping"
                )
                s2, _, b2 = read_http_response(sock, assume_keepalive=True)
                if s2 != 200 or b2 != b"ping":
                    return make_test_result(
                        name, False, "Second keep-alive request failed", "200 ping", f"{s2} {b2!r}"
                    )

                sock.sendall(
                    b"GET /echo/bye HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n"
                )
                s3, _, b3 = read_http_response(sock, assume_keepalive=True)
                if s3 != 200 or b3 != b"bye":
                    return make_test_result(
                        name, False, "Third request with Connection: close failed", "200 bye", f"{s3} {b3!r}"
                    )

                trailing = sock.recv(1024)
                if trailing != b"":
                    return make_test_result(
                        name,
                        False,
                        "Expected server to close connection after Connection: close",
                        "EOF",
                        repr(trailing),
                    )
            return make_test_result(name, True, "ok")

    tests.append(run_case("slow_client_nonblocking", test_slow_client_nonblocking))
    tests.append(run_case("parallel_requests", test_parallel_requests))
    tests.append(run_case("keepalive_and_close", test_keepalive_and_close))
    return {
        "id": "05-concurrency-keepalive",
        "name": "Stage 5: 並行処理と Keep-Alive 接続",
        "passed": all(t["status"] == "pass" for t in tests),
        "tests": tests,
    }


STAGE_RUNNERS = [
    ("01-tcp-listen", grade_stage_1),
    ("02-request-routing", grade_stage_2),
    ("03-static-files", grade_stage_3),
    ("04-post-body", grade_stage_4),
    ("05-concurrency-keepalive", grade_stage_5),
]

# Stage id -> (title, test names). Titles must match the grade_stage_* functions.
# Used to list every stage/test as build_error when the build fails.
STAGE_META = {
    "01-tcp-listen": (
        "Stage 1: TCP ソケットの待ち受けと最小レスポンス",
        ["basic_get_root", "multiple_sequential_requests", "empty_disconnect_resilience"],
    ),
    "02-request-routing": (
        "Stage 2: リクエスト行のパースとルーティング",
        ["routing_endpoints", "not_found_404", "method_not_allowed_405", "bad_request_400"],
    ),
    "03-static-files": (
        "Stage 3: 静的ファイル配信と Content-Type",
        [
            "static_files_content_type",
            "binary_and_large_file",
            "directory_traversal_403",
            "missing_and_directory_404",
        ],
    ),
    "04-post-body": (
        "Stage 4: リクエストボディと POST /echo",
        ["post_echo_basic", "post_echo_split_body", "post_echo_empty_body", "post_echo_errors"],
    ),
    "05-concurrency-keepalive": (
        "Stage 5: 並行処理と Keep-Alive 接続",
        ["slow_client_nonblocking", "parallel_requests", "keepalive_and_close"],
    ),
}


def to_v2_stage(raw_stage, duration_seconds: float):
    tests = raw_stage["tests"]
    passed = sum(1 for t in tests if t["status"] == "pass")
    return {
        "id": raw_stage["id"],
        "title": raw_stage["name"],
        "status": "pass" if passed == len(tests) else "fail",
        "passed": passed,
        "total": len(tests),
        "tests": tests,
        "duration_seconds": duration_seconds,
    }


def build_error_stage(stage_id: str):
    title, test_names = STAGE_META[stage_id]
    return {
        "id": stage_id,
        "title": title,
        "status": "build_error",
        "passed": 0,
        "total": len(test_names),
        "tests": [
            {
                "name": name,
                "status": "build_error",
                "reason": "build failed",
                "expected": None,
                "actual": None,
                "duration_seconds": 0,
            }
            for name in test_names
        ],
        "duration_seconds": 0,
    }


def run_build():
    start = time.monotonic()
    proc = subprocess.run(
        ["make", "build"],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
    )
    reason = None
    if proc.returncode != 0:
        reason = ((proc.stderr or proc.stdout).strip() or f"make build exited {proc.returncode}")[:1000]
    elif not BINARY_PATH.exists():
        reason = f"Binary not found at {BINARY_PATH}"
    return {
        "status": "error" if reason else "pass",
        "reason": reason,
        "duration_seconds": elapsed(start),
    }


def run_info():
    env = os.environ
    if env.get("GITHUB_ACTIONS") == "true":
        environment = "github-actions"
    elif env.get("CI") == "true":
        environment = "other-ci"
    else:
        environment = "local"
    commit = env.get("GITHUB_SHA")
    if not commit:
        try:
            proc = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=str(ROOT_DIR),
                capture_output=True,
                text=True,
                timeout=5,
            )
            if proc.returncode == 0:
                commit = proc.stdout.strip() or None
        except (OSError, subprocess.TimeoutExpired):
            commit = None
    return {
        "environment": environment,
        "commit": commit,
        "graded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "grader_version": GRADER_VERSION,
    }


def main():
    parser = argparse.ArgumentParser(description="Grade Build Your Own HTTP Server")
    parser.add_argument("--stage", help="Run only the specified stage id")
    args = parser.parse_args()

    start = time.monotonic()
    build_res = run_build()

    stage_ids = [sid for sid, _ in STAGE_RUNNERS]
    if args.stage:
        if args.stage not in stage_ids:
            print(f"Unknown stage id: {args.stage}", file=sys.stderr)
            sys.exit(2)
        stage_ids = [args.stage]
    runners = [(sid, fn) for sid, fn in STAGE_RUNNERS if sid in stage_ids]

    stages = []
    if build_res["status"] == "error":
        stages = [build_error_stage(sid) for sid in stage_ids]
    else:
        for _, fn in runners:
            stage_start = time.monotonic()
            stages.append(to_v2_stage(fn(), elapsed(stage_start)))

    passed = sum(s["passed"] for s in stages)
    total = sum(s["total"] for s in stages)
    if build_res["status"] == "error":
        status = "build_error"
    elif passed == total and total > 0:
        status = "pass"
    else:
        status = "fail"

    result = {
        "schema_version": 2,
        "project": PROJECT,
        "run": run_info(),
        "build": build_res,
        "summary": {"status": status, "passed": passed, "total": total},
        "stages": stages,
        "duration_seconds": elapsed(start),
    }

    RESULT_PATH.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if build_res["status"] == "error":
        print(f"[BUILD FAILED]\n{build_res['reason']}")
        sys.exit(1)

    for s in stages:
        mark = "PASS" if s["status"] == "pass" else "FAIL"
        print(f"[{mark}] {s['id']} - {s['title']}")
        for t in s["tests"]:
            tmark = "  ok  " if t["status"] == "pass" else "  FAIL"
            reason = f": {t['reason']}" if t["reason"] else ""
            print(f"  {tmark} {t['name']}{reason}")

    print(f"\nSummary: {passed}/{total} tests passed ({status}).")
    sys.exit(0 if status == "pass" else 1)


if __name__ == "__main__":
    main()
