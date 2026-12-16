"""PyUSB transport for EZP2023+ using the WinUSB-compatible libusb backend."""
from __future__ import annotations

import usb.core
import usb.util
import usb.backend.libusb1

from protocol import VID, PID, REV_A, REV_B, ENDPOINTS

class USBTransport:
    def __init__(self, device, interface, revision, product):
        self.device=device
        self.interface=interface
        self.rev=revision
        self.product=product
        self.cmd_ep,self.data_ep,self.in_ep=ENDPOINTS[revision]
        self.closed=False

    @classmethod
    def connect(cls):
        try:
            import libusb_package
            backend=usb.backend.libusb1.get_backend(find_library=libusb_package.find_library)
        except Exception as e:
            raise RuntimeError(f"Не удалось загрузить libusb: {e}") from e
        dev=usb.core.find(idVendor=VID,idProduct=PID,backend=backend)
        if dev is None:
            raise RuntimeError("EZP2023+ не найден (VID 1FC8, PID 310B). Проверьте USB и драйвер WinUSB.")
        try:
            dev.set_configuration(1)
        except usb.core.USBError:
            pass
        cfg=dev.get_active_configuration()
        intf=cfg[(0,0)]
        try:
            usb.util.claim_interface(dev,intf.bInterfaceNumber)
        except usb.core.USBError as e:
            raise RuntimeError(f"Не удалось захватить USB-интерфейс: {e}. Установите драйвер WinUSB для EZP2023+.") from e
        try:
            product=usb.util.get_string(dev,dev.iProduct) or ""
        except Exception:
            product=""
        if product=="WinUSBComm Device":
            rev=REV_B
        elif product=="WinUSBComm":
            rev=REV_A
        else:
            rev=REV_A
        return cls(dev,intf,rev,product)

    def write_command(self,data):
        n=self.device.write(self.cmd_ep,data,timeout=5000)
        if n!=len(data): raise IOError(f"Короткая USB-запись команды: {n}/{len(data)}")

    def write_data(self,data):
        n=self.device.write(self.data_ep,data,timeout=15000)
        if n!=len(data): raise IOError(f"Короткая USB-запись данных: {n}/{len(data)}")

    def read(self,n):
        return bytes(self.device.read(self.in_ep,n,timeout=15000))

    def close(self):
        if not self.closed:
            self.closed=True
            try: usb.util.release_interface(self.device,self.interface.bInterfaceNumber)
            finally: usb.util.dispose_resources(self.device)
