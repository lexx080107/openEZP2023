from __future__ import annotations

import sys
import threading
import logging
import faulthandler
import os
import traceback
import subprocess
from pathlib import Path
try:
    import winreg
except ImportError:
    winreg = None

from PySide6.QtCore import QObject, QThread, Signal, Slot, Qt, QEvent, QPropertyAnimation, QEasingCurve, QTimer
from PySide6.QtGui import QAction, QFont, QColor, QIcon
from PySide6.QtWidgets import QGraphicsDropShadowEffect
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPushButton, QLineEdit, QComboBox, QTextEdit, QProgressBar,
    QFileDialog, QMessageBox, QCheckBox, QGroupBox, QSplitter, QStatusBar,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QStackedWidget
)

from protocol import load_chips, Programmer, CLOCKS
from usb_transport import USBTransport

# Write fatal/native crash diagnostics outside the PyInstaller bundle.
_diag_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "EZP2023-Native"
_diag_dir.mkdir(parents=True, exist_ok=True)
_diag_file = (_diag_dir / "diagnostics.log").open("a", encoding="utf-8", buffering=1)
logging.basicConfig(stream=_diag_file, level=logging.DEBUG,
                    format="%(asctime)s %(levelname)s %(threadName)s %(message)s")
faulthandler.enable(file=_diag_file, all_threads=True)
logging.info("===== EZP2023 Native start; Python=%s; executable=%s =====", sys.version, sys.executable)

