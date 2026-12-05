pragma Singleton
import QtQuick
import Quickshell
import "../../services"

// Shared, bar-local visual metrics. Everything scales from the configured bar
// thickness with explicit caps, so a 56px bar gets slightly larger controls
// instead of tray icons growing to fill the whole surface.
Singleton {
    id: root

    readonly property int barHeight: ConfigService.barHeight

    // Module hit area: inset from the bar edge so hover/active states never
    // touch the outer surface boundary.
    readonly property real itemHeight: Math.max(20, root.barHeight - 6)

    // Vertical bars are icon-first: stacked modules get a compact slot along
    // the bar axis instead of a full-thickness square.
    readonly property real verticalItemHeight: Math.max(24,
        Math.min(38, root.controlSize + 8, root.itemHeight))

    // Text and symbolic icon sizes share one ladder. Caps come from Theme, not
    // from the current monitor resolution.
    readonly property int fontSize: Math.max(Theme.fontSizeSmall,
        Math.min(Theme.fontSizeBody, Math.round(Theme.fontSizeSmall + (root.barHeight - 30) * 0.09)))
    readonly property int captionSize: Math.max(Theme.fontSizeCaption, root.fontSize - 1)
    readonly property real iconSize: Math.max(Theme.iconSmall,
        Math.min(Theme.iconMedium, Math.round(root.barHeight * 0.46)))

    // Icon-only buttons (launcher, control center, power) use a bounded hit
    // area; their glyph still follows iconSize so all bar glyphs stay equal.
    readonly property real controlSize: Math.max(20, Math.min(30, root.barHeight - 4))

    // Tray icons deliberately have a smaller cap than regular icons. At 56px
    // thickness they stay 20px instead of becoming 44px tiles.
    readonly property real trayIconSize: Math.max(14, Math.min(20, Math.round(root.barHeight * 0.45)))
    readonly property real trayItemSize: Math.max(18, Math.min(28, root.itemHeight, Math.round(root.trayIconSize + 8)))

    // Spacing follows thickness in small steps, keeping the default 30–44px
    // bar close to the previous density while giving large bars breathing room.
    readonly property real edgePadding: Math.max(4, Math.min(10, Math.round(root.barHeight * 0.2)))
    readonly property real sectionSpacing: Math.max(2, Math.min(8, Math.round(root.barHeight * 0.14)))
    readonly property real moduleSpacing: Math.max(3, Math.min(8, Math.round(root.barHeight * 0.13)))
    readonly property real horizontalPadding: Math.max(4, Math.min(10, Math.round(root.barHeight * 0.16)))

    // Long titles elide inside this budget instead of pushing the centre slot.
    // The 160px ceiling keeps a typical right cluster clear of the centred
    // clock even on a 1280px output; narrower outputs then use collision.
    readonly property real mediaMaxWidth: Math.max(96, Math.min(160, Math.round(root.barHeight * 3.2)))

    // Workspace indicators scale with the same ladder as the rest of the bar.
    readonly property real workspaceInactiveWidth: Math.max(18, Math.min(24, Math.round(root.barHeight * 0.45)))
    readonly property real workspaceActiveWidth: Math.max(22, Math.min(30, Math.round(root.barHeight * 0.55)))
    readonly property real workspaceHeight: Math.max(16, Math.min(24, Math.round(root.barHeight * 0.55)))
}
