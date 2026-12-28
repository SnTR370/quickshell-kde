pragma Singleton
import QtQuick
import Quickshell
import "../config/SurfaceAppearance.js" as SurfaceAppearance

Singleton {
    id: root

    // Theme identification
    property string activeThemeId: "breeze-dark"

    // Colors
    property color background: "#232629"
    property color surface: "#31363b"
    property color surfaceVariant: "#3a4047"
    property color primary: "#3daee9"
    property color primaryText: "#ffffff"
    property color secondary: "#2980b9"
    property color accent: "#1d99f3"
    property color foreground: "#eff0f1"
    property color foregroundMuted: "#bdc3c7"
    property color border: "#474e54"
    property color card: "#2a2e32"
    property color hover: "#3f464c"
    property color active: "#3daee9"
    property color success: "#27ae60"
    property color warning: "#f67400"
    property color error: "#da4453"
    property color info: "#3daee9"

    // Geometry / Radii
    property real radiusSmall: 6
    property real radiusMedium: 10
    property real radiusLarge: 16
    property real radiusFull: 9999

    // Spacing & Sizes
    property real barHeight: 44
    property real dockIconSize: 44
    property real spacingTiny: 4
    property real spacingSmall: 8
    property real spacingMedium: 12
    property real spacingLarge: 16
    property real spacingXLarge: 24
    property real paddingSmall: 6
    property real paddingMedium: 10
    property real paddingLarge: 16

    // Icon Sizes
    property real iconSmall: 16
    property real iconMedium: 22
    property real iconLarge: 32
    property real iconXLarge: 48

    // Transparency, Shadows & Blur — clean translucent colored glass paired
    // with KWin BackgroundEffect blur while preserving crisp text legibility.
    property real barOpacity: 0.68
    property real dockOpacity: 0.70
    property real popupOpacity: 0.80
    property real borderOpacity: 0.14
    property color shadowColor: "#000000"
    property real shadowOpacity: 0.32
    property bool blurEnabled: true
    property bool reducedMotion: false

    // Adaptive light/dark glass & elevation tokens derived from active theme
    // so both dark/light presets and custom user themes keep clean depth
    // without metallic glare, milky light haze, or stacked opaque layers.
    readonly property bool isDarkTheme: isDark(root.background)
    readonly property color glassHighlight: root.isDarkTheme
        ? Qt.rgba(0.92, 0.96, 1.0, 0.075)
        : Qt.rgba(1.0, 1.0, 1.0, 0.24)
    readonly property color glassSheenTop: root.isDarkTheme
        ? Qt.rgba(0.92, 0.96, 1.0, 0.036)
        : Qt.rgba(1.0, 1.0, 1.0, 0.060)
    readonly property color glassSheenBottom: "transparent"
    readonly property color glassBackdrop: root.isDarkTheme
        ? Qt.rgba(0.02, 0.04, 0.08, 0.30)
        : Qt.rgba(0.06, 0.10, 0.18, 0.14)
    readonly property color glassBorder: root.isDarkTheme
        ? Qt.rgba(0.90, 0.95, 1.0, 0.14)
        : Qt.rgba(0.08, 0.14, 0.24, 0.14)
    readonly property color surfaceElevated: root.isDarkTheme
        ? lighten(root.surface, 0.08)
        : darken(root.surface, 0.03)
    readonly property color subtleFill: root.isDarkTheme
        ? Qt.rgba(1.0, 1.0, 1.0, 0.055)
        : Qt.rgba(0.06, 0.12, 0.24, 0.045)
    // Restrained inner pane fill (sidebars, recessed frames) that preserves
    // outer glass transparency without collapsing into a double-opaque slab.
    readonly property color panelFill: root.isDarkTheme
        ? Qt.rgba(0.0, 0.0, 0.0, 0.10)
        : Qt.rgba(0.06, 0.12, 0.24, 0.055)
    // Restrained editable field / segmented track / value-pill fill.
    readonly property color inputFill: root.isDarkTheme
        ? Qt.rgba(0.0, 0.0, 0.0, 0.16)
        : Qt.rgba(1.0, 1.0, 1.0, 0.18)
    readonly property color hoverFill: root.isDarkTheme
        ? Qt.rgba(1.0, 1.0, 1.0, 0.105)
        : Qt.rgba(0.06, 0.12, 0.24, 0.08)
    readonly property color pressFill: root.isDarkTheme
        ? Qt.rgba(1.0, 1.0, 1.0, 0.16)
        : Qt.rgba(0.06, 0.12, 0.24, 0.13)
    readonly property color divider: root.isDarkTheme
        ? Qt.rgba(0.88, 0.94, 1.0, 0.10)
        : Qt.rgba(0.08, 0.14, 0.24, 0.10)

    // Typography
    property string fontFamily: "Noto Sans, sans-serif"
    property string fontFamilyMono: "Hack, monospace"
    property int fontSizeCaption: 11
    property int fontSizeSmall: 11
    property int fontSizeBody: 13
    property int fontSizeMedium: 13
    property int fontSizeSubheading: 15
    property int fontSizeLarge: 16
    property int fontSizeHeading: 18
    property int fontSizeTitle: 22

    // Animation Timers & Curves (automatically collapse to 0 under reducedMotion)
    property int animDurationFast: root.reducedMotion ? 0 : 140
    property int animDurationNormal: root.reducedMotion ? 0 : 220
    property int animDurationSlow: root.reducedMotion ? 0 : 340
    property int animEasing: Easing.OutCubic
    property int animEasingSnappy: Easing.OutQuint
    property int animEasingBack: Easing.OutBack

    function motionDuration(ms) {
        return root.reducedMotion ? 0 : Math.max(0, Math.round(ms));
    }

    // Utility functions for color adjustments
    function alpha(c, a) {
        return Qt.rgba(c.r, c.g, c.b, a);
    }

    // Canonical outer glass background fill shared across all QS-KDE surfaces.
    function glassSurfaceColor(opacity) {
        return alpha(root.background, opacity);
    }

    // Alpha-proportional top glass sheen so elevated surfaces stay consistent
    // with attached surfaces and across light/dark themes at low opacity.
    function glassSheenColor(surfaceAlpha) {
        const a = SurfaceAppearance.glassSheenAlpha(root.isDarkTheme, surfaceAlpha);
        return root.isDarkTheme ? Qt.rgba(0.92, 0.96, 1.0, a) : Qt.rgba(1.0, 1.0, 1.0, a);
    }

    // Alpha-proportional 1px inner rim highlight for elevated bordered glass.
    function glassHighlightColor(surfaceAlpha) {
        const a = SurfaceAppearance.glassHighlightAlpha(root.isDarkTheme, surfaceAlpha);
        return root.isDarkTheme ? Qt.rgba(0.92, 0.96, 1.0, a) : Qt.rgba(1.0, 1.0, 1.0, a);
    }

    function lighten(c, amount) {
        return Qt.lighter(c, 1.0 + (amount || 0.1));
    }

    function darken(c, amount) {
        return Qt.darker(c, 1.0 + (amount || 0.1));
    }

    function isDark(c) {
        // Luminance calculation
        return (0.299 * c.r + 0.587 * c.g + 0.114 * c.b) < 0.5;
    }

    function contrastColor(bg) {
        return isDark(bg) ? "#ffffff" : "#111111";
    }

    function applyTheme(data) {
        if (!data) return;
        if (data.id) root.activeThemeId = data.id;
        if (data.background) root.background = data.background;
        if (data.surface) root.surface = data.surface;
        if (data.surfaceVariant) root.surfaceVariant = data.surfaceVariant;
        if (data.primary) root.primary = data.primary;
        if (data.primaryText) root.primaryText = data.primaryText;
        if (data.secondary) root.secondary = data.secondary;
        if (data.accent) root.accent = data.accent;
        if (data.foreground) root.foreground = data.foreground;
        if (data.foregroundMuted) root.foregroundMuted = data.foregroundMuted;
        if (data.border) root.border = data.border;
        if (data.card) root.card = data.card;
        if (data.hover) root.hover = data.hover;
        if (data.active) root.active = data.active;
        if (data.success) root.success = data.success;
        if (data.warning) root.warning = data.warning;
        if (data.error) root.error = data.error;
        if (data.info) root.info = data.info;
        if (data.radiusSmall !== undefined) root.radiusSmall = data.radiusSmall;
        if (data.radiusMedium !== undefined) root.radiusMedium = data.radiusMedium;
        if (data.radiusLarge !== undefined) root.radiusLarge = data.radiusLarge;
        if (data.fontFamily) root.fontFamily = data.fontFamily;
        if (data.fontFamilyMono) root.fontFamilyMono = data.fontFamilyMono;
    }
}