APP_STYLE = """
QMainWindow, QWidget { background: #101722; color: #e6edf7; font-family: "Segoe UI"; font-size: 10pt; }
QLabel { color: #d7e0ee; }
QGroupBox { background: #172231; border: 1px solid #2b3b50; border-radius: 12px; margin-top: 14px; padding: 18px 12px 12px 12px; font-weight: 700; color: #f0f5fc; }
QGroupBox::title { subcontrol-origin: margin; left: 14px; padding: 0 7px; color: #8dbbff; }
QLineEdit, QComboBox, QTextEdit { background: #0c1420; color: #e8eef8; border: 1px solid #34465e; border-radius: 8px; padding: 9px 11px; selection-background-color: #3478d4; }
QLineEdit:focus, QComboBox:focus, QTextEdit:focus { border: 1px solid #55a1ff; }
QTableWidget { background: #0c1420; alternate-background-color: #111d2b; color: #e8eef8; border: 1px solid #34465e; border-radius: 8px; gridline-color: #2a3a50; selection-background-color: #285d9f; }
QHeaderView::section { background: #1b2b40; color: #c9d8ea; border: 0; border-right: 1px solid #2a3a50; border-bottom: 1px solid #34465e; padding: 6px; font-weight: 700; }
QTableWidget QTableCornerButton::section { background: #1b2b40; border: 0; }
QComboBox::drop-down { border: 0; width: 28px; }
QComboBox QAbstractItemView { background: #172231; color: #e8eef8; selection-background-color: #285d9f; border: 1px solid #34465e; }
QPushButton { color: #f7fbff; background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #3b82d6, stop:1 #245a9c); border: 1px solid #5597e2; border-bottom: 3px solid #173f70; border-radius: 9px; padding: 10px 15px; min-height: 20px; font-weight: 650; }
QPushButton:hover { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #5599eb, stop:1 #2d6db7); border-color: #80b7ff; }
QPushButton:pressed { background: #194879; border-top: 3px solid #12375d; border-bottom: 1px solid #5597e2; padding-top: 12px; padding-bottom: 8px; }
QPushButton:disabled { color: #748399; background: #263345; border: 1px solid #344256; }
QPushButton#dangerButton { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #d85b62, stop:1 #9f303c); border: 1px solid #ed8589; border-bottom: 3px solid #70232c; }
QPushButton#dangerButton:hover { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #ef7379, stop:1 #b83c48); }
QPushButton#dangerButton:pressed { background: #7e2630; }
QPushButton#successButton { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #28b889, stop:1 #14785f); border: 1px solid #54d6ad; border-bottom: 3px solid #0d5142; }
QPushButton#successButton:hover { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #42d4a7, stop:1 #1c9878); border-color: #83f0cc; }
QPushButton#successButton:pressed { background: #105b49; }
QPushButton#detectButton { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #38bde8, stop:1 #167da8); border: 1px solid #70ddfa; border-bottom: 3px solid #10516e; }
QPushButton#detectButton:hover { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #63d5f4, stop:1 #2399c8); }
QPushButton#readButton { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #4e9cf4, stop:1 #315fb9); border: 1px solid #83baff; border-bottom: 3px solid #1e3e7d; }
QPushButton#readButton:hover { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #72b4ff, stop:1 #3d78d8); }
QPushButton#checkButton { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #e7b64f, stop:1 #a66c20); border: 1px solid #ffdc83; border-bottom: 3px solid #704713; color: #20180b; }
QPushButton#checkButton:hover { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #ffcf69, stop:1 #c1842b); }
QPushButton#writeButton { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #a78bfa, stop:1 #6848bd); border: 1px solid #c8b7ff; border-bottom: 3px solid #39266f; }
QPushButton#writeButton:hover { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #bca8ff, stop:1 #8061d8); }
QPushButton#verifyButton { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #55c5a1, stop:1 #267c71); border: 1px solid #8ce2c5; border-bottom: 3px solid #164b47; }
QPushButton#verifyButton:hover { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #76dfba, stop:1 #32998b); }
QPushButton#driverButton { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #f0a85a, stop:1 #b9672b); border: 1px solid #ffd09a; border-bottom: 3px solid #713c20; color: #21150c; }
QPushButton#driverButton:hover { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #ffc27b, stop:1 #d17c3c); }
QPushButton#fileButton, QPushButton#mutedButton, QPushButton#cancelButton { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #56677f, stop:1 #34445a); border: 1px solid #8296b1; border-bottom: 3px solid #202c3c; }
QPushButton#fileButton:hover, QPushButton#mutedButton:hover, QPushButton#cancelButton:hover { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #7188a6, stop:1 #435a75); }
QPushButton#cancelButton:disabled { color: #748399; background: #263345; border: 1px solid #344256; }
/* Keep button labels readable even when an operation is unavailable. */
QPushButton:disabled { color: #e6edf7; background: #354357; border: 1px solid #64758c; border-bottom: 3px solid #263448; }
QPushButton#checkButton:disabled, QPushButton#driverButton:disabled { color: #f7fbff; }
QCheckBox { spacing: 9px; color: #cbd7e7; padding: 4px; }
QCheckBox::indicator { width: 17px; height: 17px; border-radius: 5px; background: #0c1420; border: 1px solid #52657e; }
QCheckBox::indicator:checked { background: #347ed0; border: 1px solid #69adff; }
QProgressBar { background: #0b1320; color: #eaf3ff; border: 1px solid #34465e; border-radius: 7px; text-align: center; min-height: 18px; font-weight: 700; }
QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #2878c8, stop:1 #55b4dc); border-radius: 6px; }
QSplitter::handle { background: #26364a; width: 3px; }
QStatusBar { background: #0b121c; color: #91a5bd; border-top: 1px solid #26364a; }
QScrollBar:vertical { background: #101722; width: 12px; margin: 2px; }
QScrollBar::handle:vertical { background: #3a4d65; border-radius: 5px; min-height: 25px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""
class ButtonFeedback(QObject):
    """Subtle depth response when a button is pressed and released."""
    def __init__(self, button):
        super().__init__(button)
        self.button = button
        self.shadow = QGraphicsDropShadowEffect(button)
        self.shadow.setColor(QColor(0, 0, 0, 105))
        self.shadow.setBlurRadius(15)
        self.shadow.setOffset(0, 4)
        button.setGraphicsEffect(self.shadow)
        button.installEventFilter(self)
        self.animation = None

    def _animate(self, blur, y):
        if self.animation:
            self.animation.stop()
        anim = QPropertyAnimation(self.shadow, b"blurRadius", self)
        anim.setDuration(110)
        anim.setStartValue(self.shadow.blurRadius())
        anim.setEndValue(blur)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.start()
        self.animation = anim
        self.shadow.setOffset(0, y)

    def eventFilter(self, obj, event):
        if obj is self.button and self.button.isEnabled():
            if event.type() == QEvent.Type.MouseButtonPress:
                self._animate(7, 1)
            elif event.type() in (QEvent.Type.MouseButtonRelease, QEvent.Type.Leave):
                self._animate(15, 4)
        return False


class Worker(QObject):
    progress=Signal(int,int)
    stage=Signal(str)
    done=Signal(object)
    failed=Signal(str)
    def __init__(self,fn):
        super().__init__();self.fn=fn
    def run(self):
        logging.info("Worker started")
        try:
            result=self.fn()
            logging.info("Worker completed")
            self.done.emit(result)
        except Exception as e:
            logging.exception("Worker failed")
            self.failed.emit(str(e))

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("EZP2023+ LITE by vovkazmey @2026")
        self.resize(1240,820)
        self.setMinimumSize(1040,700)
        self.chips=load_chips()
        self.filtered=self.chips[:]
        self.transport=None
        self.programmer=None
        self.selected=None
        self.file_data=None
        self._showing_erased_flash=False
        self.file_name=""
        self.hex_offset=0
        self.hex_page_size=4096
        self._hex_editing=False
        self.cancel_event=threading.Event()
        self.worker_thread=None
        self.worker=None
        self._active_label=""
        self._driver_process=None
        self._driver_poll_timer=QTimer(self)
        self._driver_poll_timer.setInterval(1200)
        self._driver_poll_timer.timeout.connect(self._poll_driver_installer)
        self._build()
        self._button_feedback = [ButtonFeedback(b) for b in self.findChildren(QPushButton)]
        self.refresh_driver_status()
        self._filter_chips()
        self._log(f"База микросхем загружена: {len(self.chips)} записей.")
        self._log("Нативная версия. Подключите EZP2023+ с драйвером WinUSB.")

    def _build(self):
        root=QWidget(); self.setCentralWidget(root); outer=QVBoxLayout(root)
        outer.setContentsMargins(22,18,22,18); outer.setSpacing(16)
        top=QHBoxLayout(); top.setSpacing(10)
        brand_block=QVBoxLayout()
        brand_block.setSpacing(2)
        brand=QLabel("EZP2023+")
        brand.setStyleSheet("font-size:18pt;font-weight:800;color:#f4f8ff;letter-spacing:1px;padding:2px 8px")
        brand_note=QLabel("Сборка на основе открытых исходных кодов и наработок сообщества по модификации ПО программатора EZP2023+.")
        brand_note.setStyleSheet("font-size:9pt;color:#8fa8c4;padding:0 9px 3px 9px")
        brand_note.setWordWrap(True)
        brand_block.addWidget(brand)
        brand_block.addWidget(brand_note)
        top.addLayout(brand_block,1)
        top.addStretch()
        outer.addLayout(top)
        split=QSplitter(Qt.Horizontal)
        split.setHandleWidth(0)
        split.setChildrenCollapsible(False)
        outer.addWidget(split,1)

        left=QWidget();lv=QVBoxLayout(left);lv.setContentsMargins(12,12,12,12);lv.setSpacing(12)
        lv.addWidget(QLabel("Поиск микросхемы"))
        self.search=QLineEdit();self.search.setPlaceholderText("Производитель, модель, JEDEC или тип…")
        self.search.textChanged.connect(self._filter_chips);lv.addWidget(self.search)
        self.chip_list=QComboBox();self.chip_list.setMaxVisibleItems(24);self.chip_list.currentIndexChanged.connect(self._chip_changed);lv.addWidget(self.chip_list)
        self.chip_info=QTextEdit();self.chip_info.setReadOnly(True);self.chip_info.setMaximumHeight(175);lv.addWidget(self.chip_info)
        self.clock=QComboBox();self.clock.addItems(CLOCKS);lv.addWidget(QLabel("Частота SPI"));lv.addWidget(self.clock)
        operation_progress_box=QGroupBox("Выполнение операции")
        operation_progress_layout=QVBoxLayout(operation_progress_box)
        self.progress=QProgressBar()
        self.progress.setRange(0,100)
        self.progress.setValue(0)
        operation_progress_layout.addWidget(self.progress)
        self.operation_stage=QLabel("Ожидание операции")
        self.operation_stage.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.operation_stage.setStyleSheet("color:#9fb4ce;font-weight:650;padding:3px 4px")
        operation_progress_layout.addWidget(self.operation_stage)
        lv.addWidget(operation_progress_box)
        lv.addStretch()

        programmer_box=QGroupBox("Программатор")
        programmer_layout=QVBoxLayout(programmer_box)
        self.status=QLabel("● Не подключён")
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(36)
        self.status.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.status.setStyleSheet("font-weight:700;color:#f0b45b;background:#332719;border:1px solid #75542b;border-radius:10px;padding:7px 12px")
        programmer_layout.addWidget(self.status)
        programmer_buttons=QHBoxLayout()
        self.connect_btn=QPushButton("Подключить");self.connect_btn.setObjectName("successButton")
        self.disconnect_btn=QPushButton("Отключить");self.disconnect_btn.setObjectName("mutedButton");self.disconnect_btn.setEnabled(False)
        self.connect_btn.clicked.connect(self.connect_device)
        self.disconnect_btn.clicked.connect(self.disconnect_device)
        programmer_buttons.addWidget(self.connect_btn);programmer_buttons.addWidget(self.disconnect_btn)
        programmer_layout.addLayout(programmer_buttons)
        lv.addWidget(programmer_box)

        driver_box=QGroupBox("Драйвер")
        driver_layout=QVBoxLayout(driver_box)
        self.driver_status=QLabel("● Проверка драйвера…")
        self.driver_status.setWordWrap(True)
        self.driver_status.setMinimumHeight(36)
        self.driver_status.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.driver_status.setStyleSheet("font-weight:700;color:#f0b45b;background:#332719;border:1px solid #75542b;border-radius:10px;padding:7px 10px")
        driver_layout.addWidget(self.driver_status)
        self.driver_install_btn=QPushButton("Установить драйвер");self.driver_install_btn.setObjectName("driverButton")
        self.driver_install_btn.clicked.connect(self.install_driver)
        driver_layout.addWidget(self.driver_install_btn)
        self.driver_progress=QProgressBar()
        self.driver_progress.setRange(0,0)
        self.driver_progress.setTextVisible(False)
        self.driver_progress.setFixedHeight(8)
        self.driver_progress.hide()
        driver_layout.addWidget(self.driver_progress)
        lv.addWidget(driver_box)
        split.addWidget(left)

        right=QWidget();rv=QVBoxLayout(right);rv.setContentsMargins(12,12,12,12);rv.setSpacing(11)
        ops=QGroupBox("Операции");grid=QGridLayout(ops)
        grid.setContentsMargins(14, 18, 14, 14)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(16)
        for column in range(3):
            grid.setColumnStretch(column, 1)
        self.detect_btn=QPushButton("Определить микросхему");self.detect_btn.setObjectName("detectButton")
        self.read_btn=QPushButton("Считать");self.read_btn.setObjectName("readButton")
        self.erase_btn=QPushButton("Стереть");self.erase_btn.setObjectName("dangerButton")
        self.blank_btn=QPushButton("Проверить пустоту");self.blank_btn.setObjectName("checkButton")
        self.write_btn=QPushButton("Записать");self.write_btn.setObjectName("writeButton")
        self.verify_btn=QPushButton("Сверить");self.verify_btn.setObjectName("verifyButton")
        self.cancel_btn=QPushButton("Отменить операцию");self.cancel_btn.setObjectName("cancelButton");self.cancel_btn.setEnabled(False)
        self.open_btn=QPushButton("Открыть файл BIN");self.open_btn.setObjectName("fileButton")
        self.save_btn=QPushButton("Сохранить файл BIN");self.save_btn.setObjectName("successButton");self.save_btn.setEnabled(False)
        self.open_btn.clicked.connect(self.open_bin);self.save_btn.clicked.connect(self.save_bin)
        operation_buttons=(
            (self.detect_btn,0,0),(self.read_btn,0,1),(self.erase_btn,0,2),
            (self.blank_btn,1,0),(self.write_btn,1,1),(self.verify_btn,1,2),
            (self.cancel_btn,2,0),(self.open_btn,2,1),(self.save_btn,2,2)
        )
        for button,row,column in operation_buttons:
            grid.addWidget(button,row,column)
        rv.addWidget(ops)
        self.erase_before=QCheckBox("Стереть перед записью");self.erase_before.setChecked(True)
        self.verify_after=QCheckBox("Проверить после записи");self.verify_after.setChecked(True)
        opts=QHBoxLayout();opts.addWidget(self.erase_before);opts.addWidget(self.verify_after);opts.addStretch();rv.addLayout(opts)
        self.file_label=QLabel("Файл не выбран")
        self.file_label.setMaximumWidth(280)
        self.file_label.setToolTip("Текущий BIN-файл или считанный дамп")
        hex_title=QHBoxLayout()
        hex_title.addWidget(QLabel("Просмотр HEX / данные файла"))
        hex_title.addWidget(self.file_label)
        hex_title.addStretch()
        self.hex_mode_btn=QPushButton("HEX-таблица");self.hex_mode_btn.setObjectName("mutedButton")
        self.hex_mode_btn.setFixedWidth(132)
        self.hex_mode_btn.setEnabled(False)
        self.hex_edit_btn=QPushButton("Править");self.hex_edit_btn.setObjectName("writeButton")
        self.hex_edit_btn.setFixedWidth(96)
        self.hex_edit_btn.setEnabled(False)
        self.hex_cancel_btn=QPushButton("Отмена");self.hex_cancel_btn.setObjectName("cancelButton")
        self.hex_cancel_btn.setFixedWidth(84)
        self.hex_cancel_btn.setVisible(False)
        rv.addLayout(hex_title)
        hex_nav=QHBoxLayout()
        self.hex_offset_edit=QLineEdit("00000000")
        self.hex_offset_edit.setPlaceholderText("Адрес HEX")
        self.hex_offset_edit.setFixedWidth(108)
        self.hex_go_btn=QPushButton("Перейти");self.hex_go_btn.setObjectName("mutedButton")
        self.hex_go_btn.setFixedWidth(96)
        self.hex_prev_btn=QPushButton("◀ Назад");self.hex_prev_btn.setObjectName("mutedButton")
        self.hex_prev_btn.setFixedWidth(100)
        self.hex_next_btn=QPushButton("Вперёд ▶");self.hex_next_btn.setObjectName("mutedButton")
        self.hex_next_btn.setFixedWidth(104)
        self.hex_page_label=QLabel("Нет данных")
        self.hex_page_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.hex_page_label.setMaximumWidth(210)
        hex_nav.addWidget(QLabel("Адрес:"));hex_nav.addWidget(self.hex_offset_edit)
        hex_nav.addWidget(self.hex_go_btn);hex_nav.addWidget(self.hex_prev_btn)
        hex_nav.addWidget(self.hex_next_btn)
        hex_nav.addWidget(self.hex_mode_btn)
        hex_nav.addWidget(self.hex_edit_btn)
        hex_nav.addWidget(self.hex_cancel_btn)
        hex_nav.addStretch(1)
        rv.addLayout(hex_nav)
        hex_search=QHBoxLayout()
        self.hex_search_edit=QLineEdit()
        self.hex_search_edit.setPlaceholderText("Поиск байтов, HEX: например DE AD BE EF")
        self.hex_find_btn=QPushButton("Найти далее");self.hex_find_btn.setObjectName("fileButton")
        self.hex_search_status=QLabel("")
        hex_search.addWidget(self.hex_search_edit,1);hex_search.addWidget(self.hex_find_btn)
        hex_search.addWidget(self.hex_search_status)
        hex_search.addWidget(self.hex_page_label)
        rv.addLayout(hex_search)
        self.hex_stack=QStackedWidget()
        self.hex_view=QTextEdit();self.hex_view.setReadOnly(True);self.hex_view.setFont(QFont("Consolas",9))
        self.hex_table=QTableWidget()
        self.hex_table.setColumnCount(18)
        self.hex_table.setHorizontalHeaderLabels(["Адрес"]+[f"{i:02X}" for i in range(16)]+["ASCII"])
        self.hex_table.verticalHeader().setVisible(False)
        self.hex_table.setAlternatingRowColors(True)
        self.hex_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
        self.hex_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.hex_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.hex_table.setStyleSheet("""
            QTableWidget QLineEdit {
                padding: 0px 1px;
                margin: 0px;
                min-width: 0px;
                border: 1px solid #55a1ff;
                border-radius: 2px;
                font-family: Consolas;
                font-size: 10pt;
                qproperty-alignment: AlignCenter;
            }
        """)
        self.hex_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.hex_table.setColumnWidth(0,105)
        for column in range(1,17): self.hex_table.setColumnWidth(column,43)
        self.hex_table.setColumnWidth(17,145)
        self.hex_table.verticalHeader().setDefaultSectionSize(25)
        self.hex_stack.addWidget(self.hex_view)
        self.hex_stack.addWidget(self.hex_table)
        rv.addWidget(self.hex_stack,1)
        self.hex_mode_btn.clicked.connect(self._toggle_hex_view)
        self.hex_edit_btn.clicked.connect(self._toggle_hex_edit)
        self.hex_cancel_btn.clicked.connect(self._cancel_hex_edit)
        self.hex_go_btn.clicked.connect(self._hex_go)
        self.hex_offset_edit.returnPressed.connect(self._hex_go)
        self.hex_prev_btn.clicked.connect(self._hex_prev)
        self.hex_next_btn.clicked.connect(self._hex_next)
        self.hex_find_btn.clicked.connect(self._hex_find)
        self.hex_search_edit.returnPressed.connect(self._hex_find)
        rv.addWidget(QLabel("Журнал"))
        self.log_view=QTextEdit();self.log_view.setReadOnly(True);self.log_view.setMaximumHeight(145);rv.addWidget(self.log_view)
        split.addWidget(right)
        split.setStretchFactor(0,1)
        split.setStretchFactor(1,1)
        split.setSizes([1,1])
        self.setStatusBar(QStatusBar())
        self.detect_btn.clicked.connect(self.detect);self.read_btn.clicked.connect(self.read_chip)
        self.erase_btn.clicked.connect(self.erase_chip);self.blank_btn.clicked.connect(self.blank_check)
        self.write_btn.clicked.connect(self.write_chip);self.verify_btn.clicked.connect(self.verify_chip)
        self.cancel_btn.clicked.connect(self.cancel_operation)
        self._set_operation_buttons(False)

    def _log(self,msg):
        self.log_view.append(msg)
        self.statusBar().showMessage(msg,8000)

    def _filter_chips(self):
        q=self.search.text().strip().casefold()
        old=self.selected.index if self.selected else None
        self.filtered=[c for c in self.chips if not q or q in " ".join((c.type,c.vendor,c.model,f"{c.jedec:06X}")).casefold()]
        self.chip_list.blockSignals(True);self.chip_list.clear()
        for c in self.filtered[:1200]:
            self.chip_list.addItem(f"{c.vendor} {c.model}",c.index)
        if old is not None:
            idx=next((i for i,c in enumerate(self.filtered) if c.index==old),-1)
            if idx>=0:self.chip_list.setCurrentIndex(idx)
        self.chip_list.blockSignals(False)
        self._chip_changed(self.chip_list.currentIndex())

    def _chip_changed(self,index):
        if index<0 or index>=len(self.filtered):self.selected=None;self.chip_info.clear();return
        c=self.filtered[index];self.selected=c
        self.chip_info.setPlainText(
            f"{c.type}\n{c.vendor} {c.model}\nJEDEC: {c.jedec:06X}\n"
            f"Объём: {c.size:,} байт ({c.size/1024/1024:.2f} MiB)\n"
            f"Страница: {c.page} байт\nПротокол: {c.protocol_name}\n"
            f"Напряжение: {('1.8 V' if c.voltage==1 else '5 V' if c.voltage==2 else '3.3 V')}\n"
            f"Время ожидания: {c.timing}\n"
            f"{'⚠ НУЖЕН АДАПТЕР 1.8 В' if c.needs_18v else ''}")
        if c.needs_18v:self.chip_info.setStyleSheet("color:#b45309;font-weight:600")
        else:self.chip_info.setStyleSheet("")

    def _winusb_installed(self):
        """Return True only when the EZP2023+ is present and its active PnP node uses WinUSB.

        A stale Enum\\USB registry key is not proof that the driver is currently
        installed: Windows keeps those keys after a device is unplugged or its
        driver package is removed. Query the present PnP devices instead.
        """
        if winreg is None:
            return False
        # Get-PnpDevice -PresentOnly excludes stale, disconnected Enum registry
        # instances. Check the service on the actual EZP2023+ device/interface.
        script = r"""
