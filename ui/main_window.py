from __future__ import annotations

import sys
import subprocess
import tempfile
import traceback
from pathlib import Path

from PyQt6.QtCore import QEvent, QPointF, QRectF, QThread, Qt, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPen, QTextOption
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtMultimediaWidgets import QGraphicsVideoItem
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QSpinBox,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from src.models import SubtitleSegment, SubtitleStyle, VideoMetadata, WordTiming
from src.speech.transcription import temp_transcription_output_path, word_timings_from_json
from src.subtitles.segmentation import build_segments
from src.subtitles.styling import load_builtin_styles, with_position
from src.video.video_exporter import export_video_with_subtitles
from src.video.video_loader import probe_video
from ui.subtitle_editor import SubtitleEditor

class VideoPane(QWidget):
    overlay_dragged = pyqtSignal(int, int)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.scene = QGraphicsScene(self)
        self.view = QGraphicsView(self.scene, self)
        self.view.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setStyleSheet("background: black;")
        self.view.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        self.video_item = QGraphicsVideoItem()
        self.scene.addItem(self.video_item)
        self.overlay_background = QGraphicsRectItem()
        self.overlay_background.setZValue(9)
        self.overlay_background.setVisible(False)
        self.scene.addItem(self.overlay_background)
        self.overlay_text = QGraphicsTextItem()
        self.overlay_text.setZValue(10)
        self.overlay_text.setVisible(False)
        self.scene.addItem(self.overlay_text)
        self._drag_offset: QPointF | None = None
        self._video_rect = QRectF(0, 0, 1080, 1920)
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view, 0, 0)
        self.scene.installEventFilter(self)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.scene.setSceneRect(self._video_rect)
        self.video_item.setSize(self._video_rect.size())
        self.view.fitInView(self._video_rect, Qt.AspectRatioMode.KeepAspectRatio)

    def set_video_size(self, width: int, height: int) -> None:
        self._video_rect = QRectF(0, 0, max(1, width), max(1, height))
        self.scene.setSceneRect(self._video_rect)
        self.video_item.setSize(self._video_rect.size())
        self.view.fitInView(self._video_rect, Qt.AspectRatioMode.KeepAspectRatio)

    def eventFilter(self, watched, event) -> bool:
        if watched is not self.scene:
            return super().eventFilter(watched, event)

        text_rect = self.overlay_text.sceneBoundingRect()
        if event.type() == QEvent.Type.GraphicsSceneMousePress and event.button() == Qt.MouseButton.LeftButton:
            if not text_rect.contains(event.scenePos()):
                return False
            self._drag_offset = event.scenePos() - self.overlay_text.pos()
            return True
        if event.type() == QEvent.Type.GraphicsSceneMouseMove and self._drag_offset is not None:
            background_rect = self.overlay_background.rect()
            new_pos = event.scenePos() - self._drag_offset
            max_x = max(0.0, self._video_rect.width() - background_rect.width())
            max_y = max(0.0, self._video_rect.height() - background_rect.height())
            clamped_x = max(0.0, min(new_pos.x(), max_x))
            clamped_y = max(0.0, min(new_pos.y(), max_y))
            self.set_overlay_position(clamped_x, clamped_y)
            self.overlay_dragged.emit(clamped_x, clamped_y)
            return True
        if event.type() == QEvent.Type.GraphicsSceneMouseRelease and self._drag_offset is not None:
            self._drag_offset = None
            return True

        return super().eventFilter(watched, event)

    def set_overlay_content(self, text: str, style: SubtitleStyle) -> None:
        max_width = min(max(320, int(self._video_rect.width() * 0.82)), 900)
        text_width = max_width - 40
        font = QFont(style.font_family, max(12, style.font_size))
        font.setBold(style.bold)
        font.setItalic(style.italic)
        self.overlay_text.setFont(font)
        self.overlay_text.setDefaultTextColor(QColor(style.primary_color))
        option = QTextOption()
        option.setWrapMode(QTextOption.WrapMode.WordWrap)
        option.setAlignment(Qt.AlignmentFlag.AlignCenter)
        doc = self.overlay_text.document()
        doc.setDefaultTextOption(option)
        doc.setTextWidth(text_width)
        self.overlay_text.setPlainText(text)
        text_rect = self.overlay_text.boundingRect()
        padding_x = 20
        padding_y = 12
        width = text_rect.width() + padding_x * 2
        height = text_rect.height() + padding_y * 2
        self.overlay_background.setRect(0, 0, width, height)
        self.overlay_background.setBrush(QColor(0, 0, 0, 110))
        self.overlay_background.setPen(QPen(QColor(style.outline_color), max(1, style.outline)))
        self.overlay_text.setTextWidth(text_width)
        self.overlay_text.setPos(padding_x, padding_y - 4)

    def set_overlay_position(self, x: float, y: float) -> None:
        self.overlay_background.setPos(x, y)
        self.overlay_text.setPos(x + 20, y + 8)

    def show_overlay(self) -> None:
        self.overlay_background.setVisible(True)
        self.overlay_text.setVisible(True)

    def hide_overlay(self) -> None:
        self.overlay_background.setVisible(False)
        self.overlay_text.setVisible(False)

    def overlay_size(self) -> tuple[float, float]:
        rect = self.overlay_background.rect()
        return rect.width(), rect.height()


