from __future__ import annotations

import sys
import threading
import logging
import faulthandler
import os
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal, Slot, Qt
from PySide6.QtGui import QAction, QFont
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPushButton, QLineEdit, QComboBox, QTextEdit, QProgressBar,
    QFileDialog, QMessageBox, QCheckBox, QGroupBox, QSplitter, QStatusBar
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

class Worker(QObject):
    progress=Signal(int,int)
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
        self.setWindowTitle("EZP2023+ Native")
        self.resize(1180,780)
        self.chips=load_chips()
        self.filtered=self.chips[:]
        self.transport=None
        self.programmer=None
        self.selected=None
        self.file_data=None
        self.file_name=""
        self.cancel_event=threading.Event()
        self.worker_thread=None
        self.worker=None
        self._active_label=""
        self._build()
        self._filter_chips()
        self._log(f"База микросхем загружена: {len(self.chips)} записей.")
        self._log("Нативная версия. Подключите EZP2023+ с драйвером WinUSB.")

    def _build(self):
        root=QWidget(); self.setCentralWidget(root); outer=QVBoxLayout(root)
        top=QHBoxLayout()
        self.status=QLabel("Не подключён")
        self.status.setStyleSheet("font-weight:600;color:#b45309")
        self.connect_btn=QPushButton("Подключить программатор")
        self.disconnect_btn=QPushButton("Отключить");self.disconnect_btn.setEnabled(False)
        self.connect_btn.clicked.connect(self.connect_device)
        self.disconnect_btn.clicked.connect(self.disconnect_device)
        top.addWidget(QLabel("EZP2023+"));top.addStretch();top.addWidget(self.status);top.addWidget(self.connect_btn);top.addWidget(self.disconnect_btn)
        outer.addLayout(top)
        split=QSplitter(Qt.Horizontal);outer.addWidget(split,1)

        left=QWidget();lv=QVBoxLayout(left)
        lv.addWidget(QLabel("Поиск микросхемы"))
        self.search=QLineEdit();self.search.setPlaceholderText("Производитель, модель, JEDEC или тип…")
        self.search.textChanged.connect(self._filter_chips);lv.addWidget(self.search)
        self.chip_list=QComboBox();self.chip_list.setMaxVisibleItems(24);self.chip_list.currentIndexChanged.connect(self._chip_changed);lv.addWidget(self.chip_list)
        self.chip_info=QTextEdit();self.chip_info.setReadOnly(True);self.chip_info.setMaximumHeight(175);lv.addWidget(self.chip_info)
        self.clock=QComboBox();self.clock.addItems(CLOCKS);lv.addWidget(QLabel("Частота SPI"));lv.addWidget(self.clock)
        self.fast_read=QCheckBox("Чтение блоками по 64 КБ (экспериментально)")
        lv.addWidget(self.fast_read)
        warning=QLabel("ВНИМАНИЕ: микросхемам 1.8 В необходим адаптер 1.8 В.")
        warning.setWordWrap(True);warning.setStyleSheet("color:#b45309;font-weight:600")
        lv.addWidget(warning);lv.addStretch()
        split.addWidget(left)

        right=QWidget();rv=QVBoxLayout(right)
        ops=QGroupBox("Операции");grid=QGridLayout(ops)
        self.detect_btn=QPushButton("Detect")
        self.read_btn=QPushButton("Read")
        self.erase_btn=QPushButton("Erase")
        self.blank_btn=QPushButton("Blank check")
        self.write_btn=QPushButton("Write")
        self.verify_btn=QPushButton("Verify")
        self.cancel_btn=QPushButton("Отмена");self.cancel_btn.setEnabled(False)
        for i,b in enumerate((self.detect_btn,self.read_btn,self.erase_btn,self.blank_btn,self.write_btn,self.verify_btn,self.cancel_btn)):
            grid.addWidget(b,i//3,i%3)
        rv.addWidget(ops)
        self.erase_before=QCheckBox("Стереть перед записью");self.erase_before.setChecked(True)
        self.verify_after=QCheckBox("Проверить после записи");self.verify_after.setChecked(True)
        opts=QHBoxLayout();opts.addWidget(self.erase_before);opts.addWidget(self.verify_after);opts.addStretch();rv.addLayout(opts)
        self.file_label=QLabel("Файл не выбран")
        file_row=QHBoxLayout();self.open_btn=QPushButton("Открыть BIN");self.save_btn=QPushButton("Сохранить BIN")
        self.open_btn.clicked.connect(self.open_bin);self.save_btn.clicked.connect(self.save_bin)
        file_row.addWidget(self.open_btn);file_row.addWidget(self.save_btn);file_row.addWidget(self.file_label);rv.addLayout(file_row)
        self.progress=QProgressBar();self.progress.setRange(0,100);self.progress.setValue(0);rv.addWidget(self.progress)
        rv.addWidget(QLabel("HEX dump / данные файла"))
        self.hex_view=QTextEdit();self.hex_view.setReadOnly(True);self.hex_view.setFont(QFont("Consolas",9));rv.addWidget(self.hex_view,1)
        rv.addWidget(QLabel("Журнал"))
        self.log_view=QTextEdit();self.log_view.setReadOnly(True);self.log_view.setMaximumHeight(145);rv.addWidget(self.log_view)
        split.addWidget(right);split.setSizes([350,800])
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
            self.chip_list.addItem(f"{c.vendor} {c.model}  [{c.jedec:06X}]",c.index)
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
            f"Timing: {c.timing}\n"
            f"{'⚠ НУЖЕН АДАПТЕР 1.8 В' if c.needs_18v else ''}")
        if c.needs_18v:self.chip_info.setStyleSheet("color:#b45309;font-weight:600")
        else:self.chip_info.setStyleSheet("")

    def connect_device(self):
        try:
            self.transport=USBTransport.connect()
            self.programmer=Programmer(self.transport,clock=self.clock.currentIndex(),
                read_chunk=65536 if self.fast_read.isChecked() else 0)
            self.status.setText(f"Подключён · Rev {'B' if self.transport.rev else 'A'}")
            self.status.setStyleSheet("font-weight:600;color:#15803d")
            self.connect_btn.setEnabled(False);self.disconnect_btn.setEnabled(True)
            self._log(f"USB: {self.transport.product or 'неизвестная ревизия'}; Rev {'B' if self.transport.rev else 'A'}")
            self._set_operation_buttons(False)
        except Exception as e:
            QMessageBox.critical(self,"Ошибка подключения",str(e));self._log(f"Ошибка USB: {e}")

    def disconnect_device(self):
        if self.transport:
            try:self.transport.close()
            except Exception as e:self._log(f"Отключение: {e}")
        self.transport=None;self.programmer=None
        self.status.setText("Не подключён");self.status.setStyleSheet("font-weight:600;color:#b45309")
        self.connect_btn.setEnabled(True);self.disconnect_btn.setEnabled(False);self._set_operation_buttons(False);self._log("Программатор отключён.")

    def _set_operation_buttons(self,running):
        for b in (self.detect_btn,self.read_btn,self.erase_btn,self.blank_btn,self.write_btn,self.verify_btn,self.open_btn,self.chip_list,self.search):
            b.setEnabled(not running and (self.programmer is not None if b in (self.detect_btn,self.read_btn,self.erase_btn,self.blank_btn,self.write_btn,self.verify_btn) else True))
        self.cancel_btn.setEnabled(running)
        self.connect_btn.setEnabled(not running and self.transport is None)
        self.disconnect_btn.setEnabled(not running and self.transport is not None)

    def _start(self,label,fn):
        if not self.programmer:
            QMessageBox.warning(self,"Нет подключения","Сначала подключите EZP2023+.");return
        if not self.selected:
            QMessageBox.warning(self,"Не выбрана микросхема","Выберите микросхему из базы.");return
        self.programmer.clock=self.clock.currentIndex()
        self.programmer.read_chunk=65536 if self.fast_read.isChecked() else 0
        self.cancel_event=threading.Event();self.progress.setValue(0)
        self._active_label=label
        self._log(label+"…");self._set_operation_buttons(True)
        self.worker_thread=QThread();self.worker=Worker(fn);self.worker.moveToThread(self.worker_thread)
        self.worker_thread.started.connect(self.worker.run)
        self.worker.progress.connect(self._progress)
        # Connect to QObject slots, not context-less lambdas: UI work must run
        # on the GUI thread, never in the worker thread that emits these signals.
        self.worker.done.connect(self._on_worker_done, Qt.ConnectionType.QueuedConnection)
        self.worker.failed.connect(self._on_worker_failed, Qt.ConnectionType.QueuedConnection)
        self.worker.done.connect(self.worker_thread.quit);self.worker.failed.connect(self.worker_thread.quit)
        self.worker_thread.finished.connect(self.worker.deleteLater)
        self.worker_thread.finished.connect(self._thread_finished)
        self.worker_thread.start()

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
        if label=="Read":
            self.file_data=result;self.file_name=f"{self.selected.model}.bin"
            self._show_file();self._log(f"Read завершён: {len(result):,} байт.")
            self.save_bin()
        elif label=="Detect":
            bus={0:"Нет ответа",1:"SPI",2:"I²C",3:"Microwire"}.get(result["bus"],f"Bus {result['bus']}")
            self._log(f"Detect: {bus}; JEDEC {result['jedec']:06X}; signature {'OK' if result['signature_ok'] else 'не совпадает'}.")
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
            if self.erase_before.isChecked():self.programmer.erase(self.selected,self.cancel_event)
            self.programmer.write(self.selected,data,self.cancel_event)
            if self.verify_after.isChecked():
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
        self._log(f"Файл загружен: {self.file_name}, {len(self.file_data):,} байт.")
        if self.selected and len(self.file_data)>self.selected.size:self._log("ВНИМАНИЕ: файл больше выбранной микросхемы.")
        elif self.selected and len(self.file_data)<self.selected.size:self._log("Примечание: файл меньше полного объёма микросхемы.")

    def save_bin(self):
        if self.file_data is None:return
        path,_=QFileDialog.getSaveFileName(self,"Сохранить BIN",self.file_name or "dump.bin","Binary files (*.bin);;All files (*)")
        if not path:return
        Path(path).write_bytes(self.file_data);self._log(f"Сохранено: {path} ({len(self.file_data):,} байт).")

    def _show_file(self):
        if self.file_data is None:return
        self.file_label.setText(f"{self.file_name} · {len(self.file_data):,} байт")
        data=self.file_data[:4096];lines=[]
        for off in range(0,len(data),16):
            chunk=data[off:off+16]
            hx=" ".join(f"{b:02X}" for b in chunk)
            asc="".join(chr(b) if 32<=b<127 else "." for b in chunk)
            lines.append(f"{off:08X}  {hx:<47}  {asc}")
        suffix="\n… HEX preview limited to first 4096 bytes" if len(self.file_data)>4096 else ""
        self.hex_view.setPlainText("\n".join(lines)+suffix)

    def closeEvent(self,event):
        self.cancel_event.set()
        if self.transport:
            try:self.transport.close()
            except Exception:pass
        event.accept()

def main():
    logging.info("Starting Qt application")
    app=QApplication(sys.argv)
    app.setStyle("Fusion")
    w=MainWindow();w.show()
    sys.exit(app.exec())

if __name__=="__main__":main()
