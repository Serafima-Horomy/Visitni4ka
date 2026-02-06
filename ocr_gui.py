# -*- coding: utf-8 -*-
# !/usr/bin/env python3
# ocr_gui.py - Приложение для распознавания текста с изображений (OCR) с выбором языка
import sys
import os
import platform
import subprocess
import time
from pathlib import Path
from PIL import Image, ImageEnhance
import pytesseract
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QTextEdit, QLabel, QComboBox, QFileDialog,
    QMessageBox, QProgressBar, QGroupBox, QSpinBox, QCheckBox,
    QTabWidget, QScrollArea, QFrame, QDialog
)
from PySide6.QtCore import Qt, QThread, Signal, QSettings, QTimer
from PySide6.QtGui import (
    QPixmap, QFont, QPalette, QColor, QPainter, QPen, QCursor,
    QKeySequence, QImage, QGuiApplication, QBrush, QShortcut
)

# Установка кодировки для системы Windows
if sys.platform == "win32":
    import ctypes

    ctypes.windll.kernel32.SetConsoleOutputCP(65001)
    ctypes.windll.kernel32.SetConsoleCP(65001)


# ============ УЛУЧШЕННОЕ ОПРЕДЕЛЕНИЕ ПУТИ К TESSERACT ============
def find_tesseract():
    """Ищет Tesseract в системе всеми возможными способами"""
    system = platform.system().lower()

    # 1. Проверяем переменную окружения TESSERACT_CMD
    custom_path = os.environ.get('TESSERACT_CMD')
    if custom_path and os.path.exists(custom_path):
        return custom_path

    # 2. Для Windows: ищем через 'where' и стандартные пути
    if system == "windows":
        try:
            result = subprocess.run(
                ['where', 'tesseract'],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                paths = [p.strip() for p in result.stdout.split('\n') if p.strip()]
                for path in paths:
                    if os.path.exists(path):
                        return path
        except:
            pass

        standard_paths = [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"
        ]
        for path in standard_paths:
            if os.path.exists(path):
                return path

    # 3. Для Linux/macOS
    elif system in ["linux", "darwin"]:
        try:
            result = subprocess.run(['which', 'tesseract'], capture_output=True, text=True, timeout=5)
            if result.returncode == 0 and result.stdout.strip():
                return result.stdout.strip()
        except:
            pass

    # 4. Последняя попытка
    try:
        pytesseract.pytesseract.tesseract_cmd = 'tesseract'
        pytesseract.get_tesseract_version()
        return 'tesseract'
    except:
        pass

    return None


# Устанавливаем путь к Tesseract
tesseract_path = find_tesseract()
if tesseract_path:
    pytesseract.pytesseract.tesseract_cmd = tesseract_path
    print(f"✓ Tesseract найден: {tesseract_path}")
else:
    print("⚠️ Tesseract не найден")

# ============ КЛАССЫ ДЛЯ ЗАХВАТА КАМЕРЫ ============

try:
    import cv2

    OPENCV_AVAILABLE = True
except ImportError:
    OPENCV_AVAILABLE = False


class CameraCaptureDialog(QDialog):
    """Диалог для захвата изображения с камеры"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Камера - захват изображения")
        self.setWindowFlags(Qt.Window | Qt.WindowCloseButtonHint | Qt.WindowMinimizeButtonHint)
        self.setFixedSize(700, 500)

        # Создаем виджет для отображения видеопотока
        self.video_label = QLabel()
        self.video_label.setAlignment(Qt.AlignCenter)
        self.video_label.setStyleSheet("background-color: #222; border: 1px solid #555;")

        # Кнопки управления
        self.camera_combo = QComboBox()
        self.refresh_cameras()

        self.capture_btn = QPushButton("📸 Сфотографировать")
        self.capture_btn.setStyleSheet("""
            QPushButton {
                background-color: #2196F3;
                color: white;
                font-size: 13px;
                padding: 7px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #1976D2;
            }
        """)
        self.capture_btn.clicked.connect(self.capture_image)

        self.cancel_btn = QPushButton("Отмена")
        self.cancel_btn.setStyleSheet("""
            QPushButton {
                background-color: #2196F3;
                color: white;
                font-size: 13px;
                padding: 7px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #1976D2;
            }
        """)
        self.cancel_btn.clicked.connect(self.reject)

        # Статусная строка
        self.status_label = QLabel("Готов к работе")
        self.status_label.setStyleSheet("color: #aaa; padding: 5px; font-size: 11px;")

        # Макет
        main_layout = QVBoxLayout(self)

        # Контрольные элементы
        controls_layout = QHBoxLayout()
        controls_layout.addWidget(QLabel("Камера:"))
        controls_layout.addWidget(self.camera_combo, 1)
        controls_layout.addWidget(self.capture_btn)
        controls_layout.addWidget(self.cancel_btn)
        controls_layout.addStretch()

        main_layout.addWidget(self.video_label, 1)
        main_layout.addLayout(controls_layout)
        main_layout.addWidget(self.status_label)

        # Переменные состояния
        self.camera_index = 0
        self.cap = None
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_frame)
        self.captured_image = None

        # Стартуем камеру
        self.start_camera()

    def refresh_cameras(self):
        """Обновляет список доступных камер"""
        self.camera_combo.clear()

        if not OPENCV_AVAILABLE:
            self.camera_combo.addItem("OpenCV не установлен", -1)
            return

        # Пытаемся найти камеры
        max_cameras = 4
        cameras_found = 0
        for i in range(max_cameras):
            cap = cv2.VideoCapture(i)
            if cap.isOpened():
                self.camera_combo.addItem(f"Камера {i}", i)
                cap.release()
                cameras_found += 1

        if cameras_found == 0:
            self.camera_combo.addItem("Камеры не найдены", -1)

        # Устанавливаем первую камеру по умолчанию
        self.camera_combo.setCurrentIndex(0)
        self.camera_index = self.camera_combo.currentData()

    def start_camera(self):
        """Запускает камеру"""
        # Останавливаем предыдущую камеру
        if self.cap:
            self.cap.release()

        # Получаем выбранный индекс камеры
        self.camera_index = self.camera_combo.currentData()

        # Если камеры нет, выходим
        if self.camera_index == -1 or not OPENCV_AVAILABLE:
            self.status_label.setText("❌ Камеры не доступны")
            return

        # Запускаем камеру
        self.cap = cv2.VideoCapture(self.camera_index)
        if not self.cap.isOpened():
            self.status_label.setText("❌ Не удалось открыть камеру")
            return

        # Запускаем таймер для обновления кадров
        self.timer.start(30)

    def update_frame(self):
        """Обновляет кадр с камеры"""
        if not self.cap or not self.cap.isOpened():
            return

        ret, frame = self.cap.read()
        if not ret:
            self.status_label.setText("⚠️ Ошибка получения кадра")
            return

        # Преобразуем кадр в формат, который может отобразить QLabel
        frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = frame.shape
        bytes_per_line = ch * w
        q_img = QImage(frame.data, w, h, bytes_per_line, QImage.Format_RGB888)
        pixmap = QPixmap.fromImage(q_img)

        # Масштабируем изображение
        max_width = self.video_label.width() - 20
        max_height = self.video_label.height() - 20
        pixmap = pixmap.scaled(
            max_width,
            max_height,
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation
        )

        self.video_label.setPixmap(pixmap)
        self.status_label.setText("Готов к съемке")

    def capture_image(self):
        """Делает снимок с камеры"""
        if not self.cap or not self.cap.isOpened() or not OPENCV_AVAILABLE:
            QMessageBox.warning(self, "Ошибка", "Камера не открыта")
            return

        ret, frame = self.cap.read()
        if not ret:
            QMessageBox.warning(self, "Ошибка", "Не удалось захватить кадр")
            return

        # Сохраняем изображение
        timestamp = int(time.time())
        img_dir = Path.home() / "OCR_Images"
        img_dir.mkdir(exist_ok=True)
        img_path = img_dir / f"cam_capture_{timestamp}.png"

        cv2.imwrite(str(img_path), frame)

        # Закрываем камеру и диалог
        self.cap.release()
        self.timer.stop()
        self.captured_image = str(img_path)
        self.accept()

    def closeEvent(self, event):
        """Обработка закрытия окна"""
        if self.cap:
            self.cap.release()
        self.timer.stop()
        event.accept()

    def get_captured_image(self):
        """Возвращает путь к захваченному изображению"""
        return self.captured_image


# ============ КЛАСС ДЛЯ ЗАХВАТА ЭКРАНА ============

class ScreenCaptureDialog(QDialog):
    """Диалог для захвата экрана"""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)

        screen = QGuiApplication.primaryScreen()
        screen_size = screen.size()
        self.setGeometry(0, 0, screen_size.width(), screen_size.height())

        self.start_pos = None
        self.end_pos = None
        self.selection_rect = None
        self.capture_mode = "full"
        self.selected_window = None

        self.status_label = QLabel("Нажмите Esc для отмены или кликните для подтверждения")
        self.status_label.setStyleSheet("""
            background-color: rgba(0, 0, 0, 220);
            color: white;
            font-size: 18px;
            font-weight: bold;
            padding: 18px 25px;
            border-radius: 10px;
            border: 2px solid #2196F3;
            margin: 30px;
            text-align: center;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.5);
        """)
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setWordWrap(True)
        self.status_label.setMinimumHeight(90)

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["Полный экран", "Вырезать элемент", "Окно приложения"])
        self.mode_combo.setCurrentIndex(0)
        self.mode_combo.currentIndexChanged.connect(self.on_mode_changed)
        self.mode_combo.setStyleSheet("""
            QComboBox {
                background-color: #2196F3;
                color: white;
                border: 2px solid #1976D2;
                border-radius: 5px;
                padding: 10px 15px;
                min-width: 200px;
                font-size: 14px;
                font-weight: bold;
            }
            QComboBox:hover {
                background-color: #1976D2;
            }
            QComboBox QAbstractItemView {
                background-color: white;
                color: black;
                selection-background-color: #2196F3;
                selection-color: white;
                border: 1px solid #2196F3;
            }
        """)

        controls_widget = QWidget()
        controls_widget.setStyleSheet("background-color: rgba(33, 150, 243, 230);")
        controls_layout = QHBoxLayout(controls_widget)
        controls_layout.setContentsMargins(30, 12, 30, 16)
        controls_layout.setSpacing(16)
        controls_layout.addWidget(QLabel("Режим захвата:"), 0, Qt.AlignVCenter)
        controls_layout.addWidget(self.mode_combo, 0, Qt.AlignVCenter)
        controls_layout.addStretch()

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)

        center_widget = QWidget()
        center_layout = QVBoxLayout(center_widget)
        center_layout.addStretch()
        center_layout.addWidget(self.status_label, 0, Qt.AlignCenter)
        center_layout.addStretch()
        main_layout.addWidget(center_widget, 1)
        main_layout.addWidget(controls_widget, 0)

        self.esc_shortcut = QShortcut(QKeySequence(Qt.Key_Escape), self)
        self.esc_shortcut.activated.connect(self.reject)

        self.on_mode_changed(0)
        self.show()
        self.raise_()
        self.activateWindow()
        QApplication.processEvents()

    def on_mode_changed(self, index):
        modes = ["full", "region", "window"]
        self.capture_mode = modes[index] if index < len(modes) else "full"
        self.selected_window = None
        self.start_pos = None
        self.end_pos = None
        self.selection_rect = None
        self.update()

        mode_info = {
            "full": "Полный экран - кликните для захвата всего экрана",
            "region": "Вырезать элемент - зажмите ЛКМ и выделите область",
            "window": "Окно приложения - кликните на нужном окне"
        }

        self.status_label.setText(
            "Нажмите Esc для отмены или кликните для подтверждения\n"
            f"Режим: {mode_info[self.capture_mode]}"
        )

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 150))

        if self.start_pos and self.end_pos and self.capture_mode == "region":
            x = min(self.start_pos.x(), self.end_pos.x())
            y = min(self.start_pos.y(), self.end_pos.y())
            width = abs(self.end_pos.x() - self.start_pos.x())
            height = abs(self.end_pos.y() - self.start_pos.y())

            painter.fillRect(x, y, width, height, QColor(255, 255, 255, 30))
            pen = QPen(QColor(255, 255, 255, 220), 3, Qt.DashLine)
            painter.setPen(pen)
            painter.drawRect(x, y, width, height)

            if width > 40 and height > 25:
                painter.setPen(QPen(QColor(255, 255, 255, 255), 2))
                painter.setFont(QFont("Segoe UI", 16, QFont.Bold))
                painter.drawText(x + 12, y + 30, f"{width} × {height} пикс")

    def mousePressEvent(self, event):
        pos = event.globalPosition().toPoint() if hasattr(event, 'globalPosition') else event.globalPos()

        if self.capture_mode == "region":
            self.start_pos = event.pos()
            self.end_pos = event.pos()
            self.update()
        elif self.capture_mode == "full":
            self.accept()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.capture_mode == "region" and self.start_pos:
            self.end_pos = event.pos()
            self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.capture_mode == "region" and self.start_pos and self.end_pos:
            width = abs(self.end_pos.x() - self.start_pos.x())
            height = abs(self.end_pos.y() - self.start_pos.y())
            if width > 25 and height > 20:
                self.accept()
            else:
                self.status_label.setText("Область слишком мала!\nВыделите область больше 25×20 пикселей")
        super().mouseReleaseEvent(event)

    def get_captured_image(self):
        screen = QGuiApplication.primaryScreen()

        if self.capture_mode == "full":
            return screen.grabWindow(0)
        elif self.capture_mode == "region" and self.start_pos and self.end_pos:
            x = min(self.start_pos.x(), self.end_pos.x())
            y = min(self.start_pos.y(), self.end_pos.y())
            width = abs(self.end_pos.x() - self.start_pos.x())
            height = abs(self.end_pos.y() - self.start_pos.y())

            if width < 25 or height < 20:
                return None

            return screen.grabWindow(0, x, y, width, height)

        return None


# ============ ОСНОВНОЙ КОД ПРИЛОЖЕНИЯ ============

class OCRWorker(QThread):
    finished = Signal(str)
    error = Signal(str)
    progress = Signal(int)

    def __init__(self, image_path, lang, enhance_enabled, contrast, sharpness):
        super().__init__()
        self.image_path = image_path
        self.lang = lang
        self.enhance_enabled = enhance_enabled
        self.contrast = contrast
        self.sharpness = sharpness

    def preprocess_image(self, img):
        if img.mode != 'RGB':
            img = img.convert('RGB')
        if self.enhance_enabled and self.contrast != 1.0:
            img = ImageEnhance.Contrast(img).enhance(self.contrast)
        if self.enhance_enabled and self.sharpness != 1.0:
            img = ImageEnhance.Sharpness(img).enhance(self.sharpness)
        img = img.convert('L')
        threshold = 180
        return img.point(lambda p: p > threshold and 255)

    def run(self):
        try:
            self.progress.emit(10)
            img = Image.open(self.image_path)
            self.progress.emit(30)

            if self.enhance_enabled:
                img = self.preprocess_image(img)
            self.progress.emit(60)

            text = pytesseract.image_to_string(img, lang=self.lang, config=r'--oem 3 --psm 6')
            self.progress.emit(100)
            self.finished.emit(text.strip())

        except Exception as e:
            self.error.emit(f"Ошибка: {str(e)}")


class OCRApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.current_image_path = None
        self.settings = QSettings("OCRApp", "OCRReader")
        self.available_languages = []
        self.init_ui()
        self.load_settings()
        self.load_available_languages()

        self.img_dir = Path.home() / "OCR_Images"
        self.img_dir.mkdir(exist_ok=True)

    def init_ui(self):
        self.setWindowTitle("📸 OCR Распознавание текста")
        self.resize(800, 600)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        tabs = QTabWidget()
        recognition_tab = self.create_recognition_tab()
        tabs.addTab(recognition_tab, "🔍 Распознавание")
        help_tab = self.create_help_tab()
        tabs.addTab(help_tab, "ℹ️ Инструкция")
        main_layout.addWidget(tabs)

        self.status_label = QLabel("Готов к работе")
        self.status_label.setStyleSheet("color: #666; padding: 5px; border-top: 1px solid #eee;")
        main_layout.addWidget(self.status_label)

    def create_recognition_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        image_group = QGroupBox("Изображение")
        image_layout = QVBoxLayout()

        self.image_display = QLabel("Выберите изображение для распознавания")
        self.image_display.setAlignment(Qt.AlignCenter)
        self.image_display.setMinimumHeight(260)
        self.image_display.setStyleSheet("""
            QLabel {
                border: 2px dashed #aaa;
                background-color: #f9f9f9;
                border-radius: 6px;
                font-size: 14px;
                color: #888;
                padding: 15px;
                font-family: "Segoe UI", Arial, sans-serif;
            }
        """)

        btn_layout = QHBoxLayout()
        self.select_btn = QPushButton("📂 Выбрать изображение")
        self.select_btn.clicked.connect(self.select_image)
        self.select_btn.setMinimumHeight(36)
        self.select_btn.setStyleSheet("""
            QPushButton {
                background-color: #2196F3;
                color: white;
                font-weight: bold;
                border-radius: 5px;
                font-size: 13px;
                padding: 6px 12px;
                font-family: "Segoe UI", Arial, sans-serif;
            }
            QPushButton:hover {
                background-color: #1976D2;
            }
        """)

        self.camera_btn = QPushButton("📷 Сделать снимок")
        self.camera_btn.clicked.connect(self.capture_from_camera)
        self.camera_btn.setMinimumHeight(36)
        self.camera_btn.setEnabled(OPENCV_AVAILABLE)
        if not OPENCV_AVAILABLE:
            self.camera_btn.setToolTip("Установите OpenCV: pip install opencv-python")
        self.camera_btn.setStyleSheet("""
            QPushButton {
                background-color: #2196F3;
                color: white;
                font-weight: bold;
                border-radius: 5px;
                font-size: 13px;
                padding: 6px 12px;
                font-family: "Segoe UI", Arial, sans-serif;
            }
            QPushButton:hover {
                background-color: #1976D2;
            }
            QPushButton:disabled {
                background-color: #cccccc;
                color: #888888;
            }
        """)

        self.screen_capture_btn = QPushButton("🖥️ Охват монитора")
        self.screen_capture_btn.clicked.connect(self.capture_screen)
        self.screen_capture_btn.setMinimumHeight(36)
        self.screen_capture_btn.setStyleSheet("""
            QPushButton {
                background-color: #2196F3;
                color: white;
                font-weight: bold;
                border-radius: 5px;
                font-size: 13px;
                padding: 6px 12px;
                font-family: "Segoe UI", Arial, sans-serif;
            }
            QPushButton:hover {
                background-color: #1976D2;
            }
        """)

        btn_layout.addWidget(self.select_btn)
        btn_layout.addWidget(self.camera_btn)
        btn_layout.addWidget(self.screen_capture_btn)
        btn_layout.addStretch()

        image_layout.addWidget(self.image_display)
        image_layout.addLayout(btn_layout)
        image_group.setLayout(image_layout)
        layout.addWidget(image_group)

        settings_group = QGroupBox("Настройки распознавания")
        settings_layout = QVBoxLayout()

        lang_layout = QHBoxLayout()
        lang_layout.addWidget(QLabel("Язык распознавания:"), 0, Qt.AlignVCenter)
        self.lang_combo = QComboBox()
        self.lang_combo.setMinimumWidth(280)
        # ИСПРАВЛЕНИЕ: Добавлен стиль для черного текста в выпадающем списке
        self.lang_combo.setStyleSheet("""
            QComboBox {
                padding: 6px;
                border: 1px solid #ccc;
                border-radius: 4px;
                background-color: white;
                color: black;
                font-family: "Segoe UI", Arial, sans-serif;
            }
            QComboBox::drop-down {
                border: none;
                background: transparent;
            }
            QComboBox QAbstractItemView {
                background-color: white;
                color: black;
                selection-background-color: #2196F3;
                selection-color: white;
                border: 1px solid #ccc;
            }
        """)
        lang_layout.addWidget(self.lang_combo)
        lang_layout.addStretch()

        enhance_layout = QHBoxLayout()
        self.enhance_cb = QCheckBox("Улучшить изображение (контраст/резкость)")
        self.enhance_cb.setChecked(True)
        enhance_layout.addWidget(self.enhance_cb)

        enhance_layout.addWidget(QLabel("Контраст:"), 0, Qt.AlignVCenter)
        self.contrast_spin = QSpinBox()
        self.contrast_spin.setRange(50, 200)
        self.contrast_spin.setValue(120)
        self.contrast_spin.setSuffix("%")
        self.contrast_spin.setStyleSheet("""
            QSpinBox {
                padding: 4px;
                border: 1px solid #ccc;
                border-radius: 4px;
                font-family: "Segoe UI", Arial, sans-serif;
            }
        """)
        enhance_layout.addWidget(self.contrast_spin)

        enhance_layout.addWidget(QLabel("Резкость:"), 0, Qt.AlignVCenter)
        self.sharpness_spin = QSpinBox()
        self.sharpness_spin.setRange(50, 200)
        self.sharpness_spin.setValue(130)
        self.sharpness_spin.setSuffix("%")
        self.sharpness_spin.setStyleSheet("""
            QSpinBox {
                padding: 4px;
                border: 1px solid #ccc;
                border-radius: 4px;
                font-family: "Segoe UI", Arial, sans-serif;
            }
        """)
        enhance_layout.addWidget(self.sharpness_spin)

        enhance_layout.addStretch()

        settings_layout.addLayout(lang_layout)
        settings_layout.addLayout(enhance_layout)
        settings_group.setLayout(settings_layout)
        layout.addWidget(settings_group)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setFixedHeight(8)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                border: 1px solid #bbb;
                border-radius: 4px;
                background-color: #f0f0f0;
            }
            QProgressBar::chunk {
                background-color: #4CAF50;
                border-radius: 4px;
            }
        """)
        layout.addWidget(self.progress_bar)

        self.recognize_btn = QPushButton("🔍 Распознать текст")
        self.recognize_btn.setMinimumHeight(45)
        self.recognize_btn.setStyleSheet("""
            QPushButton {
                background-color: #2196F3;
                color: white;
                font-size: 16px;
                font-weight: bold;
                border-radius: 7px;
                font-family: "Segoe UI", Arial, sans-serif;
            }
            QPushButton:hover {
                background-color: #1976D2;
            }
            QPushButton:disabled {
                background-color: #cccccc;
            }
        """)
        self.recognize_btn.clicked.connect(self.start_recognition)
        self.recognize_btn.setEnabled(False)
        layout.addWidget(self.recognize_btn)

        result_group = QGroupBox("Результат распознавания")
        result_layout = QVBoxLayout()

        self.result_text = QTextEdit()
        self.result_text.setReadOnly(True)
        self.result_text.setFont(QFont("Segoe UI", 11))
        self.result_text.setPlaceholderText("Результат распознавания появится здесь...")
        self.result_text.setStyleSheet("""
            QTextEdit {
                border: 1px solid #ddd;
                border-radius: 5px;
                padding: 10px;
                background-color: #fcfcfc;
                font-size: 13px;
                font-family: "Segoe UI", Consolas, monospace;
            }
        """)

        action_layout = QHBoxLayout()
        self.copy_btn = QPushButton("📋 Копировать")
        self.copy_btn.clicked.connect(self.copy_result)
        self.copy_btn.setEnabled(False)
        self.copy_btn.setMinimumWidth(110)
        self.copy_btn.setStyleSheet("""
            QPushButton {
                background-color: #2196F3;
                color: white;
                border-radius: 5px;
                padding: 5px 10px;
                font-size: 12px;
                font-family: "Segoe UI", Arial, sans-serif;
            }
            QPushButton:hover {
                background-color: #1976D2;
            }
        """)

        self.save_btn = QPushButton("💾 Сохранить в файл")
        self.save_btn.clicked.connect(self.save_result)
        self.save_btn.setEnabled(False)
        self.save_btn.setMinimumWidth(130)
        self.save_btn.setStyleSheet("""
            QPushButton {
                background-color: #2196F3;
                color: white;
                border-radius: 5px;
                padding: 5px 10px;
                font-size: 12px;
                font-family: "Segoe UI", Arial, sans-serif;
            }
            QPushButton:hover {
                background-color: #1976D2;
            }
        """)

        self.clear_btn = QPushButton("🗑️ Очистить")
        self.clear_btn.clicked.connect(self.clear_result)
        self.clear_btn.setMinimumWidth(110)
        self.clear_btn.setStyleSheet("""
            QPushButton {
                background-color: #2196F3;
                color: white;
                border-radius: 5px;
                padding: 5px 10px;
                font-size: 12px;
                font-family: "Segoe UI", Arial, sans-serif;
            }
            QPushButton:hover {
                background-color: #1976D2;
            }
        """)

        action_layout.addWidget(self.copy_btn)
        action_layout.addWidget(self.save_btn)
        action_layout.addStretch()
        action_layout.addWidget(self.clear_btn)

        result_layout.addWidget(self.result_text)
        result_layout.addLayout(action_layout)
        result_group.setLayout(result_layout)
        layout.addWidget(result_group)

        layout.addStretch()
        return widget

    def create_help_tab(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setSpacing(16)
        content_layout.setContentsMargins(25, 25, 25, 25)

        title = QLabel("📖 Инструкция по использованию")
        title.setStyleSheet(
            "font-size: 24px; font-weight: bold; color: #2196F3; margin-bottom: 12px; font-family: 'Segoe UI', Arial, sans-serif;")
        title.setAlignment(Qt.AlignCenter)
        content_layout.addWidget(title)

        tess_status = QLabel()
        tess_status.setAlignment(Qt.AlignCenter)
        tess_status.setStyleSheet(
            "background-color: #e3f2fd; padding: 12px; border-radius: 6px; margin: 12px 0; border: 1px solid #bbdefb; font-family: 'Segoe UI', Arial, sans-serif;")
        try:
            version = pytesseract.get_tesseract_version()
            langs = pytesseract.get_languages()
            tess_status.setText(f"✅ Tesseract установлен: версия {version}<br>Доступно языков: {len(langs)}")
        except Exception as e:
            tess_status.setStyleSheet("background-color: #ffebee; color: #c62828; border: 1px solid #ffcdd2;")
            tess_status.setText(
                f"❌ Tesseract не найден: {str(e)}<br>Установите через: <a href='https://github.com/UB-Mannheim/tesseract/wiki'>ссылка для Windows</a>")
            tess_status.setOpenExternalLinks(True)
        content_layout.addWidget(tess_status)

        instructions = [
            ("1. Выберите изображение",
             "Нажмите кнопку «Выбрать изображение» и укажите файл с текстом (.jpg, .png, .bmp, .tiff)"),
            ("2. Выберите язык",
             "В выпадающем списке выберите язык текста на изображении. Для русского текста выберите «Русский (rus)»"),
            ("3. Настройте обработку",
             "Включите «Улучшить изображение» для повышения качества распознавания на нечётких фото."),
            ("4. Распознавайте текст", "Нажмите «Распознать текст». Процесс займёт несколько секунд."),
            ("5. Работа с результатом",
             "Скопируйте текст в буфер обмена или сохраните (.txt). Текст сохраняется в кодировке UTF-8")
        ]

        for title_text, desc in instructions:
            box = QGroupBox(title_text)
            box.setStyleSheet("""
                QGroupBox {
                    font-weight: bold;
                    color: #2196F3;
                    border: 2px solid #bbdefb;
                    border-radius: 7px;
                    margin-top: 12px;
                    padding-top: 15px;
                    background-color: #f5f9ff;
                    font-family: "Segoe UI", Arial, sans-serif;
                }
                QGroupBox::title {
                    subcontrol-origin: margin;
                    left: 12px;
                    padding: 0 6px;
                    background-color: #bbdefb;
                    border-radius: 4px;
                    font-family: "Segoe UI", Arial, sans-serif;
                }
            """)
            box_layout = QVBoxLayout()
            label = QLabel(desc)
            label.setWordWrap(True)
            label.setStyleSheet(
                "padding: 12px; font-size: 13px; line-height: 1.4; font-family: 'Segoe UI', Arial, sans-serif;")
            box_layout.addWidget(label)
            box.setLayout(box_layout)
            content_layout.addWidget(box)

        new_features = QGroupBox("✨ Новые функции")
        new_features.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                color: #2196F3;
                border: 2px solid #bbdefb;
                border-radius: 7px;
                margin-top: 12px;
                padding-top: 15px;
                background-color: #f5f9ff;
                font-family: "Segoe UI", Arial, sans-serif;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 6px;
                background-color: #bbdefb;
                border-radius: 4px;
                font-family: "Segoe UI", Arial, sans-serif;
            }
        """)
        new_features_layout = QVBoxLayout()

        camera_box = QGroupBox("Камера")
        camera_box.setStyleSheet("""
            QGroupBox {
                border: 1px solid #e0e0e0;
                border-radius: 5px;
                padding: 10px;
                margin: 6px 0;
                font-family: "Segoe UI", Arial, sans-serif;
            }
        """)
        camera_box_layout = QVBoxLayout()
        camera_box_layout.addWidget(QLabel("• Нажмите «Сделать снимок» для захвата изображения с камеры"))
        camera_box_layout.addWidget(QLabel("• Выберите камеру из выпадающего списка"))
        camera_box_layout.addWidget(QLabel("• Сфотографируйте и снимок сохранится в папку OCR_Images"))
        camera_box.setLayout(camera_box_layout)
        new_features_layout.addWidget(camera_box)

        screen_box = QGroupBox("Охват монитора")
        screen_box.setStyleSheet("""
            QGroupBox {
                border: 1px solid #e0e0e0;
                border-radius: 5px;
                padding: 10px;
                margin: 6px 0;
                font-family: "Segoe UI", Arial, sans-serif;
            }
        """)
        screen_box_layout = QVBoxLayout()
        screen_box_layout.addWidget(QLabel("• Нажмите «Охват монитора» для захвата экрана"))
        screen_box_layout.addWidget(QLabel("• Выберите режим:"))
        screen_box_layout.addWidget(QLabel("  - Полный экран"))
        screen_box_layout.addWidget(QLabel("  - Вырезать элемент (зажмите ЛКМ и выделите область)"))
        screen_box_layout.addWidget(QLabel("  - Окно приложения (кликните на нужном окне)"))
        screen_box_layout.addWidget(QLabel("• Снимок сохранится в папку OCR_Images"))
        screen_box.setLayout(screen_box_layout)
        new_features_layout.addWidget(screen_box)

        new_features.setLayout(new_features_layout)
        content_layout.addWidget(new_features)

        req_box = QGroupBox("⚙️ Требования к системе")
        req_box.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                color: #2196F3;
                border: 2px solid #bbdefb;
                border-radius: 7px;
                margin-top: 12px;
                padding-top: 15px;
                background-color: #f5f9ff;
                font-family: "Segoe UI", Arial, sans-serif;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 6px;
                background-color: #bbdefb;
                border-radius: 4px;
                font-family: "Segoe UI", Arial, sans-serif;
            }
        """)
        req_layout = QVBoxLayout()
        req_text = QLabel("""
<ul style="font-size: 13px; line-height: 1.4; font-family: 'Segoe UI', Arial, sans-serif;">
<li><b>Tesseract OCR</b> — основной движок распознавания (версия 5.0+)</li>
<li><b>Языковые пакеты</b> — для русского текста требуется пакет <code>rus</code></li>
<li><b>OpenCV</b> — для работы камеры (установите через: <code>pip install opencv-python</code>)</li>
<li><b>Поддерживаемые форматы</b> — JPG, PNG, BMP, TIFF, WEBP</li>
</ul>
        """)
        req_text.setWordWrap(True)
        req_text.setStyleSheet(
            "padding: 14px; background-color: #e8f5e9; border-radius: 5px; font-size: 13px; font-family: 'Segoe UI', Arial, sans-serif;")
        req_text.setTextFormat(Qt.RichText)
        req_layout.addWidget(req_text)
        req_box.setLayout(req_layout)
        content_layout.addWidget(req_box)

        content_layout.addStretch()
        scroll.setWidget(content)
        layout.addWidget(scroll)

        return widget

    def load_available_languages(self):
        try:
            langs = pytesseract.get_languages(config='')
            self.available_languages = langs

            lang_names = {
                'eng': 'Английский (English)',
                'rus': 'Русский (Russian)',
                'deu': 'Немецкий (German)',
                'fra': 'Французский (French)',
                'spa': 'Испанский (Spanish)',
                'ita': 'Итальянский (Italian)',
                'por': 'Португальский (Portuguese)',
                'chi_sim': 'Китайский упрощённый',
                'chi_tra': 'Китайский традиционный',
                'jpn': 'Японский (Japanese)',
                'kor': 'Корейский (Korean)',
                'ara': 'Арабский (Arabic)',
                'hin': 'Хинди (Hindi)',
                'ukr': 'Украинский (Ukrainian)',
                'bel': 'Белорусский (Belarusian)',
                'kaz': 'Казахский (Kazakh)',
                'heb': 'Иврит (Hebrew)',
                'tha': 'Тайский (Thai)',
                'vie': 'Вьетнамский (Vietnamese)',
                'nld': 'Голландский (Dutch)',
                'pol': 'Польский (Polish)',
                'ces': 'Чешский (Czech)',
                'tur': 'Турецкий (Turkish)'
            }

            self.lang_combo.clear()
            for lang in sorted(langs):
                display = lang_names.get(lang, f"{lang.capitalize()} ({lang})")
                self.lang_combo.addItem(display, lang)

            default_lang = self.settings.value("last_language", "rus")
            index = self.lang_combo.findData(default_lang)
            if index == -1:
                index = self.lang_combo.findData("eng")
            if index != -1:
                self.lang_combo.setCurrentIndex(index)

            self.status_label.setText(f"✅ Готов к работе | Языков: {len(langs)}")

        except Exception as e:
            error_msg = f"Не удалось загрузить языки Tesseract:\n{str(e)}"
            self.status_label.setText("⚠️ Tesseract не настроен")
            QMessageBox.warning(self, "Ошибка", error_msg)
            self.lang_combo.clear()
            self.lang_combo.addItems(["eng", "rus"])
            self.lang_combo.setCurrentIndex(0)

    def select_image(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Выберите изображение",
            self.settings.value("last_directory", str(Path.home())),
            "Изображения (*.png *.jpg *.jpeg *.bmp *.tiff *.tif *.webp);;Все файлы (*)"
        )
        if file_path:
            self.current_image_path = file_path
            self.settings.setValue("last_directory", str(Path(file_path).parent))
            self.display_image(file_path)
            self.recognize_btn.setEnabled(True)
            self.result_text.clear()
            self.copy_btn.setEnabled(False)
            self.save_btn.setEnabled(False)
            self.status_label.setText(f"📄 Выбрано: {Path(file_path).name}")

    def display_image(self, path):
        pixmap = QPixmap(path)
        if pixmap.isNull():
            self.image_display.setText("❌ Ошибка загрузки изображения")
            return

        max_width = self.image_display.width() - 20
        max_height = self.image_display.height() - 20
        pixmap = pixmap.scaled(
            max_width,
            max_height,
            Qt.KeepAspectRatio,
            Qt.SmoothTransformation
        )

        self.image_display.setPixmap(pixmap)
        self.image_display.setAlignment(Qt.AlignCenter)

    def capture_from_camera(self):
        if not OPENCV_AVAILABLE:
            QMessageBox.warning(
                self,
                "Ошибка",
                "Библиотека OpenCV не установлена.\n\n"
                "Установите её командой:\n"
                "pip install opencv-python"
            )
            return

        dialog = CameraCaptureDialog(self)
        if dialog.exec() == QDialog.Accepted:
            img_path = dialog.get_captured_image()
            if img_path and os.path.exists(img_path):
                self.current_image_path = img_path
                self.display_image(img_path)
                self.recognize_btn.setEnabled(True)
                self.status_label.setText(f"📸 Снимок сохранен: {Path(img_path).name}")
            else:
                QMessageBox.warning(self, "Ошибка", "Не удалось получить снимок")

    def capture_screen(self):
        dialog = ScreenCaptureDialog(self)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        QApplication.processEvents()

        if dialog.exec() == QDialog.Accepted:
            pixmap = dialog.get_captured_image()
            if pixmap and not pixmap.isNull():
                timestamp = int(time.time())
                img_path = self.img_dir / f"screen_capture_{timestamp}.png"
                pixmap.save(str(img_path))

                self.current_image_path = str(img_path)
                self.display_image(str(img_path))
                self.recognize_btn.setEnabled(True)
                self.status_label.setText(f"🖥️ Снимок экрана сохранен: {Path(img_path).name}")
            else:
                QMessageBox.warning(self, "Ошибка", "Не удалось захватить экран")

    def start_recognition(self):
        if not self.current_image_path:
            QMessageBox.warning(self, "Ошибка", "Сначала выберите изображение")
            return

        lang_code = self.lang_combo.currentData()
        if not lang_code:
            lang_code = self.lang_combo.currentText().split()[-1].strip('()')

        self.settings.setValue("last_language", lang_code)
        self.settings.setValue("enhance_enabled", self.enhance_cb.isChecked())
        self.settings.setValue("contrast", self.contrast_spin.value())
        self.settings.setValue("sharpness", self.sharpness_spin.value())

        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.recognize_btn.setEnabled(False)
        self.select_btn.setEnabled(False)
        self.lang_combo.setEnabled(False)
        self.status_label.setText("🔄 Распознавание текста...")

        self.worker = OCRWorker(
            self.current_image_path,
            lang_code,
            self.enhance_cb.isChecked(),
            self.contrast_spin.value() / 100.0,
            self.sharpness_spin.value() / 100.0
        )
        self.worker.finished.connect(self.on_recognition_finished)
        self.worker.error.connect(self.on_recognition_error)
        self.worker.progress.connect(self.progress_bar.setValue)
        self.worker.finished.connect(self.cleanup_ui)
        self.worker.error.connect(self.cleanup_ui)
        self.worker.start()

    def cleanup_ui(self):
        self.progress_bar.setVisible(False)
        self.recognize_btn.setEnabled(True)
        self.select_btn.setEnabled(True)
        self.lang_combo.setEnabled(True)

    def on_recognition_finished(self, text):
        self.result_text.setText(text if text.strip() else "Текст не обнаружен")
        self.copy_btn.setEnabled(bool(text.strip()))
        self.save_btn.setEnabled(bool(text.strip()))

        if text.strip():
            word_count = len(text.split())
            char_count = len(text)
            self.status_label.setText(f"✅ Распознано: {word_count} слов, {char_count} символов")
            self.result_text.verticalScrollBar().setValue(0)
        else:
            self.status_label.setText("⚠️ Текст не найден на изображении")
            QMessageBox.information(
                self,
                "Результат",
                "Текст на изображении не обнаружен.\n"
                "Попробуйте:\n"
                "• Улучшить качество изображения\n"
                "• Увеличить контраст/резкость\n"
                "• Выбрать другой язык распознавания"
            )

    def on_recognition_error(self, error_msg):
        self.result_text.setText(f"❌ Ошибка:\n{error_msg}")
        self.status_label.setText("❌ Ошибка распознавания")
        QMessageBox.critical(self, "Ошибка распознавания", error_msg)

    def copy_result(self):
        text = self.result_text.toPlainText()
        if text and not text.startswith("❌ Ошибка"):
            clipboard = QApplication.clipboard()
            clipboard.setText(text)
            self.status_label.setText("✅ Текст скопирован в буфер обмена")
            original_text = self.copy_btn.text()
            self.copy_btn.setText("✓ Скопировано!")
            QTimer.singleShot(1500, lambda: self.copy_btn.setText(original_text))

    def save_result(self):
        text = self.result_text.toPlainText()
        if not text or text.startswith("❌ Ошибка"):
            return

        default_name = "распознанный_текст.txt"
        if self.current_image_path:
            img_name = Path(self.current_image_path).stem
            default_name = f"{img_name}_текст.txt"

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Сохранить результат",
            str(Path.home() / default_name),
            "Текстовые файлы (*.txt);;Все файлы (*)"
        )
        if file_path:
            try:
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(text)
                self.status_label.setText(f"✅ Сохранено: {Path(file_path).name}")
                QMessageBox.information(self, "Успешно", f"Результат сохранён:\n{file_path}")
            except Exception as e:
                QMessageBox.critical(self, "Ошибка сохранения", f"Не удалось сохранить файл:\n{str(e)}")

    def clear_result(self):
        self.result_text.clear()
        self.copy_btn.setEnabled(False)
        self.save_btn.setEnabled(False)
        self.status_label.setText("Очистка выполнена")

    def load_settings(self):
        if self.settings.contains("enhance_enabled"):
            self.enhance_cb.setChecked(self.settings.value("enhance_enabled", True, type=bool))
        if self.settings.contains("contrast"):
            self.contrast_spin.setValue(self.settings.value("contrast", 120, type=int))
        if self.settings.contains("sharpness"):
            self.sharpness_spin.setValue(self.settings.value("sharpness", 130, type=int))

    def closeEvent(self, event):
        self.settings.setValue("window_size", self.size())
        self.settings.setValue("window_position", self.pos())
        super().closeEvent(event)