class TranscriptionWorker(QThread):
    completed = pyqtSignal(list)
    failed = pyqtSignal(str)

    def __init__(self, video_path: Path, language: str, model_size: str):
        super().__init__()
        self.video_path = video_path
        self.language = language
        self.model_size = model_size

    def run(self) -> None:
        output_path = temp_transcription_output_path()
        try:
            command = [
                sys.executable,
                "-m",
                "src.speech.transcribe_cli",
                "--video",
                str(self.video_path),
                "--language",
                self.language,
                "--model",
                self.model_size,
                "--output",
                str(output_path),
            ]
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode != 0:
                stderr = (result.stderr or "").strip()
                stdout = (result.stdout or "").strip()
                details = stderr or stdout or f"exit code {result.returncode}"
                self.failed.emit(f"Transcription worker crashed or failed: {details}")
                return
            if not output_path.exists():
                self.failed.emit("Transcription worker finished without producing output.")
                return
            words = word_timings_from_json(output_path.read_text(encoding="utf-8"))
            self.completed.emit(words)
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            try:
                output_path.unlink(missing_ok=True)
            except OSError:
                pass


class ExportWorker(QThread):
    progress = pyqtSignal(int)
    completed = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(
        self,
        input_path: Path,
        output_path: Path,
        metadata: VideoMetadata,
        segments: list[SubtitleSegment],
        style: SubtitleStyle,
    ):
        super().__init__()
        self.input_path = input_path
        self.output_path = output_path
        self.metadata = metadata
        self.segments = segments
        self.style = style

    def run(self) -> None:
        try:
            export_video_with_subtitles(
                self.input_path,
                self.output_path,
                self.metadata,
                self.segments,
                self.style,
                progress_callback=self.progress.emit,
            )
            self.completed.emit(str(self.output_path))
        except Exception as exc:
            self.failed.emit(str(exc))


