/*
 * Minimal EZP2023+ WinUSB installer.
 * Uses libwdi (LGPL-3.0-or-later) to generate and install a device-specific
 * WinUSB package. It intentionally targets only USB VID 1FC8 / PID 310B.
 */
#include <stdio.h>
#include <string.h>
#include <windows.h>
#include "libwdi.h"

#define EZP_VID 0x1FC8
#define EZP_PID 0x310B
#define INF_NAME "ezp2023_winusb.inf"

int main(void)
{
    struct wdi_device_info device;
    struct wdi_device_info *list = NULL;
    struct wdi_device_info *item;
    struct wdi_options_create_list list_options;
    struct wdi_options_prepare_driver prepare_options;
    struct wdi_options_install_driver install_options;
    int result;
    int found = 0;
    DWORD temp_len;
    char temp_path[MAX_PATH];
    char driver_dir[MAX_PATH];

    memset(&device, 0, sizeof(device));
    memset(&list_options, 0, sizeof(list_options));
    memset(&prepare_options, 0, sizeof(prepare_options));
    memset(&install_options, 0, sizeof(install_options));

    device.vid = EZP_VID;
    device.pid = EZP_PID;
    device.desc = "EZP2023+";
    prepare_options.driver_type = WDI_WINUSB;
    prepare_options.vendor_name = "EZP2023";
    list_options.list_all = TRUE;
    list_options.trim_whitespaces = TRUE;

    wdi_set_log_level(WDI_LOG_LEVEL_WARNING);

    if (!wdi_is_driver_supported(WDI_WINUSB, NULL)) {
        fprintf(stderr, "This installer was built without WinUSB support.\\n");
        return 14;
    }

    temp_len = GetTempPathA(MAX_PATH, temp_path);
    if (temp_len == 0 || temp_len >= MAX_PATH) {
        fprintf(stderr, "Unable to locate the Windows temporary directory.\\n");
        return 15;
    }
    if (snprintf(driver_dir, sizeof(driver_dir),
                 "%sEZP2023-WinUSB-%lu-%lu",
                 temp_path,
                 (unsigned long)GetCurrentProcessId(),
                 (unsigned long)GetTickCount()) >= (int)sizeof(driver_dir)) {
        fprintf(stderr, "Temporary driver path is too long.\\n");
        return 16;
    }

    result = wdi_create_list(&list, &list_options);
    if (result != WDI_SUCCESS) {
        fprintf(stderr, "USB enumeration failed: %s\n", wdi_strerror(result));
        return 10;
    }

    for (item = list; item != NULL; item = item->next) {
        if (item->vid == EZP_VID && item->pid == EZP_PID) {
            device.is_composite = item->is_composite;
            device.mi = item->mi;
            device.hardware_id = item->hardware_id;
            device.device_id = item->device_id;
            found = 1;
            break;
        }
    }

    if (!found) {
        wdi_destroy_list(list);
        fprintf(stderr, "EZP2023+ (1FC8:310B) is not connected.\n");
        return 11;
    }

    result = wdi_prepare_driver(&device, driver_dir, INF_NAME, &prepare_options);
    if (result != WDI_SUCCESS) {
        fprintf(stderr, "WinUSB package preparation failed: %s\n", wdi_strerror(result));
        wdi_destroy_list(list);
        return 12;
    }

    result = wdi_install_driver(&device, driver_dir, INF_NAME, &install_options);
    wdi_destroy_list(list);
    if (result != WDI_SUCCESS) {
        fprintf(stderr, "WinUSB installation failed: %s\n", wdi_strerror(result));
        return 13;
    }

    printf("WinUSB installation completed for EZP2023+ (1FC8:310B).\n");
    return 0;
}
