//@ pragma UseQApplication
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

import "./services"
import "./modules/bar"
import "./modules/dock"
import "./modules/launcher"
import "./modules/notifications"
import "./modules/osd"
import "./modules/settings"

ShellRoot {
    id: root

    // Top / Side Bar
    Bar {}

    // Bottom / Side Dock
    Dock {}

    // Application Launcher Window
    LauncherWindow {}

    // Toast Notifications Host
    ToastHost {}

    // Volume / Brightness OSD Host
    OSDHost {}

    // Settings Dashboard
    SettingsWindow {}

    // Native IPC endpoint for Super/Meta launcher activation & external control
    // (lives on ShellRoot so it works even when the Top Bar is disabled or
    // hidden on all monitors).
    IpcHandler {
        target: "launcher"

        function toggle(outputName: string): bool {
            const targetOut = (outputName && outputName.length > 0) ? outputName : undefined;
            ConfigService.toggleLauncher(targetOut);
            return ConfigService.launcherVisible;
        }

        function open(outputName: string): bool {
            if (!ConfigService.launcherVisible) {
                const targetOut = (outputName && outputName.length > 0) ? outputName : undefined;
                ConfigService.toggleLauncher(targetOut);
            }
            return ConfigService.launcherVisible;
        }

        function close(): bool {
            ConfigService.launcherVisible = false;
            ConfigService.launcherScreenName = "";
            return true;
        }

        function isOpen(): bool {
            return ConfigService.launcherVisible;
        }
    }

    // Ensure native keyboard/clipboard integration singletons initialize
    // regardless of Top Bar or Settings visibility.
    Component.onCompleted: {
        void(ShortcutService.status);
        void(ClipboardService.mode);
        void(I18n.language);
    }
}