def check_tesseract_installed():
    try:
        version = pytesseract.get_tesseract_version()
        return True, version
    except pytesseract.pytesseract.TesseractNotFoundError as e:
        return False, str(e)
    except Exception as e:
        return False, f"Неизвестная ошибка: {str(e)}"


def main():
    app = QApplication(sys.argv)

    font = QFont("Segoe UI", 9)
    font.setStyleHint(QFont.SansSerif)
    app.setFont(font)

    app.setStyle("Fusion")

    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(248, 249, 250))
    palette.setColor(QPalette.WindowText, Qt.black)
    palette.setColor(QPalette.Base, Qt.white)
    palette.setColor(QPalette.AlternateBase, QColor(240, 242, 245))
    palette.setColor(QPalette.ToolTipBase, Qt.white)
    palette.setColor(QPalette.ToolTipText, Qt.black)
    palette.setColor(QPalette.Text, Qt.black)
    palette.setColor(QPalette.Button, QColor(235, 235, 235))
    palette.setColor(QPalette.ButtonText, Qt.black)
    palette.setColor(QPalette.BrightText, Qt.red)
    palette.setColor(QPalette.Highlight, QColor(33, 150, 243))
    palette.setColor(QPalette.HighlightedText, Qt.white)
    app.setPalette(palette)

    success, info = check_tesseract_installed()
    if not success:
        new_path = find_tesseract()
        if new_path:
            pytesseract.pytesseract.tesseract_cmd = new_path
            success, info = check_tesseract_installed()

        if not success:
            msg = QMessageBox()
            msg.setIcon(QMessageBox.Critical)
            msg.setWindowTitle("❌ Tesseract не найден")
            msg.setText("Tesseract OCR не установлен или не найден в системе!")
            msg.setInformativeText(
                "Варианты решения:\n\n"
                "1️⃣ Установите Tesseract:\n"
                "   • Windows: https://github.com/UB-Mannheim/tesseract/wiki\n"
                "   • Linux: sudo apt install tesseract-ocr tesseract-ocr-rus\n"
                "   • macOS: brew install tesseract tesseract-lang\n\n"
                "2️⃣ Укажите путь вручную через переменную окружения:\n"
                "   set TESSERACT_CMD=C:\\Program Files\\Tesseract-OCR\\tesseract.exe\n\n"
                f"Детали ошибки: {info}"
            )
            msg.setStandardButtons(QMessageBox.Ok | QMessageBox.Help)
            msg.setDefaultButton(QMessageBox.Ok)
            ret = msg.exec()
            if ret == QMessageBox.Help:
                from PySide6.QtGui import QDesktopServices
                QDesktopServices.openUrl("https://github.com/UB-Mannheim/tesseract/wiki")
            sys.exit(1)

    window = OCRApp()

    screen = QGuiApplication.primaryScreen()
    screen_size = screen.size()
    if screen_size.width() <= 1366:
        window.resize(750, 550)

    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()