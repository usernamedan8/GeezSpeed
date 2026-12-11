"""Sequential read/write benchmark engine.

Writes a temporary file in the target folder with O_DIRECT (bypassing the
page cache), then reads it back, alternating until stopped. Several threads
keep multiple large requests in flight so fast NVMe drives are not limited by
a single outstanding I/O.

On btrfs the test file is marked NOCOW before any data is written: that turns
off compression and checksumming for that one file so the numbers reflect the
drive, not zstd.
"""

from __future__ import annotations

import array
import collections
import errno
import fcntl
import mmap
import os
import shutil
import threading
import time
from dataclasses import dataclass, field

MiB = 1024 * 1024
MB = 1_000_000  # speeds are reported in decimal MB/s, like drive spec sheets

FS_IOC_GETFLAGS = 0x80086601
FS_IOC_SETFLAGS = 0x40086602
FS_NOCOMP_FL = 0x00000400
FS_NOCOW_FL = 0x00800000

IDLE, PREPARING, WRITING, READING, DONE, ERROR = (
    "idle", "preparing", "writing", "reading", "done", "error")


@dataclass
class Snapshot:
    phase: str = IDLE
    live_mbps: float = 0.0          # instantaneous speed of the current phase
    write_runs: list = field(default_factory=list)   # MB/s per finished write phase
    read_runs: list = field(default_factory=list)    # MB/s per finished read phase
    direct_io: bool = True
    nocow: bool = False
    error: str | None = None
    path: str = ""

    @staticmethod
    def _avg(v):
        return sum(v) / len(v) if v else 0.0

    @property
    def write_avg(self):
        return self._avg(self.write_runs)

    @property
    def read_avg(self):
        return self._avg(self.read_runs)

    @property
    def write_peak(self):
        return max(self.write_runs, default=0.0)

    @property
    def read_peak(self):
        return max(self.read_runs, default=0.0)


