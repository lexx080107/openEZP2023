# EZP2023 Native (Python)

Separate native Windows GUI port. The original Go/WebAssembly/browser application and CH554T firmware are not modified.

## Build
Requires Python 3.12 and Windows:
\`\`\`powershell
py -m pip install -r requirements.txt
py -m PyInstaller --noconfirm --clean --windowed --name EZP2023-Native --collect-all usb --collect-all libusb_package --collect-all PySide6 main.py
\`\`\`
The executable is created under \`dist/EZP2023-Native/\`.

## USB driver
The EZP2023+ uses VID 1FC8 / PID 310B. This native build uses PyUSB with libusb-package and expects a WinUSB-compatible driver. Changing the driver can make the original vendor software unavailable until its driver is restored.

## Features
Chip database/search, Detect, Read, Save BIN, Erase, Blank check, Write (optional erase and verify), Verify, progress, log and HEX preview. Hardware behavior should be validated on the actual EZP2023+ and a known-safe test chip before relying on writes.
