"""Runs one method process where it can do no harm and learn nothing it was not sent.

With root and Linux namespaces (isolation "jail") the process gets:
  - its own mount namespace, with a new root that holds /usr read-only, the method files, the
    runner and an empty /tmp. The repository, the hub and the sealed directory do not exist in it;
  - its own network namespace with no interface, so there is no network;
  - its own PID and IPC namespaces, so it cannot see or signal any other process, and everything
    it started dies with it;
  - an unprivileged user, no capabilities, no way to gain any, and limits on CPU time, memory,
    processes and bytes written.
Without root the process runs with the limits only (isolation "none"): that is for running the
tests on a laptop, and the sealed tier refuses it.

The evaluator talks to the process over two pipes with a deadline on every read and write."""
from __future__ import annotations

import json
import os
import pwd
import resource
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

USER, FALLBACK_UID = "swarm-sandbox", 61234
MAX_MESSAGE = 32 * 2**20       # bytes in one reply
RUNNER = Path(__file__).with_name("runner.py")

# $1 the stage folder (ws/ holds the files, root/ is the mount point), $2 the user id, $3 the group id, $4 the python to run
JAIL = r"""
set -e
R="$1/root"
mount -t tmpfs -o size=64m,mode=755 tmpfs "$R"
mkdir "$R/usr" "$R/ws" "$R/tmp" "$R/dev" "$R/etc"
mount --rbind /usr "$R/usr"
mount -o remount,bind,ro "$R/usr"
for d in bin sbin lib lib64; do
  if [ -L "/$d" ]; then ln -s "$(readlink "/$d")" "$R/$d"; fi
done
cp /etc/ld.so.cache "$R/etc/" 2>/dev/null || true
for d in null urandom; do : > "$R/dev/$d"; mount --bind "/dev/$d" "$R/dev/$d"; done
cp -r "$1/ws/." "$R/ws/"
chmod -R a+rX "$R/ws"
chmod 1777 "$R/tmp"
cd "$R"
exec chroot "$R" setpriv --reuid "$2" --regid "$3" --clear-groups --no-new-privs --bounding-set=-all --inh-caps=-all \
  env -i PATH=/usr/local/bin:/usr/bin HOME=/tmp OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONHASHSEED=0 "$4" -s -B /ws/runner.py
"""


class Failed(Exception):
    """The method process broke the protocol, ran out of time or died."""


def ids(create: bool = False) -> tuple[int, int]:
    """The unprivileged user and group methods run as: `swarm-sandbox`, made with useradd if asked
    and possible, else a fixed numeric id that belongs to nobody."""
    try:
        pw = pwd.getpwnam(USER)
        return pw.pw_uid, pw.pw_gid
    except KeyError:
        if create and os.geteuid() == 0 and shutil.which("useradd"):
            subprocess.run(["useradd", "--system", "--no-create-home", "--shell", "/usr/sbin/nologin", USER], capture_output=True)
            return ids()
        return FALLBACK_UID, FALLBACK_UID


def isolation() -> str:
    """"jail" if this machine can build one (root, the tools, python under /usr), else "none"."""
    ok = (sys.platform == "linux" and os.geteuid() == 0 and all(shutil.which(t) for t in ("unshare", "setpriv", "chroot", "mount"))
          and os.path.realpath(sys.executable).startswith("/usr/") and os.path.islink("/lib"))
    if ok and not hasattr(isolation, "works"):
        isolation.works = subprocess.run(["unshare", "--net", "--mount", "--pid", "--ipc", "--uts", "--fork", "true"], capture_output=True).returncode == 0
    return "jail" if ok and isolation.works else "none"


class Process:
    """One method process. files: {relative path: bytes}, the candidate's method files."""

    def __init__(self, files: dict[str, bytes], seconds: float, level: str | None = None):
        self.level = level or isolation()
        self.dir = Path(tempfile.mkdtemp(prefix="swarm-run-"))
        (self.dir / "root").mkdir()
        for path, body in {**files, "runner.py": RUNNER.read_bytes()}.items():
            f = self.dir / "ws" / path
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(body)
        if self.level == "jail":
            cmd = ["unshare", "--net", "--mount", "--pid", "--ipc", "--uts", "--fork", "--propagation", "private",
                   "sh", "-c", JAIL, "jail", str(self.dir), *map(str, ids()), os.path.realpath(sys.executable)]
        else:
            cmd = [sys.executable, "-s", "-B", str(self.dir / "ws" / "runner.py")]

        def limits():
            for what, n in ((resource.RLIMIT_CPU, int(seconds) + 5), (resource.RLIMIT_AS, 4 * 2**30), (resource.RLIMIT_NPROC, 256),
                            (resource.RLIMIT_FSIZE, 2**20), (resource.RLIMIT_CORE, 0)):
                resource.setrlimit(what, (n, n))
        self.err = open(self.dir / "stderr", "w+b")
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err, preexec_fn=limits, start_new_session=True,
                                  cwd=self.dir / "ws", env={"PATH": "/usr/local/bin:/usr/bin:/usr/sbin:/bin:/sbin", "PYTHONHASHSEED": "0", "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"})
        self.deadline = time.monotonic() + seconds
        self.buf = b""
        os.set_blocking(self.p.stdin.fileno(), False)

    def _wait(self, fd: int, write: bool) -> None:
        left = self.deadline - time.monotonic()
        if left <= 0 or not any(select.select([] if write else [fd], [fd] if write else [], [], left)[:2]):
            raise Failed("the method ran out of time")

    def send(self, msg: dict) -> None:
        data, fd = json.dumps(msg).encode() + b"\n", self.p.stdin.fileno()
        while data:
            self._wait(fd, True)
            try:
                data = data[os.write(fd, data):]
            except BlockingIOError:
                pass
            except BrokenPipeError:
                raise Failed("the method process died") from None

    def recv(self):
        fd = self.p.stdout.fileno()
        while b"\n" not in self.buf:
            self._wait(fd, False)
            chunk = os.read(fd, 2**20)
            if not chunk:
                raise Failed("the method process died")
            self.buf += chunk
            if len(self.buf) > MAX_MESSAGE:
                raise Failed("the method sent too much")
        line, _, self.buf = self.buf.partition(b"\n")
        try:
            return json.loads(line)
        except ValueError:
            raise Failed("the method's reply was not JSON") from None

    def stderr(self, n: int = 2000) -> str:
        self.err.seek(0)
        return self.err.read().decode(errors="replace")[-n:]

    def close(self) -> None:
        """Kill the process and everything it started, and remove its files. In a jail the method is
        the child of `unshare` and the first process of its PID namespace: killing it kills the
        namespace, and `unshare` then reaps it and exits by itself."""
        give_up = time.monotonic() + 5
        while self.p.poll() is None:
            try:
                kids = [int(k) for k in Path(f"/proc/{self.p.pid}/task/{self.p.pid}/children").read_text().split()]
            except OSError:
                kids = []
            for pid in kids if self.level == "jail" else [self.p.pid]:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            if time.monotonic() > give_up:
                self.p.kill()
            time.sleep(0.002)
        for f in (self.p.stdin, self.p.stdout, self.err):
            f.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()