$ErrorActionPreference = 'SilentlyContinue'
$devices = Get-PnpDevice -PresentOnly | Where-Object {
    $_.InstanceId -like 'USB\VID_1FC8&PID_310B*'
}
foreach ($device in $devices) {
    if ($device.Status -ne 'OK') { continue }
    $service = Get-PnpDeviceProperty -InstanceId $device.InstanceId -KeyName 'DEVPKEY_Device_Service'
    if ($service.Data -and ([string]$service.Data).Trim() -ieq 'WinUSB') {
        exit 0
    }
}
exit 1
"""
        try:
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=10, check=False,
                creationflags=creationflags
            )
            return result.returncode == 0
        except (OSError, subprocess.SubprocessError):
            logging.exception("Could not verify the active EZP2023+ WinUSB PnP binding")
            return False

    def refresh_driver_status(self):
        if winreg is None:
            self.driver_status.setText("● Только Windows")
            self.driver_status.setStyleSheet("font-weight:700;color:#f0b45b;background:#332719;border:1px solid #75542b;border-radius:10px;padding:7px 10px")
            return False
        installed = self._winusb_installed()
        if installed:
            self.driver_status.setText("● Драйвер WinUSB установлен")
            self.driver_status.setStyleSheet("font-weight:700;color:#70e0a1;background:#173328;border:1px solid #286747;border-radius:10px;padding:7px 10px")
            self.driver_install_btn.setText("Драйвер установлен")
        else:
            self.driver_status.setText("● Драйвер WinUSB не установлен")
            self.driver_status.setStyleSheet("font-weight:700;color:#f0b45b;background:#332719;border:1px solid #75542b;border-radius:10px;padding:7px 10px")
            self.driver_install_btn.setText("Установить драйвер")
        return installed

    def install_driver(self):
        if winreg is None:
            QMessageBox.information(self, "Драйвер WinUSB", "Установка драйвера доступна только в Windows.")
            return
        if self._winusb_installed():
            self.refresh_driver_status()
            QMessageBox.information(self, "Драйвер установлен", "Для EZP2023+ уже установлен драйвер WinUSB.")
            return
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        installer = base / "ezp-driver-installer.exe"
        if not installer.is_file():
            QMessageBox.critical(
                self, "Нет пакета драйвера",
                "Не найден встроенный установщик драйвера EZP2023+. "
                "Скачайте полный ZIP-дистрибутив или пересоберите программу."
            )
            return
        answer = QMessageBox.warning(
            self, "Установка драйвера WinUSB",
            "Подключённый программатор EZP2023+ (USB ID 1FC8:310B) будет настроен на WinUSB.\n\n"
            "Windows запросит разрешение администратора. Установка автоматически создаст и "
            "добавит пакет драйвера только для EZP2023+.\n\n"
            "ВНИМАНИЕ: если сейчас используется заводской драйвер, его замена может "
            "временно отключить заводскую программу EZP2023+.\n\n"
            "Продолжить?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            # Launch the native helper directly with the Windows "runas" verb.
            # SEE_MASK_NO_CONSOLE + SW_HIDE prevent a visible cmd/PowerShell window;
            # Windows still displays its normal UAC consent prompt when required.
            import ctypes
            from ctypes import wintypes

            class ShellExecuteInfo(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.DWORD),
                    ("fMask", wintypes.ULONG),
                    ("hwnd", wintypes.HWND),
                    ("lpVerb", wintypes.LPCWSTR),
                    ("lpFile", wintypes.LPCWSTR),
                    ("lpParameters", wintypes.LPCWSTR),
                    ("lpDirectory", wintypes.LPCWSTR),
                    ("nShow", ctypes.c_int),
                    ("hInstApp", wintypes.HINSTANCE),
                    ("lpIDList", ctypes.c_void_p),
                    ("lpClass", wintypes.LPCWSTR),
                    ("hkeyClass", ctypes.c_void_p),
                    ("dwHotKey", wintypes.DWORD),
                    ("hIconOrMonitor", ctypes.c_void_p),
                    ("hProcess", wintypes.HANDLE),
                ]

            shell32 = ctypes.WinDLL("shell32", use_last_error=True)
            shell_execute = shell32.ShellExecuteExW
            shell_execute.argtypes = [ctypes.POINTER(ShellExecuteInfo)]
            shell_execute.restype = wintypes.BOOL
            info = ShellExecuteInfo()
            info.cbSize = ctypes.sizeof(info)
            info.fMask = 0x00000040 | 0x00008000 | 0x00000400
            info.hwnd = int(self.winId())
            info.lpVerb = "runas"
            info.lpFile = str(installer)
            info.lpDirectory = str(installer.parent)
            info.nShow = 0  # SW_HIDE
            if not shell_execute(ctypes.byref(info)):
                error_code = ctypes.get_last_error()
                raise ctypes.WinError(error_code)

            self._driver_process = info.hProcess
            self.driver_install_btn.setEnabled(False)
            self.driver_progress.show()
            self.driver_status.setText("● Устанавливается WinUSB…")
            self.driver_status.setStyleSheet("font-weight:700;color:#8dbbff;background:#172b43;border:1px solid #345b83;border-radius:10px;padding:7px 10px")
            self._driver_poll_timer.start()
            self._log("Запущена автоматическая установка WinUSB для EZP2023+ (1FC8:310B).")
        except Exception as e:
            self._driver_process = None
            self._driver_poll_timer.stop()
            self.driver_progress.hide()
            self.driver_install_btn.setEnabled(True)
            QMessageBox.critical(self, "Не удалось запустить установщик", str(e))
            self._log(f"Ошибка запуска установщика драйвера: {e}")

    def _poll_driver_installer(self):
        if self._driver_process is None:
            return
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.WaitForSingleObject.restype = wintypes.DWORD
        kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel32.GetExitCodeProcess.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        wait_result = kernel32.WaitForSingleObject(self._driver_process, 0)
        if wait_result == 0x00000102:  # WAIT_TIMEOUT
            return
        return_code = -1
        if wait_result == 0:
            exit_code = wintypes.DWORD()
            if kernel32.GetExitCodeProcess(self._driver_process, ctypes.byref(exit_code)):
                return_code = int(exit_code.value)
            else:
                logging.error("GetExitCodeProcess failed: %s", ctypes.get_last_error())
        else:
            logging.error("WaitForSingleObject failed: %s", ctypes.get_last_error())
        kernel32.CloseHandle(self._driver_process)
        self._driver_process = None
        self._driver_poll_timer.stop()
        self.driver_progress.hide()
        self.driver_install_btn.setEnabled(True)
        if self.refresh_driver_status():
            self._log("Драйвер WinUSB успешно установлен для EZP2023+.")
            QMessageBox.information(
                self, "Готово",
                "Драйвер WinUSB установлен для EZP2023+. Если устройство не определилось сразу, "
                "отсоедините и снова подключите программатор."
            )
        else:
            self._log(f"Установка WinUSB не подтверждена (код установщика: {return_code}).")
            QMessageBox.warning(
                self, "Установка не подтверждена",
                "Windows не подтвердила привязку WinUSB к EZP2023+. "
                "Проверьте подключение программатора и разрешите запрос администратора. "
                "Подробности установки Windows находятся в C:\\Windows\\INF\\setupapi.dev.log."
            )

    def connect_device(self):
        try:
            self.transport=USBTransport.connect()
            self.programmer=Programmer(self.transport,clock=self.clock.currentIndex(),
                read_chunk=0)
            self.status.setText("● Подключён")
            self.status.setStyleSheet("font-weight:700;color:#70e0a1;background:#173328;border:1px solid #286747;border-radius:10px;padding:7px 12px")
            self.connect_btn.setEnabled(False);self.disconnect_btn.setEnabled(True)
            self._log(f"USB: {self.transport.product or 'устройство подключено'}")
            self._set_operation_buttons(False)
        except Exception as e:
            QMessageBox.critical(self,"Ошибка подключения",str(e));self._log(f"Ошибка USB: {e}")

    def disconnect_device(self):
        if self.transport:
            try:self.transport.close()
            except Exception as e:self._log(f"Отключение: {e}")
        self.transport=None;self.programmer=None
        self.status.setText("● Не подключён");self.status.setStyleSheet("font-weight:700;color:#f0b45b;background:#332719;border:1px solid #75542b;border-radius:10px;padding:7px 12px")
        self.connect_btn.setEnabled(True);self.disconnect_btn.setEnabled(False);self._set_operation_buttons(False);self._log("Программатор отключён.")

    def _set_operation_buttons(self,running):
        for b in (self.detect_btn,self.read_btn,self.erase_btn,self.blank_btn,self.write_btn,self.verify_btn,self.open_btn,self.chip_list,self.search):
            b.setEnabled(not running and (self.programmer is not None if b in (self.detect_btn,self.read_btn,self.erase_btn,self.blank_btn,self.write_btn,self.verify_btn) else True))
        self.save_btn.setEnabled(not running and self.file_data is not None)
        self.cancel_btn.setEnabled(running)
        self.connect_btn.setEnabled(not running and self.transport is None)
        self.disconnect_btn.setEnabled(not running and self.transport is not None)

    def _start(self,label,fn):
        if not self.programmer:
            QMessageBox.warning(self,"Нет подключения","Сначала подключите EZP2023+.");return
        if not self.selected:
            QMessageBox.warning(self,"Не выбрана микросхема","Выберите микросхему из базы.");return
        self.programmer.clock=self.clock.currentIndex()
        self.programmer.read_chunk=0
        self.cancel_event=threading.Event();self.progress.setValue(0)
        self._active_label=label
        stage_names={"Detect":"Определение микросхемы","Read":"Чтение","Erase":"Стирание","Blank check":"Проверка пустоты","Write":"Запись","Verify":"Верификация"}
        self._set_operation_stage(stage_names.get(label,label))
        self._log(label+"…");self._set_operation_buttons(True)
        self.worker_thread=QThread();self.worker=Worker(fn);self.worker.moveToThread(self.worker_thread)
        self.worker_thread.started.connect(self.worker.run)
        self.worker.progress.connect(self._progress)
        self.worker.stage.connect(self._set_operation_stage)
        # Connect to QObject slots, not context-less lambdas: UI work must run
        # on the GUI thread, never in the worker thread that emits these signals.
        self.worker.done.connect(self._on_worker_done, Qt.ConnectionType.QueuedConnection)
        self.worker.failed.connect(self._on_worker_failed, Qt.ConnectionType.QueuedConnection)
        self.worker.done.connect(self.worker_thread.quit);self.worker.failed.connect(self.worker_thread.quit)
        self.worker_thread.finished.connect(self.worker.deleteLater)
        self.worker_thread.finished.connect(self._thread_finished)
        self.worker_thread.start()

    def _set_operation_stage(self, text):
        self.operation_stage.setText(text)
        self.progress.setValue(0)

    def _progress(self,done,total):
        self.progress.setValue(int(done*100/total) if total else 0)
        self.statusBar().showMessage(f"{done:,} / {total:,} байт")

    @Slot(object)
    def _on_worker_done(self,result):
        self._operation_done(self._active_label,result)

    @Slot(str)
    def _on_worker_failed(self,error):
        self._operation_failed(self._active_label,error)

    def _operation_done(self,label,result):
        # Keep controls disabled until QThread.finished is delivered.
        self.progress.setValue(100)
        self._set_operation_stage("Операция завершена")
        if label=="Read":
            self.file_data=result;self.file_name=f"{self.selected.model}.bin"
            self._show_file();self.save_btn.setEnabled(True);self._log(f"Read завершён: {len(result):,} байт.")
            self.save_bin()
        elif label=="Erase":
            if self.selected and self.selected.protocol==0:
                self._show_erased_flash()
                self._log(f"Стирание подтверждено: вся память {self.selected.size:,} байт проверена, все значения — FF. Исходный BIN-файл сохранён.")
            else:
                self._log("Стирание завершено.")
        elif label=="Detect":
            bus={0:"Нет ответа",1:"SPI",2:"I²C",3:"Microwire"}.get(result["bus"],f"Bus {result['bus']}")
            self._log(f"Detect: {bus}; JEDEC {result['jedec']:06X}.")
            if result["jedec"]:
                matches=[c for c in self.chips if c.jedec==result["jedec"] and c.protocol==0]
                if matches:
                    self._log("Совпадения: "+", ".join(f"{c.vendor} {c.model}" for c in matches[:8]))
                    # Synchronize the chip selector with the first exact JEDEC match.
                    detected=matches[0]
                    self.search.setText(detected.model)
                    selected_index=next((i for i,c in enumerate(self.filtered) if c.index==detected.index),-1)
                    if selected_index>=0:
                        self.chip_list.setCurrentIndex(selected_index)
                        self._log(f"Выбрана микросхема: {detected.vendor} {detected.model}; объём {detected.size:,} байт.")
        elif label in ("Blank check","Verify"):
            if result<0:self._log(label+": успешно, несовпадений нет.")
            else:self._log(f"{label}: первое несовпадение по адресу 0x{result:X}.")
        else:self._log(label+" завершено.")
    def _operation_failed(self,label,error):
        self._set_operation_stage("Операция отменена" if "cancel" in error.lower() else "Ошибка операции")
        self._log(f"{label}: ОШИБКА: {error}")
        if "cancel" not in error.lower():QMessageBox.critical(self,label,str(error))

    @Slot()
    def _thread_finished(self):
        # Keep strong references to QThread/Worker until Qt confirms the
        # worker thread has stopped; dropping them from done/failed can abort
        # the process with "QThread: Destroyed while thread is still running".
        self.worker_thread=None
        self.worker=None
        self._set_operation_buttons(False)

    def _run_programmer(self,label,method,*args):
        def fn():
            self.programmer.progress=lambda d,t:self.worker.progress.emit(d,t)
            return getattr(self.programmer,method)(*args,self.cancel_event)
        self._start(label,fn)

    def detect(self):
        logging.info("Detect clicked; chip=%r; transport=%r", self.selected, self.transport)
        self._run_programmer("Detect","detect",self.selected)
    def read_chip(self):self._run_programmer("Read","read",self.selected)
    def erase_chip(self):
        if QMessageBox.question(self,"Подтверждение","Полностью стереть выбранную микросхему?")!=QMessageBox.Yes:return
        self._run_programmer("Erase","erase",self.selected)
    def blank_check(self):self._run_programmer("Blank check","blank_check",self.selected)
    def write_chip(self):
        if self.file_data is None:
            QMessageBox.warning(self,"Нет файла","Сначала откройте BIN-файл.");return
        if len(self.file_data)>self.selected.size:
            QMessageBox.warning(self,"Слишком большой файл","Файл больше объёма выбранной микросхемы.");return
        data=self.file_data
        def fn():
            self.programmer.progress=lambda d,t:self.worker.progress.emit(d,t)
            if self.erase_before.isChecked():
                self.worker.stage.emit("Стирание микросхемы")
                self.programmer.erase(self.selected,self.cancel_event)
            self.worker.stage.emit("Запись данных")
            self.programmer.write(self.selected,data,self.cancel_event)
            if self.verify_after.isChecked():
                self.worker.stage.emit("Верификация записанных данных")
                mismatch=self.programmer.verify(self.selected,data,self.cancel_event)
                if mismatch>=0:raise RuntimeError(f"Verify: несовпадение по адресу 0x{mismatch:X}")
            return None
        self._start("Write",fn)
    def verify_chip(self):
        if self.file_data is None:
            QMessageBox.warning(self,"Нет файла","Сначала откройте BIN-файл.");return
        self._run_programmer("Verify","verify",self.selected,self.file_data)

    def cancel_operation(self):
        self.cancel_event.set();self._log("Запрошена отмена операции…")

    def open_bin(self):
        path,_=QFileDialog.getOpenFileName(self,"Открыть BIN","","Binary files (*.bin *.rom *.hex);;All files (*)")
        if not path:return
        self.file_data=Path(path).read_bytes();self.file_name=Path(path).name;self._show_file()
        self.save_btn.setEnabled(True)
        self._log(f"Файл загружен: {self.file_name}, {len(self.file_data):,} байт.")
        if self.selected and len(self.file_data)>self.selected.size:self._log("ВНИМАНИЕ: файл больше выбранной микросхемы.")
        elif self.selected and len(self.file_data)<self.selected.size:self._log("Примечание: файл меньше полного объёма микросхемы.")

    def save_bin(self):
        if self.file_data is None:return
        path,_=QFileDialog.getSaveFileName(self,"Сохранить BIN",self.file_name or "dump.bin","Binary files (*.bin);;All files (*)")
        if not path:return
        Path(path).write_bytes(self.file_data);self._log(f"Сохранено: {path} ({len(self.file_data):,} байт).")

    def _show_file(self):
        self._showing_erased_flash=False
        if self.file_data is None:
            self.file_label.setText("Файл не выбран")
            self.save_btn.setEnabled(False)
            self.hex_view.clear()
            self.hex_table.setRowCount(0)
            self.hex_page_label.setText("Нет данных")
            self.hex_prev_btn.setEnabled(False)
            self.hex_next_btn.setEnabled(False)
            self.hex_edit_btn.setEnabled(False)
            self.hex_mode_btn.setEnabled(False)
            return
        self.file_label.setText(f"{self.file_name} · {len(self.file_data):,} байт")
        self.file_label.setToolTip(f"{self.file_name} · {len(self.file_data):,} байт")
        self.save_btn.setEnabled(True)
        total=len(self.file_data)
        self.hex_offset=max(0,min(self.hex_offset, max(0,total-1)))
        self.hex_offset=(self.hex_offset//self.hex_page_size)*self.hex_page_size
        end=min(total,self.hex_offset+self.hex_page_size)
        data=self.file_data[self.hex_offset:end]
        lines=[]
        for rel in range(0,len(data),16):
            chunk=data[rel:rel+16]
            hx=" ".join(f"{b:02X}" for b in chunk)
            asc="".join(chr(b) if 32<=b<127 else "." for b in chunk)
            lines.append(f"{self.hex_offset+rel:08X}  {hx:<47}  {asc}")
        self.hex_view.setPlainText("\n".join(lines))
        self._render_hex_table(data)
        self.hex_offset_edit.setText(f"{self.hex_offset:08X}")
        self.hex_page_label.setText(f"{self.hex_offset:08X}–{max(self.hex_offset,end-1):08X} / {total:08X}")
        self.hex_prev_btn.setEnabled(self.hex_offset>0 and not self._hex_editing)
        self.hex_next_btn.setEnabled(end<total and not self._hex_editing)
        self.hex_edit_btn.setEnabled(total>0)
        self.hex_mode_btn.setEnabled(not self._hex_editing)
        self.hex_offset_edit.setEnabled(not self._hex_editing)
        self.hex_go_btn.setEnabled(not self._hex_editing)
        self.hex_find_btn.setEnabled(not self._hex_editing)
        self.hex_search_edit.setEnabled(not self._hex_editing)

    def _show_erased_flash(self):
        """Show the verified erased SPI contents without destroying the loaded BIN buffer."""
        if not self.selected or self.selected.protocol!=0:
            return
        self._showing_erased_flash=True
        self.hex_offset=0
        data=bytes([0xFF])*min(self.hex_page_size,self.selected.size)
        lines=[]
        for rel in range(0,len(data),16):
            chunk=data[rel:rel+16]
            hx=" ".join(f"{b:02X}" for b in chunk)
            lines.append(f"{rel:08X}  {hx:<47}  {'.'*len(chunk)}")
        self.hex_view.setPlainText("\n".join(lines))
        self._render_hex_table(data)
        self.hex_offset_edit.setText("00000000")
        self.hex_page_label.setText(f"00000000–{max(0,len(data)-1):08X} / {self.selected.size:08X}")
        self.hex_prev_btn.setEnabled(False)
        self.hex_next_btn.setEnabled(False)
        self.hex_edit_btn.setEnabled(False)
        self.hex_mode_btn.setEnabled(True)
        self.hex_mode_btn.setText("HEX-таблица")
        self.hex_stack.setCurrentIndex(0)
        self.file_label.setText("Флэш стёрта — данные FF")
        self.file_label.setToolTip("Содержимое микросхемы после успешного стирания и полной проверки. Исходный BIN-файл сохранён.")
        self.save_btn.setEnabled(self.file_data is not None)

    def _render_hex_table(self, data):
        rows=(len(data)+15)//16
        self.hex_table.setRowCount(rows)
        for row in range(rows):
            row_start=row*16
            absolute_start=self.hex_offset+row_start
            address_item=QTableWidgetItem(f"{absolute_start:08X}")
            address_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.hex_table.setItem(row,0,address_item)
            chunk=data[row_start:row_start+16]
            for column in range(16):
                byte_index=row_start+column
                if byte_index<len(data):
                    value=data[byte_index]
                    item=QTableWidgetItem(f"{value:02X}")
                    item.setData(Qt.ItemDataRole.UserRole,self.hex_offset+byte_index)
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    flags=Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
                    if self._hex_editing:
                        flags|=Qt.ItemFlag.ItemIsEditable
                    item.setFlags(flags)
                else:
                    item=QTableWidgetItem("")
                    item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                self.hex_table.setItem(row,column+1,item)
            ascii_item=QTableWidgetItem("".join(chr(b) if 32<=b<127 else "." for b in chunk))
            ascii_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.hex_table.setItem(row,17,ascii_item)
        if self._hex_editing:
            self.hex_table.setEditTriggers(
                QAbstractItemView.EditTrigger.DoubleClicked |
                QAbstractItemView.EditTrigger.EditKeyPressed
            )
        else:
            self.hex_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)

    def _toggle_hex_view(self):
        if self._hex_editing or (self.file_data is None and not self._showing_erased_flash):
            return
        show_table=self.hex_stack.currentIndex()==0
        self.hex_stack.setCurrentIndex(1 if show_table else 0)
        self.hex_mode_btn.setText("HEX-текст" if show_table else "HEX-таблица")

    def _toggle_hex_edit(self):
        if self.file_data is None or not self.file_data:
            return
        if not self._hex_editing:
            self.hex_stack.setCurrentIndex(1)
            self.hex_mode_btn.setText("HEX-текст")
            self._hex_editing=True
            self._render_hex_table(self.file_data[self.hex_offset:min(len(self.file_data),self.hex_offset+self.hex_page_size)])
            self.hex_edit_btn.setText("Сохранить")
            self.hex_edit_btn.setObjectName("successButton")
            self.hex_edit_btn.style().unpolish(self.hex_edit_btn)
            self.hex_edit_btn.style().polish(self.hex_edit_btn)
            self.hex_cancel_btn.setVisible(True)
            self.hex_mode_btn.setEnabled(False)
            self.hex_offset_edit.setEnabled(False)
            self.hex_go_btn.setEnabled(False)
            self.hex_prev_btn.setEnabled(False)
            self.hex_next_btn.setEnabled(False)
            self.hex_find_btn.setEnabled(False)
            self.hex_search_edit.setEnabled(False)
            self._set_operation_buttons(True)
            self.cancel_btn.setEnabled(False)
            self.save_btn.setEnabled(False)
            self.statusBar().showMessage("Редактирование HEX: измените нужные байты и нажмите «Сохранить».",8000)
        else:
            self._apply_hex_edits()

    def _apply_hex_edits(self):
        updated=bytearray(self.file_data)
        changed=0
        for row in range(self.hex_table.rowCount()):
            for column in range(1,17):
                item=self.hex_table.item(row,column)
                if item is None:
                    continue
                absolute_offset=item.data(Qt.ItemDataRole.UserRole)
                if absolute_offset is None:
                    continue
                raw=item.text().strip()
                if len(raw)!=2 or any(ch not in "0123456789abcdefABCDEF" for ch in raw):
                    QMessageBox.warning(
                        self,"Некорректный байт",
                        f"В ячейке по адресу 0x{absolute_offset:08X} должно быть ровно два HEX-символа."
                    )
                    self.hex_table.setCurrentItem(item)
                    return
                value=int(raw,16)
                if updated[absolute_offset]!=value:
                    updated[absolute_offset]=value
                    changed+=1
        self.file_data=bytes(updated)
        self._hex_editing=False
        self.hex_edit_btn.setText("Править")
        self.hex_edit_btn.setObjectName("writeButton")
        self.hex_edit_btn.style().unpolish(self.hex_edit_btn)
        self.hex_edit_btn.style().polish(self.hex_edit_btn)
        self.hex_cancel_btn.setVisible(False)
        self.hex_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._set_operation_buttons(False)
        self.save_btn.setEnabled(self.file_data is not None)
        self._show_file()
        if changed:
            self._log(f"HEX: изменено байтов: {changed}. Изменения находятся в буфере; нажмите «Сохранить файл BIN» для записи в файл.")
        else:
            self._log("HEX: изменений нет.")

    def _cancel_hex_edit(self):
        if not self._hex_editing:
            return
        self._hex_editing=False
        self.hex_edit_btn.setText("Править")
        self.hex_edit_btn.setObjectName("writeButton")
        self.hex_edit_btn.style().unpolish(self.hex_edit_btn)
        self.hex_edit_btn.style().polish(self.hex_edit_btn)
        self.hex_cancel_btn.setVisible(False)
        self._set_operation_buttons(False)
        self.save_btn.setEnabled(self.file_data is not None)
        self._show_file()
        self._log("Редактирование HEX отменено; изменения отброшены.")

    def _hex_go(self):
        if self.file_data is None:return
        raw=self.hex_offset_edit.text().strip().lower().replace("0x","")
        try:
            offset=int(raw or "0",16)
        except ValueError:
            QMessageBox.warning(self,"Некорректный адрес","Введите адрес в HEX, например 1A0000.")
            return
        if offset<0 or offset>=len(self.file_data):
            QMessageBox.warning(self,"Адрес вне файла",f"Допустимый диапазон: 00000000–{len(self.file_data)-1:08X}.")
            return
        self.hex_offset=offset
        self._show_file()

    def _hex_prev(self):
        self.hex_offset=max(0,self.hex_offset-self.hex_page_size)
        self._show_file()

    def _hex_next(self):
        if self.file_data is None:return
        self.hex_offset=min(max(0,len(self.file_data)-1),self.hex_offset+self.hex_page_size)
        self._show_file()

    def _hex_find(self):
        if self.file_data is None:return
        try:
            needle=bytes.fromhex(self.hex_search_edit.text().strip())
        except ValueError:
            QMessageBox.warning(self,"Некорректный поиск","Введите байты в HEX, например DE AD BE EF.")
            return
        if not needle:
            QMessageBox.information(self,"Поиск","Введите последовательность байтов для поиска.")
            return
        start=self.hex_offset
        found=self.file_data.find(needle,start)
        if found<0 and start>0:
            found=self.file_data.find(needle,0,start)
            if found>=0:
                self.hex_search_status.setText("Поиск продолжен с начала")
        if found<0:
            self.hex_search_status.setText("Не найдено")
            return
        self.hex_offset=(found//self.hex_page_size)*self.hex_page_size
        self._show_file()
        self.hex_search_status.setText(f"Найдено: 0x{found:08X}")
        self.statusBar().showMessage(f"HEX: найдено {needle.hex(' ').upper()} по адресу 0x{found:08X}",8000)

    def closeEvent(self,event):
        self.cancel_event.set()
        if self.transport:
            try:self.transport.close()
            except Exception:pass
        event.accept()

def main():
    logging.info("Starting Qt application")
    app=QApplication(sys.argv)
    icon_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    app_icon = QIcon(str(icon_root / "EZP2023.ico"))
    app.setWindowIcon(app_icon)
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(APP_STYLE)
    w=MainWindow();w.showMaximized()
    sys.exit(app.exec())

if __name__=="__main__":main()
