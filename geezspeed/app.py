"""GeezSpeed main window."""

from __future__ import annotations

import csv
import datetime as dt
import os
import sys

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QRadialGradient
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QFileDialog, QFrame,
                               QGridLayout, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                               QPushButton, QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from . import drives, engine, formats
from .widgets import Gauge, StartButton

HERE = os.path.dirname(os.path.abspath(__file__))
ICON = os.path.join(HERE, "..", "assets", "geezspeed.svg")
HISTORY = os.path.join(os.path.expanduser("~/.local/share/geezspeed"), "history.csv")

WRITE_ACCENT = "#ff5b3a"
READ_ACCENT = "#3ad1ff"
GOOD, OK, BAD, NONE = "#46e08a", "#f4b740", "#ff5a5a", "#4a4f57"

SIZES = [("1 GB", 1), ("2 GB", 2), ("5 GB", 5), ("10 GB", 10), ("20 GB", 20)]

STYLE = """
QWidget { color: #d7dade; font-size: 10pt; }
QLabel#logo { font-size: 20pt; }
QLabel#caption { color: #7f858d; font-size: 8pt; letter-spacing: 1px; }
QLabel#driveName { color: #eef0f2; font-size: 11pt; font-weight: 600; }
QLabel#driveInfo { color: #8d939b; font-size: 9pt; }
QLabel#phase { color: #aeb3ba; font-size: 10pt; font-weight: 700; letter-spacing: 3px; }
QLabel#stat { color: #8d939b; font-size: 9pt; }
QLabel#status { color: #727880; font-size: 8.5pt; }
QComboBox {
    background: #24272b; border: 1px solid #3a3e44; border-radius: 7px;
    padding: 6px 12px; min-height: 20px;
}
QComboBox:hover { border-color: #5b616a; }
QComboBox:disabled { color: #666b73; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView {
    background: #1d1f23; border: 1px solid #3a3e44; outline: none;
    selection-background-color: #34393f; padding: 4px;
}
QToolButton {
    background: #24272b; border: 1px solid #3a3e44; border-radius: 7px; padding: 6px 9px;
}
QToolButton:hover { border-color: #5b616a; }
QFrame#panel {
    background: rgba(8, 9, 11, 150); border: 1px solid #2c2f34; border-radius: 12px;
}
QLabel#panelTitle { color: #f1f3f5; font-size: 11pt; font-weight: 800; letter-spacing: 3px; }
QLabel#colHead { color: #7f858d; font-size: 8pt; font-weight: 700; letter-spacing: 1px; }
QLabel#fmt { color: #c9cdd2; font-size: 9.5pt; }
QPushButton#seg {
    background: #1f2125; border: 1px solid #34383d; padding: 6px 14px; color: #a6abb2;
    font-size: 9pt; font-weight: 600;
}
QPushButton#seg:hover { color: #e6e8eb; }
QPushButton#seg:checked { background: #383d44; color: #ffffff; border-color: #50565e; }
"""