class SpeedTest:
    def __init__(self, directory: str, size_bytes: int, block_size: int = 8 * MiB,
                 threads: int = 4, phase_seconds: float = 5.0, cycles: int | None = None):
        self.directory = directory
        self.block = block_size
        self.size = max(block_size, size_bytes // block_size * block_size)
        self.threads = threads
        self.phase_seconds = phase_seconds
        self.cycles = cycles
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._snap = Snapshot()
        self._thread: threading.Thread | None = None

    # ---- public API -------------------------------------------------------
    def start(self):
        self._thread = threading.Thread(target=self._run, name="geezspeed", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def join(self, timeout=None):
        if self._thread:
            self._thread.join(timeout)

    @property
    def stopping(self):
        return self._stop.is_set()

    @property
    def running(self):
        return bool(self._thread and self._thread.is_alive())

    def snapshot(self) -> Snapshot:
        with self._lock:
            s = self._snap
            return Snapshot(s.phase, s.live_mbps, list(s.write_runs), list(s.read_runs),
                            s.direct_io, s.nocow, s.error, s.path)

    # ---- internals --------------------------------------------------------
    def _set(self, **kw):
        with self._lock:
            for k, v in kw.items():
                setattr(self._snap, k, v)

    def _run(self):
        path = os.path.join(self.directory, f".geezspeed-{os.getpid()}-{id(self):x}.tmp")
        self._set(phase=PREPARING, path=path)
        fd = -1
        try:
            free = shutil.disk_usage(self.directory).free
            if free < self.size + 256 * MiB:
                raise RuntimeError(f"Not enough free space: the test needs "
                                   f"{self.size / 1e9:.1f} GB, {free / 1e9:.1f} GB is free")
            fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
            self._set(nocow=self._try_nocow(fd))
            direct = self._try_direct(fd)
            self._set(direct_io=direct)
            try:
                os.posix_fallocate(fd, 0, self.size)
            except OSError as e:
                if e.errno == errno.ENOSPC:
                    raise
            first = True
            done_cycles = 0
            while not self._stop.is_set():
                self._set(phase=WRITING, live_mbps=0.0)
                w = self._phase(fd, "write", full_pass=first, direct=direct)
                first = False
                if w is None:
                    break
                with self._lock:
                    self._snap.write_runs.append(w)
                if self._stop.is_set():
                    break
                self._set(phase=READING, live_mbps=0.0)
                r = self._phase(fd, "read", full_pass=False, direct=direct)
                if r is None:
                    break
                with self._lock:
                    self._snap.read_runs.append(r)
                done_cycles += 1
                if self.cycles and done_cycles >= self.cycles:
                    break
            self._set(phase=DONE, live_mbps=0.0)
        except Exception as e:  # surfaced to the UI
            msg = e.strerror if isinstance(e, OSError) and e.strerror else str(e)
            self._set(phase=ERROR, error=msg, live_mbps=0.0)
        finally:
            if fd >= 0:
                os.close(fd)
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass

    @staticmethod
    def _try_nocow(fd) -> bool:
        try:
            flags = array.array("i", [0])
            fcntl.ioctl(fd, FS_IOC_GETFLAGS, flags, True)
            flags[0] |= FS_NOCOW_FL
            fcntl.ioctl(fd, FS_IOC_SETFLAGS, flags, True)
            return True
        except OSError:
            try:  # not btrfs-style NOCOW: at least ask for no compression
                flags = array.array("i", [0])
                fcntl.ioctl(fd, FS_IOC_GETFLAGS, flags, True)
                flags[0] |= FS_NOCOMP_FL
                fcntl.ioctl(fd, FS_IOC_SETFLAGS, flags, True)
            except OSError:
                pass
            return False

    @staticmethod
    def _try_direct(fd) -> bool:
        try:
            fl = fcntl.fcntl(fd, fcntl.F_GETFL)
            fcntl.fcntl(fd, fcntl.F_SETFL, fl | os.O_DIRECT)
            return True
        except OSError:
            return False

    def _phase(self, fd, kind: str, full_pass: bool, direct: bool):
        """Run one write or read phase. Returns average MB/s, or None if stopped
        before anything meaningful was measured."""
        nblocks = self.size // self.block
        lock = threading.Lock()
        state = {"next": 0, "bytes": 0}
        halt = threading.Event()
        errors: list[BaseException] = []

        if not direct and kind == "read":
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)

        wbuf = None
        if kind == "write":
            wbuf = mmap.mmap(-1, self.block)
            wbuf.write(os.urandom(self.block))  # incompressible, page-aligned

        def worker():
            buf = wbuf if kind == "write" else mmap.mmap(-1, self.block)
            try:
                while not halt.is_set() and not self._stop.is_set():
                    with lock:
                        i = state["next"]
                        state["next"] = i + 1
                    off = (i % nblocks) * self.block
                    if kind == "write":
                        n = os.pwrite(fd, buf, off)
                    else:
                        n = os.preadv(fd, [buf], off)
                    with lock:
                        state["bytes"] += n
            except BaseException as e:
                errors.append(e)
                halt.set()

        workers = [threading.Thread(target=worker, daemon=True) for _ in range(self.threads)]
        t0 = time.perf_counter()
        for t in workers:
            t.start()

        window = collections.deque([(t0, 0)])
        while True:
            time.sleep(0.05)
            now = time.perf_counter()
            with lock:
                b = state["bytes"]
            window.append((now, b))
            while len(window) > 2 and now - window[0][0] > 0.5:
                window.popleft()
            dt = now - window[0][0]
            if dt > 0:
                self._set(live_mbps=(b - window[0][1]) / dt / MB)
            elapsed = now - t0
            if errors or self._stop.is_set():
                break
            if elapsed >= self.phase_seconds and (not full_pass or b >= self.size):
                break
            if full_pass and elapsed >= self.phase_seconds * 12:
                break  # very slow device: don't hang forever on the first pass
        halt.set()
        for t in workers:
            t.join()
        if kind == "write" and not direct:
            os.fdatasync(fd)
        total = time.perf_counter() - t0

        if errors:
            e = errors[0]
            if isinstance(e, OSError) and e.errno == errno.EINVAL and direct:
                raise OSError(e.errno, "This filesystem rejected direct I/O for the test file")
            raise e
        with lock:
            b = state["bytes"]
        if self._stop.is_set() and total < 1.0:
            return None
        return b / total / MB if total > 0 else 0.0


def parse_size(text: str) -> int:
    t = text.strip().upper().removesuffix("B")
    mult = {"K": 1e3, "M": 1e6, "G": 1e9, "T": 1e12}
    if t and t[-1] in mult:
        return int(float(t[:-1]) * mult[t[-1]])
    return int(t)


def cli(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="GeezSpeed command-line disk test")
    ap.add_argument("folder", help="folder on the drive to test")
    ap.add_argument("--size", default="5G", help="test file size, e.g. 1G, 5G (default 5G)")
    ap.add_argument("--cycles", type=int, default=2, help="write+read cycles (default 2)")
    ap.add_argument("--seconds", type=float, default=5.0, help="seconds per phase (default 5)")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--block-mib", type=int, default=8, help="request size in MiB (default 8)")
    a = ap.parse_args(argv)
    t = SpeedTest(a.folder, parse_size(a.size), block_size=a.block_mib * MiB, threads=a.threads,
                  phase_seconds=a.seconds, cycles=a.cycles)
    t.start()
    try:
        while t.running:
            s = t.snapshot()
            if s.phase in (WRITING, READING):
                print(f"\r{s.phase:>8}: {s.live_mbps:9.1f} MB/s   ", end="", flush=True)
            time.sleep(0.2)
    except KeyboardInterrupt:
        t.stop()
        t.join()
    s = t.snapshot()
    print()
    if s.error:
        print("error:", s.error)
        return 1
    print(f"direct I/O: {s.direct_io}   NOCOW: {s.nocow}")
    print(f"WRITE  avg {s.write_avg:8.1f} MB/s   runs: {', '.join(f'{x:.0f}' for x in s.write_runs)}")
    print(f"READ   avg {s.read_avg:8.1f} MB/s   runs: {', '.join(f'{x:.0f}' for x in s.read_runs)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(cli())
