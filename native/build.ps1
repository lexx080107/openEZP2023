$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
py -m pip install --upgrade pip
py -m pip install -r requirements.txt
py -m PyInstaller --noconfirm --clean --windowed --name EZP2023-Native --add-data "../ezp/chips.json;ezp" --collect-all usb --collect-all libusb_package --collect-all PySide6 main.py
New-Item -ItemType Directory -Force -Path "$PSScriptRoot\dist" | Out-Null
Copy-Item -Recurse -Force "$PSScriptRoot\dist\EZP2023-Native" "$PSScriptRoot\dist\"
