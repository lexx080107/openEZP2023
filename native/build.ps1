$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
py -m pip install --upgrade pip
py -m pip install -r requirements.txt
if (!(Test-Path "$PSScriptRoot\ezp-driver-installer.exe")) {
    throw "ezp-driver-installer.exe is missing. Use the complete release source/build workflow."
}
py -m PyInstaller --noconfirm --clean --windowed --name EZP2023-Native --add-data "../ezp/chips.json;ezp" --add-binary "ezp-driver-installer.exe;." --collect-all usb --collect-all libusb_package --collect-all PySide6 main.py
New-Item -ItemType Directory -Force -Path "$PSScriptRoot\dist" | Out-Null
Copy-Item -Recurse -Force "$PSScriptRoot\dist\EZP2023-Native" "$PSScriptRoot\dist\"