class MainWindow(QMainWindow):
    DEMO_PREVIEW_TEXT = "This is how your\nkinetic subtitles will look"

    def __init__(self):
        super().__init__()
        self.setWindowTitle("VideoCaption")
        self.resize(1480, 900)

        self.video_path: Path | None = None
        self.metadata: VideoMetadata | None = None
        self.segments: list[SubtitleSegment] = []
        self.styles: dict[str, SubtitleStyle] = load_builtin_styles()
        self.transcription_worker: TranscriptionWorker | None = None
        self.export_worker: ExportWorker | None = None

        central = QWidget(self)
        self.setCentralWidget(central)
        root = QHBoxLayout(central)

        self.video_pane = VideoPane(self)
        root.addWidget(self.video_pane, stretch=3)

        sidebar = QVBoxLayout()
        root.addLayout(sidebar, stretch=2)

        controls_box = QGroupBox("Project")
        controls_layout = QFormLayout(controls_box)

        self.open_button = QPushButton("Load Video")
        self.generate_button = QPushButton("Generate Subtitles")
        self.export_button = QPushButton("Export Video")
        self.export_progress = QProgressBar()
        self.export_progress.setRange(0, 100)
        self.export_progress.setValue(0)
        self.export_progress.setFormat("Export progress: %p%")

        self.language_input = QLineEdit("uk")
        self.model_combo = QComboBox()
        self.model_combo.addItems(["small", "medium", "large-v3"])

        self.style_combo = QComboBox()
        self.style_combo.addItems(list(self.styles.keys()))
        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(12, 180)
        self.font_size_spin.setValue(100)
        self.position_combo = QComboBox()
        self.position_combo.addItems(["bottom", "center", "top", "custom"])
        self.position_combo.setCurrentText("custom")
        self.custom_y = QSpinBox()
        self.custom_y.setRange(0, 10000)
        self.custom_y.setValue(2500)

        controls_layout.addRow(self.open_button)
        controls_layout.addRow("Language", self.language_input)
        controls_layout.addRow("Whisper Model", self.model_combo)
        controls_layout.addRow(self.generate_button)
        controls_layout.addRow("Style", self.style_combo)
        controls_layout.addRow("Font Size", self.font_size_spin)
        controls_layout.addRow("Position", self.position_combo)
        controls_layout.addRow("Custom Y", self.custom_y)
        controls_layout.addRow(self.export_button)
        controls_layout.addRow(self.export_progress)

        preview_box = QGroupBox("Preview")
        preview_layout = QHBoxLayout(preview_box)
        self.restart_button = QPushButton("To Start")
        self.play_button = QPushButton("Play")
        self.pause_button = QPushButton("Pause")
        self.preview_selected_button = QPushButton("Preview Selected")
        self.preview_style_button = QPushButton("Style Mockup")
        preview_layout.addWidget(self.restart_button)
        preview_layout.addWidget(self.play_button)
        preview_layout.addWidget(self.pause_button)
        preview_layout.addWidget(self.preview_selected_button)
        preview_layout.addWidget(self.preview_style_button)

        self.editor = SubtitleEditor(self)

        sidebar.addWidget(controls_box)
        sidebar.addWidget(preview_box)
        sidebar.addWidget(self.editor, stretch=1)

        self.status = QStatusBar(self)
        self.setStatusBar(self.status)

        self.audio_output = QAudioOutput(self)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.audio_output)
        self.player.setVideoOutput(self.video_pane.video_item)

        self.open_button.clicked.connect(self.load_video)
        self.generate_button.clicked.connect(self.generate_subtitles)
        self.export_button.clicked.connect(self.export_video)
        self.restart_button.clicked.connect(self.seek_to_start)
        self.play_button.clicked.connect(self.player.play)
        self.pause_button.clicked.connect(self.player.pause)
        self.preview_selected_button.clicked.connect(self.preview_selected_segment)
        self.preview_style_button.clicked.connect(self.preview_style_mockup)
        self.player.positionChanged.connect(self.update_overlay)
        self.style_combo.currentTextChanged.connect(self.on_style_changed)
        self.font_size_spin.valueChanged.connect(self.update_overlay_style)
        self.position_combo.currentTextChanged.connect(self.update_overlay_position)
        self.custom_y.valueChanged.connect(self.update_overlay_position)
        self.editor.table.itemSelectionChanged.connect(self.preview_selected_segment)
        self.video_pane.overlay_dragged.connect(self.on_overlay_dragged)

        self.update_overlay_style()

    def on_style_changed(self) -> None:
        if self.position_combo.currentText() == "custom":
            target_size = 100
        else:
            base_style = self.styles[self.style_combo.currentText()]
            target_size = base_style.font_size
        self.font_size_spin.blockSignals(True)
        self.font_size_spin.setValue(target_size)
        self.font_size_spin.blockSignals(False)
        self.update_overlay_style()

    def load_video(self) -> None:
        try:
            path_str, _ = QFileDialog.getOpenFileName(self, "Open Video", "", "Video Files (*.mp4 *.mov *.mkv)")
            if not path_str:
                return

            self.video_path = Path(path_str)
            self.metadata = probe_video(self.video_path)
            self.video_pane.set_video_size(self.metadata.width, self.metadata.height)
            self.custom_y.setRange(0, self.metadata.height)
            self.player.setSource(QUrl.fromLocalFile(str(self.video_path)))
            self.status.showMessage(
                f"Loaded {self.video_path.name} | {self.metadata.width}x{self.metadata.height} | {self.metadata.fps:.2f} fps"
            )
            self.update_overlay_position()
        except Exception as exc:
            self._handle_exception("Failed to load video", exc)

    def generate_subtitles(self) -> None:
        try:
            if not self.video_path:
                self._error("Load a video first.")
                return

            self.status.showMessage("Transcribing speech with Whisper...")
            self.generate_button.setEnabled(False)
            self.transcription_worker = TranscriptionWorker(
                self.video_path,
                self.language_input.text().strip() or "uk",
                self.model_combo.currentText(),
            )
            self.transcription_worker.completed.connect(self._on_transcription_completed)
            self.transcription_worker.failed.connect(self._on_transcription_failed)
            self.transcription_worker.start()
        except Exception as exc:
            self.generate_button.setEnabled(True)
            self._handle_exception("Failed to start transcription", exc)

    def _on_transcription_completed(self, words: list[WordTiming]) -> None:
        style = self.styles[self.style_combo.currentText()]
        self.segments = build_segments(words, min_words=style.min_words, max_words=style.max_words)
        self.editor.set_segments(self.segments)
        self.generate_button.setEnabled(True)
        self.status.showMessage(f"Generated {len(self.segments)} subtitle segments.")
        self.update_overlay()

    def _on_transcription_failed(self, error: str) -> None:
        self.generate_button.setEnabled(True)
        self._error(f"Transcription failed: {error}")

    def current_style(self) -> SubtitleStyle:
        base_style = self.styles[self.style_combo.currentText()].copy_with(
            font_size=self.font_size_spin.value(),
        )
        position = self.position_combo.currentText()
        if position == "custom":
            centered_x = self.metadata.width / 2 if self.metadata else None
            return with_position(base_style, position, centered_x, self.custom_y.value())
        return with_position(base_style, position)

    def export_video(self) -> None:
        try:
            if not self.video_path or not self.metadata:
                self._error("Load a video first.")
                return
            segments = self.editor.segments()
            if not segments:
                self._error("Generate or edit subtitles before exporting.")
                return

            suffix = self.video_path.suffix or ".mp4"
            output_str, _ = QFileDialog.getSaveFileName(
                self,
                "Export Video",
                str(self.video_path.with_name(f"{self.video_path.stem}_captioned{suffix}")),
                "Video Files (*.mp4 *.mov *.mkv)",
            )
            if not output_str:
                return

            self.status.showMessage("Rendering subtitles with FFmpeg...")
            self.export_button.setEnabled(False)
            self.export_progress.setValue(0)
            self.export_worker = ExportWorker(
                self.video_path,
                Path(output_str),
                self.metadata,
                segments,
                self.current_style(),
            )
            self.export_worker.progress.connect(self.export_progress.setValue)
            self.export_worker.completed.connect(self._on_export_completed)
            self.export_worker.failed.connect(self._on_export_failed)
            self.export_worker.start()
        except Exception as exc:
            self.export_button.setEnabled(True)
            self._handle_exception("Export failed", exc)
            return

    def _on_export_completed(self, output_path: str) -> None:
        self.export_button.setEnabled(True)
        self.export_progress.setValue(100)
        self.status.showMessage(f"Exported to {output_path}")

    def _on_export_failed(self, error: str) -> None:
        self.export_button.setEnabled(True)
        self.export_progress.setValue(0)
        self._error(f"Export failed: {error}")

    def update_overlay_style(self) -> None:
        style = self.current_style()
        current_text = self.video_pane.overlay_text.toPlainText() or "Preview subtitle text"
        self.video_pane.set_overlay_content(current_text, style)
        self.update_overlay_position()

    def update_overlay_position(self) -> None:
        overlay_width, overlay_height = self.video_pane.overlay_size()
        video_width = self.metadata.width if self.metadata else self.video_pane._video_rect.width()
        video_height = self.metadata.height if self.metadata else self.video_pane._video_rect.height()
        position = self.position_combo.currentText()
        if position == "top":
            x = (video_width - overlay_width) / 2
            y = 28
        elif position == "center":
            x = (video_width - overlay_width) / 2
            y = (video_height - overlay_height) / 2
        elif position == "custom":
            x = (video_width - overlay_width) / 2
            y = self.custom_y.value()
        else:
            x = (video_width - overlay_width) / 2
            y = video_height - overlay_height - 28
        self.video_pane.set_overlay_position(x, y)

    def update_overlay(self) -> None:
        try:
            if not self.segments:
                self.video_pane.hide_overlay()
                return
            current_seconds = self.player.position() / 1000.0
            active = next((seg for seg in self.editor.segments() if seg.start <= current_seconds <= seg.end), None)
            if not active:
                self.video_pane.hide_overlay()
                return
            self.video_pane.set_overlay_content(active.text, self.current_style())
            self.video_pane.show_overlay()
            self.update_overlay_position()
        except Exception as exc:
            self.video_pane.hide_overlay()
            self._handle_exception("Preview update failed", exc, show_dialog=False)

    def preview_selected_segment(self) -> None:
        try:
            segment = self.editor.current_segment()
            if segment is None:
                return
            self.player.pause()
            self.player.setPosition(int(segment.start * 1000))
            self.video_pane.set_overlay_content(segment.text, self.current_style())
            self.video_pane.show_overlay()
            self.update_overlay_position()
            self.status.showMessage(f"Previewing segment: {segment.text}")
        except Exception as exc:
            self._handle_exception("Failed to preview selected subtitle", exc)

    def preview_style_mockup(self) -> None:
        try:
            self.player.pause()
            self.video_pane.set_overlay_content(self.DEMO_PREVIEW_TEXT, self.current_style())
            self.video_pane.show_overlay()
            self.update_overlay_position()
            self.status.showMessage("Showing style mockup preview.")
        except Exception as exc:
            self._handle_exception("Failed to preview subtitle style", exc)

    def on_overlay_dragged(self, x: int, y: int) -> None:
        self.position_combo.blockSignals(True)
        self.position_combo.setCurrentText("custom")
        self.position_combo.blockSignals(False)
        self.custom_y.blockSignals(True)
        self.custom_y.setValue(y)
        self.custom_y.blockSignals(False)
        self.status.showMessage(f"Subtitle position updated: centered, y={y}")

    def seek_to_start(self) -> None:
        try:
            self.player.pause()
            self.player.setPosition(0)
            self.update_overlay()
            self.status.showMessage("Returned to the start of the video.")
        except Exception as exc:
            self._handle_exception("Failed to seek to start", exc)

    def _error(self, message: str) -> None:
        self.status.showMessage(message)
        QMessageBox.critical(self, "VideoCaption", message)

    def _handle_exception(self, prefix: str, exc: BaseException, show_dialog: bool = True) -> None:
        message = f"{prefix}: {exc}"
        self.status.showMessage(message)
        if show_dialog:
            details = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
            dialog = QMessageBox(self)
            dialog.setIcon(QMessageBox.Icon.Critical)
            dialog.setWindowTitle("VideoCaption Error")
            dialog.setText(message)
            dialog.setDetailedText(details)
            dialog.exec()


def install_exception_hook(app: QApplication) -> None:
    def _hook(exc_type, exc_value, exc_traceback) -> None:
        details = "".join(traceback.format_exception(exc_type, exc_value, exc_traceback))
        dialog = QMessageBox()
        dialog.setIcon(QMessageBox.Icon.Critical)
        dialog.setWindowTitle("VideoCaption Error")
        dialog.setText(str(exc_value))
        dialog.setDetailedText(details)
        dialog.exec()

    sys.excepthook = _hook


def run() -> None:
    app = QApplication(sys.argv)
    install_exception_hook(app)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