class Backdrop(QWidget):
    """Dark brushed background with a soft spotlight behind the gauges."""

    def paintEvent(self, _):
        p = QPainter(self)
        g = QLinearGradient(0, 0, 0, self.height())
        g.setColorAt(0, QColor("#2a2c30"))
        g.setColorAt(0.45, QColor("#1b1d20"))
        g.setColorAt(1, QColor("#111214"))
        p.fillRect(self.rect(), g)
        spot = QRadialGradient(QPointF(self.width() / 2, self.height() * 0.3), self.width() * 0.55)
        spot.setColorAt(0, QColor(255, 255, 255, 14))
        spot.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillRect(self.rect(), spot)
        p.setPen(QColor(255, 255, 255, 5))
        for y in range(0, self.height(), 3):
            p.drawLine(0, y, self.width(), y)
        p.end()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("GeezSpeed Disk Test")
        self.setMinimumSize(1000, 800)
        self.test: engine.SpeedTest | None = None
        self.target: drives.Target | None = None
        self.custom_target: drives.Target | None = None
        self.codec = next(iter(formats.CODECS))
        self.last_phase = None
        self.last_counts = (0, 0)
        self.results = (0.0, 0.0)

        root = Backdrop()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(24, 18, 24, 14)
        outer.setSpacing(14)

        outer.addLayout(self._header())
        outer.addLayout(self._gauges(), 1)
        outer.addLayout(self._codec_bar())
        outer.addLayout(self._panels())
        self.status = QLabel(objectName="status")
        outer.addWidget(self.status)

        self.poll = QTimer(self, interval=50, timeout=self._poll)
        self.refresh_targets()
        self._update_tables()

    # ---- layout -----------------------------------------------------------
    def _header(self):
        h = QHBoxLayout()
        logo = QLabel(objectName="logo")
        logo.setTextFormat(Qt.RichText)
        logo.setText(f"<span style='font-weight:900; color:#ffffff; letter-spacing:3px'>GEEZ</span>"
                     f"<span style='font-weight:300; color:{READ_ACCENT}; letter-spacing:3px'>SPEED</span>")
        h.addWidget(logo)
        h.addStretch(1)

        col = QVBoxLayout()
        col.setSpacing(3)
        col.addWidget(QLabel("TARGET DRIVE", objectName="caption"))
        row = QHBoxLayout()
        self.drive_box = QComboBox()
        self.drive_box.setMinimumWidth(420)
        self.drive_box.activated.connect(self._drive_chosen)
        row.addWidget(self.drive_box)
        self.refresh_btn = QToolButton(text="⟳", toolTip="Rescan drives")
        self.refresh_btn.clicked.connect(self.refresh_targets)
        row.addWidget(self.refresh_btn)
        col.addLayout(row)
        h.addLayout(col)

        col2 = QVBoxLayout()
        col2.setSpacing(3)
        col2.addWidget(QLabel("TEST FILE", objectName="caption"))
        self.size_box = QComboBox()
        for label, gb in SIZES:
            self.size_box.addItem(label, gb)
        self.size_box.setCurrentIndex(2)
        col2.addWidget(self.size_box)
        h.addSpacing(10)
        h.addLayout(col2)
        return h

    def _gauges(self):
        h = QHBoxLayout()
        h.setSpacing(10)

        def side(gauge):
            v = QVBoxLayout()
            v.setSpacing(2)
            v.addWidget(gauge, 1)
            lab = QLabel("AVG  —     PEAK  —", objectName="stat", alignment=Qt.AlignCenter)
            v.addWidget(lab)
            return v, lab

        self.write_gauge = Gauge("WRITE", WRITE_ACCENT)
        self.read_gauge = Gauge("READ", READ_ACCENT)
        wl, self.write_stat = side(self.write_gauge)
        rl, self.read_stat = side(self.read_gauge)

        mid = QVBoxLayout()
        mid.setSpacing(8)
        mid.addStretch(1)
        self.drive_name = QLabel(objectName="driveName", alignment=Qt.AlignCenter, wordWrap=True)
        self.drive_info = QLabel(objectName="driveInfo", alignment=Qt.AlignCenter, wordWrap=True)
        mid.addWidget(self.drive_name)
        mid.addWidget(self.drive_info)
        mid.addSpacing(10)
        self.start_btn = StartButton()
        self.start_btn.clicked.connect(self.toggle)
        mid.addWidget(self.start_btn, 0, Qt.AlignHCenter)
        mid.addSpacing(6)
        self.phase_label = QLabel("READY", objectName="phase", alignment=Qt.AlignCenter)
        mid.addWidget(self.phase_label)
        mid.addStretch(1)
        midw = QWidget()
        midw.setLayout(mid)
        midw.setFixedWidth(210)

        h.addLayout(wl, 1)
        h.addWidget(midw)
        h.addLayout(rl, 1)
        return h

    def _codec_bar(self):
        h = QHBoxLayout()
        h.setSpacing(0)
        h.addStretch(1)
        self.codec_group = QButtonGroup(self)
        self.codec_group.setExclusive(True)
        names = list(formats.CODECS)
        for i, name in enumerate(names):
            b = QPushButton(name, objectName="seg", checkable=True)
            b.setCursor(Qt.PointingHandCursor)
            if i == 0:
                b.setChecked(True)
            radius = ""
            if i == 0:
                radius = "border-top-left-radius:7px;border-bottom-left-radius:7px;"
            elif i == len(names) - 1:
                radius = "border-top-right-radius:7px;border-bottom-right-radius:7px;"
            if radius:
                b.setStyleSheet(f"QPushButton#seg {{{radius}}}")
            self.codec_group.addButton(b)
            b.toggled.connect(lambda on, n=name: on and self._set_codec(n))
            h.addWidget(b)
        h.addStretch(1)
        return h

    def _panel(self, title):
        f = QFrame(objectName="panel")
        f.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        v = QVBoxLayout(f)
        v.setContentsMargins(18, 12, 18, 14)
        v.setSpacing(8)
        v.addWidget(QLabel(title, objectName="panelTitle"))
        g = QGridLayout()
        g.setHorizontalSpacing(6)
        g.setVerticalSpacing(3)
        v.addLayout(g)
        return f, g

    def _panels(self):
        h = QHBoxLayout()
        h.setSpacing(16)
        rates = formats.FRAME_RATES

        # WILL IT WORK?
        p1, g1 = self._panel("WILL IT WORK?")
        g1.addWidget(self._head("FORMAT", Qt.AlignLeft), 0, 0)
        g1.addWidget(self._head("WRITE"), 0, 1, 1, len(rates))
        g1.addWidget(self._head("READ"), 0, 2 + len(rates), 1, len(rates))
        g1.setColumnMinimumWidth(1 + len(rates), 14)
        for j, fps in enumerate(rates):
            g1.addWidget(self._head(str(fps)), 1, 1 + j)
            g1.addWidget(self._head(str(fps)), 1, 2 + len(rates) + j)
        self.work_cells = []
        for i, (name, w, hgt) in enumerate(formats.RESOLUTIONS):
            g1.addWidget(QLabel(name, objectName="fmt"), 2 + i, 0)
            row = []
            for j in range(len(rates)):
                wc = self._cell()
                rc = self._cell()
                g1.addWidget(wc, 2 + i, 1 + j)
                g1.addWidget(rc, 2 + i, 2 + len(rates) + j)
                row.append((wc, rc))
            self.work_cells.append(row)
        g1.setColumnStretch(0, 1)

        # HOW FAST?
        p2, g2 = self._panel("HOW FAST?")
        g2.addWidget(self._head("FORMAT", Qt.AlignLeft), 0, 0)
        g2.addWidget(self._head("WRITE"), 0, 1)
        g2.addWidget(self._head("READ"), 0, 2)
        g2.addWidget(QLabel(""), 1, 0)
        self.fast_cells = []
        for i, (name, w, hgt) in enumerate(formats.RESOLUTIONS):
            g2.addWidget(QLabel(name, objectName="fmt"), 2 + i, 0)
            wc = QLabel(alignment=Qt.AlignCenter)
            rc = QLabel(alignment=Qt.AlignCenter)
            wc.setMinimumWidth(90)
            rc.setMinimumWidth(90)
            g2.addWidget(wc, 2 + i, 1)
            g2.addWidget(rc, 2 + i, 2)
            self.fast_cells.append((wc, rc))
        g2.setColumnStretch(0, 1)

        h.addWidget(p1, 3)
        h.addWidget(p2, 2)
        return h

    @staticmethod
    def _head(text, align=Qt.AlignCenter):
        return QLabel(text, objectName="colHead", alignment=align)

    @staticmethod
    def _cell():
        lab = QLabel(alignment=Qt.AlignCenter)
        lab.setFixedWidth(24)
        return lab

    # ---- drives -----------------------------------------------------------
    def refresh_targets(self):
        try:
            self.targets = drives.list_targets()
        except Exception as e:  # lsblk missing or failed
            self.targets = []
            QMessageBox.warning(self, "GeezSpeed", f"Could not list drives:\n{e}")
        prev = self.target.folder if self.target else None
        self.drive_box.clear()
        for t in self.targets:
            free = f"{t.free / 1e9:,.0f} GB free"
            self.drive_box.addItem(f"{t.label}   ({free})", t)
            if not t.writable:
                idx = self.drive_box.count() - 1
                self.drive_box.model().item(idx).setEnabled(False)
        if self.custom_target:
            self.drive_box.addItem(f"{self.custom_target.label}   (custom)", self.custom_target)
        self.drive_box.addItem("Choose a folder…", None)
        idx = 0
        for i in range(self.drive_box.count()):
            t = self.drive_box.itemData(i)
            if t and t.folder == prev:
                idx = i
        self.drive_box.setCurrentIndex(idx)
        self._drive_chosen(idx)

    def _drive_chosen(self, idx):
        t = self.drive_box.itemData(idx)
        if t is None and idx == self.drive_box.count() - 1:
            folder = QFileDialog.getExistingDirectory(self, "Folder to test in",
                                                      os.path.expanduser("~"))
            if folder:
                self.custom_target = drives.target_for_folder(folder)
                self.target = self.custom_target
                self.refresh_targets()
            else:
                self.drive_box.setCurrentIndex(0)
                self._drive_chosen(0)
            return
        if t is None:
            return
        self.target = t
        self.drive_name.setText(t.model)
        size = f"{t.disk_size / 1e12:.1f} TB" if t.disk_size >= 1e12 else f"{t.disk_size / 1e9:.0f} GB"
        bits = [b for b in (t.kind, size if t.disk_size else "", t.fstype) if b]
        self.drive_info.setText(" · ".join(bits) + f"\n{t.free / 1e9:,.0f} GB free")
        self.write_gauge.set_scale(t.gauge_max)
        self.read_gauge.set_scale(t.gauge_max)
        self._status_idle()

    def _status_idle(self):
        if self.target:
            self.status.setText(f"Test folder: {self.target.folder}    ·    "
                                "Speeds in MB/s (1 MB = 1,000,000 bytes), direct I/O, page cache bypassed")

    # ---- run control --------------------------------------------------------
    def toggle(self):
        if self.test and self.test.running:
            self.test.stop()
            self.phase_label.setText("STOPPING…")
            self.start_btn.setEnabled(False)
            return
        if not self.target:
            return
        gb = self.size_box.currentData()
        self.test = engine.SpeedTest(self.target.folder, int(gb * 1e9))
        self.write_gauge.set_scale(self.target.gauge_max)
        self.read_gauge.set_scale(self.target.gauge_max)
        for gauge in (self.write_gauge, self.read_gauge):
            gauge.set_target(0)
        self.results = (0.0, 0.0)
        self.last_counts = (0, 0)
        self.last_phase = None
        self._update_tables()
        self.write_stat.setText("AVG  —     PEAK  —")
        self.read_stat.setText("AVG  —     PEAK  —")
        self.test.start()
        self.started_at = dt.datetime.now()
        self.start_btn.set_running(True)
        for w in (self.drive_box, self.size_box, self.refresh_btn):
            w.setEnabled(False)
        self.poll.start()

    def _poll(self):
        s = self.test.snapshot()
        wg, rg = self.write_gauge, self.read_gauge
        if s.phase == engine.WRITING:
            wg.set_active(True)
            rg.set_active(False)
            wg.set_target(s.live_mbps)
            rg.set_target(s.read_runs[-1] if s.read_runs else 0)
        elif s.phase == engine.READING:
            rg.set_active(True)
            wg.set_active(False)
            rg.set_target(s.live_mbps)
            wg.set_target(s.write_runs[-1] if s.write_runs else 0)

        if s.phase != self.last_phase:
            self.last_phase = s.phase
            if s.phase in (engine.WRITING, engine.READING, engine.PREPARING):
                if not self.test.stopping:
                    cycle = len(s.read_runs) + 1
                    word = {"writing": "WRITING", "reading": "READING",
                            "preparing": "PREPARING"}[s.phase]
                    self.phase_label.setText(word if s.phase == engine.PREPARING
                                             else f"{word} · PASS {cycle}")
                mode = "direct I/O" if s.direct_io else "buffered I/O (direct I/O not supported here)"
                cow = " · btrfs NOCOW (no compression)" if s.nocow else ""
                gb = self.size_box.currentData()
                self.status.setText(f"Testing in {self.target.folder}  ·  {gb} GB test file  ·  "
                                    f"{mode}{cow}")

        counts = (len(s.write_runs), len(s.read_runs))
        if counts != self.last_counts:
            self.last_counts = counts
            self.results = (s.write_avg, s.read_avg)
            if s.write_runs:
                self.write_stat.setText(f"AVG  {s.write_avg:,.0f}     PEAK  {s.write_peak:,.0f}")
            if s.read_runs:
                self.read_stat.setText(f"AVG  {s.read_avg:,.0f}     PEAK  {s.read_peak:,.0f}")
            self._update_tables()

        if not self.test.running:
            self._finished(s)

    def _finished(self, s):
        self.poll.stop()
        self.start_btn.set_running(False)
        self.start_btn.setEnabled(True)
        for w in (self.drive_box, self.size_box, self.refresh_btn):
            w.setEnabled(True)
        self.write_gauge.set_active(False)
        self.read_gauge.set_active(False)
        self.write_gauge.set_target(s.write_avg)
        self.read_gauge.set_target(s.read_avg)
        self.results = (s.write_avg, s.read_avg)
        self._update_tables()
        if s.error:
            self.phase_label.setText("ERROR")
            QMessageBox.critical(self, "GeezSpeed", f"The test stopped:\n\n{s.error}")
        else:
            self.phase_label.setText("DONE" if s.read_runs else "STOPPED")
        self._status_idle()
        if s.write_runs and s.read_runs:
            self._log(s)
            self.refresh_targets()

    def _log(self, s):
        try:
            os.makedirs(os.path.dirname(HISTORY), exist_ok=True)
            new = not os.path.exists(HISTORY)
            with open(HISTORY, "a", newline="") as fh:
                w = csv.writer(fh)
                if new:
                    w.writerow(["time", "drive", "folder", "test_gb", "passes",
                                "write_avg_mbps", "read_avg_mbps", "write_peak_mbps",
                                "read_peak_mbps", "direct_io"])
                w.writerow([self.started_at.isoformat(timespec="seconds"), self.target.model,
                            self.target.folder, self.size_box.currentData(), len(s.read_runs),
                            f"{s.write_avg:.1f}", f"{s.read_avg:.1f}", f"{s.write_peak:.1f}",
                            f"{s.read_peak:.1f}", s.direct_io])
        except OSError:
            pass

    # ---- results panels -----------------------------------------------------
    def _set_codec(self, name):
        self.codec = name
        self._update_tables()

    def _update_tables(self):
        wr, rd = self.results
        have = wr > 0 or rd > 0
        for i, (name, w, h) in enumerate(formats.RESOLUTIONS):
            wfps = formats.max_fps(wr, self.codec, w, h)
            rfps = formats.max_fps(rd, self.codec, w, h)
            for j, fps in enumerate(formats.FRAME_RATES):
                for cell, got, speed in ((self.work_cells[i][j][0], wfps, wr),
                                         (self.work_cells[i][j][1], rfps, rd)):
                    if speed <= 0:
                        cell.setText(f"<span style='color:{NONE}'>•</span>")
                    elif got >= fps:
                        cell.setText(f"<span style='color:{GOOD}; font-weight:900'>✓</span>")
                    else:
                        cell.setText(f"<span style='color:{BAD}'>✕</span>")
            for cell, got, speed in ((self.fast_cells[i][0], wfps, wr),
                                     (self.fast_cells[i][1], rfps, rd)):
                if not have or speed <= 0:
                    cell.setText(f"<span style='color:{NONE}'>—</span>")
                    continue
                col = GOOD if got >= 60 else OK if got >= 24 else BAD
                val = f"{got:,.0f}" if got >= 10 else f"{got:.1f}"
                cell.setText(f"<span style='color:{col}; font-weight:700'>{val}</span>"
                             f"<span style='color:#7f858d'> fps</span>")

    # ---- shutdown -----------------------------------------------------------
    def closeEvent(self, e):
        if self.test and self.test.running:
            self.test.stop()
            self.test.join(15)  # lets the engine delete its test file
        super().closeEvent(e)


def main():
    if "--cli" in sys.argv:
        argv = [a for a in sys.argv[1:] if a != "--cli"]
        return engine.cli(argv)
    QApplication.setApplicationName("GeezSpeed")
    QApplication.setDesktopFileName("geezspeed")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    if os.path.exists(ICON):
        app.setWindowIcon(QIcon(ICON))
    w = MainWindow()
    w.resize(1120, 860)
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
