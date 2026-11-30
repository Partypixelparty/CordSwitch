import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication

from cordswitch import vault
from cordswitch.window import QSS, MainWindow


def ensure_chevron_asset(base_dir: str) -> str:
    assets_dir = os.path.join(base_dir, "assets")
    os.makedirs(assets_dir, exist_ok=True)
    chev_path = os.path.join(assets_dir, "chevron.png")
    if not os.path.isfile(chev_path):
        pm = QPixmap(24, 24)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor("#9AA0AC"), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.drawLine(6, 9, 12, 15)
        p.drawLine(12, 15, 18, 9)
        p.end()
        pm.save(chev_path, "PNG")
    return chev_path.replace("\\", "/")


def main():
    vault.log("INFO", "=== CordSwitch started ===")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    base_dir = os.path.dirname(os.path.abspath(__file__))
    chev_url = ensure_chevron_asset(base_dir)
    app.setStyleSheet(QSS.replace("__CHEVRON_PATH__", chev_url))
    win = MainWindow(base_dir)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
