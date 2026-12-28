import QtQuick
import org.kde.plasma.private.clipboard as PlasmaClipboard

// Isolated host for KDE Plasma 6's native Klipper library
// (libklipper.so.6 via org.kde.plasma.private.clipboard.KlipperInterface).
//
// Loaded lazily by ClipboardService ONLY when org.kde.klipper is not already
// owned by plasmashell. Instantiating KlipperInterface calls KDE's native
// Klipper::self(), reusing KDE's existing SQLite history database, klipperrc
// settings, org.kde.klipper D-Bus interface, and KGlobalAccel Meta+V shortcut
// without creating any duplicate clipboard daemon or reading clipboard data.
QtObject {
    id: root

    property var klipper: PlasmaClipboard.KlipperInterface {}

    function configure() {
        if (root.klipper && typeof root.klipper.configure === "function") {
            root.klipper.configure();
            return true;
        }
        return false;
    }
}
