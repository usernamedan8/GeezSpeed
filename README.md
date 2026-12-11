# GeezSpeed

A disk speed test for Linux with a gauge-style dashboard: a write needle, a read needle,
a big START button, and "Will it work?" / "How fast?" panels that turn the measured speeds
into video formats and frame rates.

## Run it

```bash
./geezspeed.sh
```

Needs Linux, Python 3.9 or newer, and PySide6. On Fedora, install PySide6 with
`sudo dnf install python3-pyside6`; on other systems, use `pip install PySide6`.

To add it to your application menu (for your user only):

```bash
./install.sh
```

(`./install.sh --remove` takes it out again.)

## Using it

1. Pick the **target drive**. Every mounted drive is listed by model and mount point. The
   system drive tests inside your home folder. **Choose a folder…** tests anywhere else.
2. Pick the **test file** size. The default is 5 GB. Bigger files get past a drive's fast
   cache (SLC cache) and show its sustained speed.
3. Press **START**. It writes the test file, reads it back, and repeats until you press
   **STOP**. Each phase runs for at least 5 seconds.
4. The needles show live speed. Under each gauge, **AVG** and **PEAK** come from the
   finished passes. The tables below use the averages, for the codec chosen in the
   segmented bar.

The test file (`.geezspeed-*.tmp`) is deleted when the test stops or the window closes.
Past results are added to `~/.local/share/geezspeed/history.csv`.

### Terminal mode

```bash
./geezspeed.sh --cli /run/media/$USER/MyDrive --size 5G --cycles 3
```

## How it measures

- **Sequential, large blocks**: 8 MiB requests from 4 threads, so several I/Os are in flight
  at once (like a video capture or playback workload).
- **Direct I/O (`O_DIRECT`)**: the page cache is bypassed, so reads come from the drive, not RAM.
- **Random data**: it can't be compressed.
- **btrfs**: the test file is marked NOCOW before writing, so btrfs's `compress=zstd` and
  checksums don't change the result.
- **Units**: MB/s are decimal (1 MB = 1,000,000 bytes), the same units drive spec sheets use.

## Example results

From the machine GeezSpeed was built on (Fedora, btrfs, 1–2 GB test files):

| Drive | Slot | Write | Read |
|---|---|---|---|
| Crucial CT2000E100SSD8 (system/home) | PCIe 4.0 **x2** | ~3,390 MB/s | ~3,500 MB/s |
| WD_BLACK SN770 2TB (Extra + encrypted backup) | PCIe 4.0 **x2** | ~3,450 MB/s | ~3,550 MB/s |
| FIKWOT FN501 Pro 1TB (1TB Backup) | PCIe 3.0 x4 | ~3,070 MB/s | ~3,565 MB/s |

The Crucial and the WD both sit in x2 slots (about 3.9 GB/s maximum), so ~3.5 GB/s is the
slot's limit, not the drive's. Both drives are rated around 5 GB/s in an x4 slot.

The FIKWOT measured only ~270 MB/s write on one cold run, then a steady 3,070 MB/s on the
next. That was the drive busy with its own cache flush or cleanup. Run a few passes before
you trust a single number.

## License

MIT. See [LICENSE](LICENSE).
