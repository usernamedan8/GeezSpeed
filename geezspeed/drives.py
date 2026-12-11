"""Find the drives on this machine and a writable folder on each one."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass


@dataclass
class Target:
    model: str          # e.g. "WD_BLACK SN770 2TB"
    disk: str           # e.g. "nvme1n1"
    mount: str          # mount point shown to the user
    folder: str         # folder the test file goes in
    fstype: str
    transport: str      # nvme, sata, usb, ...
    rotational: bool
    encrypted: bool
    free: int
    disk_size: int
    writable: bool

    @property
    def kind(self) -> str:
        if self.transport == "usb":
            return "USB"
        if self.transport == "nvme":
            return "NVMe SSD"
        return "HDD" if self.rotational else "SSD"

    @property
    def label(self) -> str:
        where = "Home" if self.folder == os.path.expanduser("~") else self.mount
        extra = " · encrypted" if self.encrypted else ""
        return f"{self.model}  —  {where}{extra}"

    @property
    def gauge_max(self) -> int:
        """Starting full-scale value in MB/s for the gauges."""
        if self.transport == "nvme":
            return 8000
        if self.transport == "usb":
            return 2000
        return 400 if self.rotational else 1000


def _walk(node, encrypted=False):
    enc = encrypted or node.get("type") == "crypt"
    yield node, enc
    for c in node.get("children") or []:
        yield from _walk(c, enc)


def list_targets() -> list[Target]:
    out = subprocess.run(
        ["lsblk", "-J", "-b", "-o",
         "NAME,SIZE,TYPE,ROTA,TRAN,MODEL,MOUNTPOINTS,FSTYPE"],
        capture_output=True, text=True, check=True).stdout
    home = os.path.realpath(os.path.expanduser("~"))
    targets: list[Target] = []
    for disk in json.loads(out).get("blockdevices", []):
        if disk.get("type") != "disk" or disk["name"].startswith(("zram", "loop", "ram")):
            continue
        model = (disk.get("model") or disk["name"]).strip()
        for node, enc in _walk(disk):
            mps = [m for m in (node.get("mountpoints") or [])
                   if m and m != "[SWAP]" and not m.startswith("/boot")]
            if not mps:
                continue
            under_home = [m for m in mps if home == m or home.startswith(m.rstrip("/") + "/")]
            if under_home:
                mount, folder = max(under_home, key=len), home
            else:
                mount = folder = next((m for m in mps if os.access(m, os.W_OK)), mps[0])
            try:
                free = shutil.disk_usage(folder).free
            except OSError:
                free = 0
            targets.append(Target(
                model=model, disk=disk["name"], mount=mount, folder=folder,
                fstype=node.get("fstype") or "", transport=disk.get("tran") or "",
                rotational=bool(disk.get("rota")), encrypted=enc, free=free,
                disk_size=int(disk.get("size") or 0),
                writable=os.access(folder, os.W_OK)))
    # the system/home drive first, then by model and mount
    targets.sort(key=lambda t: (t.folder != home, t.model, t.mount))
    return targets


def target_for_folder(folder: str) -> Target:
    """A Target for a folder the user picked by hand."""
    folder = os.path.realpath(folder)
    best = None
    for t in list_targets():
        if folder == t.mount or folder.startswith(t.mount.rstrip("/") + "/"):
            if best is None or len(t.mount) > len(best.mount):
                best = t
    free = shutil.disk_usage(folder).free
    if best:
        best.folder, best.free, best.writable = folder, free, os.access(folder, os.W_OK)
        best.mount = folder
        return best
    return Target("Custom folder", "", folder, folder, "", "", False, False, free, 0,
                  os.access(folder, os.W_OK))
