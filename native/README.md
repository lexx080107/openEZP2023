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
The EZP2023+ uses VID 1FC8 / PID 310B. The Windows package includes a small, purpose-built installer built from libwdi (LGPL-3.0-or-later); it is not the Zadig GUI. The **Установить драйвер** button targets only EZP2023+ and invokes the Windows administrator approval flow. It generates and installs the device-specific WinUSB package, then verifies the active Plug and Play binding.

The installer requires the programmer to be connected. Replacing the vendor driver can make the original EZP2023+ software unavailable until its original driver is restored. The libwdi source and license are available at https://github.com/pbatard/libwdi.

## Features
Chip database/search, Detect, Read, Save BIN, Erase, Blank check, Write (optional erase and verify), Verify, progress, log and HEX preview. Hardware behavior should be validated on the actual EZP2023+ and a known-safe test chip before relying on writes.
