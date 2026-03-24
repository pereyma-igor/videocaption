from __future__ import annotations

from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.models import SubtitleSegment
from src.subtitles.segmentation import merge_segments, split_segment


def _fmt_time(value: float) -> str:
    return f"{value:.2f}"


class SubtitleEditor(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._segments: list[SubtitleSegment] = []

        self.table = QTableWidget(0, 3, self)
        self.table.setHorizontalHeaderLabels(["Start", "End", "Text"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setStretchLastSection(True)

        self.delete_button = QPushButton("Delete")
        self.merge_button = QPushButton("Merge Next")
        self.split_button = QPushButton("Split")

        button_row = QHBoxLayout()
        button_row.addWidget(self.split_button)
        button_row.addWidget(self.merge_button)
        button_row.addWidget(self.delete_button)
        button_row.addStretch(1)

        layout = QVBoxLayout(self)
        layout.addWidget(self.table)
        layout.addLayout(button_row)

        self.delete_button.clicked.connect(self.delete_selected)
        self.merge_button.clicked.connect(self.merge_selected_with_next)
        self.split_button.clicked.connect(self.split_selected)
        self.table.itemChanged.connect(self._sync_from_table)

    def set_segments(self, segments: list[SubtitleSegment]) -> None:
        self._segments = segments
        self._populate_table()

    def segments(self) -> list[SubtitleSegment]:
        return self._segments

    def current_row(self) -> int:
        current = self.table.currentRow()
        return current if current >= 0 else -1

    def current_segment(self) -> SubtitleSegment | None:
        row = self.current_row()
        if row < 0 or row >= len(self._segments):
            return None
        return self._segments[row]

    def _populate_table(self) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(len(self._segments))
        for row, segment in enumerate(self._segments):
            self.table.setItem(row, 0, QTableWidgetItem(_fmt_time(segment.start)))
            self.table.setItem(row, 1, QTableWidgetItem(_fmt_time(segment.end)))
            self.table.setItem(row, 2, QTableWidgetItem(segment.text))
        self.table.blockSignals(False)

    def _sync_from_table(self) -> None:
        for row, segment in enumerate(self._segments):
            start_item = self.table.item(row, 0)
            end_item = self.table.item(row, 1)
            text_item = self.table.item(row, 2)
            if not start_item or not end_item or not text_item:
                continue
            try:
                segment.start = max(0.0, float(start_item.text()))
                segment.end = max(segment.start, float(end_item.text()))
            except ValueError:
                continue
            segment.text = text_item.text().strip()

    def delete_selected(self) -> None:
        row = self.current_row()
        if row < 0:
            return
        self._segments.pop(row)
        self._populate_table()

    def merge_selected_with_next(self) -> None:
        row = self.current_row()
        if row < 0 or row >= len(self._segments) - 1:
            return
        merged = merge_segments(self._segments[row], self._segments[row + 1])
        self._segments[row : row + 2] = [merged]
        self._populate_table()
        self.table.selectRow(row)

    def split_selected(self) -> None:
        row = self.current_row()
        if row < 0:
            return
        split_parts = split_segment(self._segments[row])
        self._segments[row : row + 1] = split_parts
        self._populate_table()
        self.table.selectRow(row)
