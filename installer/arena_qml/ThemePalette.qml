import QtQuick

QtObject {
    id: palette

    property bool dark: true

    // Coherent QS-KDE visual identity (aligned with Aether Glass / Aether Light)
    readonly property color windowBg: dark ? "#12161f" : "#f2f5fa"
    readonly property color sidebarBg: dark ? "#0f131b" : "#e9eef6"
    readonly property color surface: dark ? "#191f2c" : "#ffffff"
    readonly property color surfaceSubtle: dark ? "#1f2636" : "#f6f8fc"
    readonly property color surfaceHover: dark ? "#252e42" : "#edf2fa"
    readonly property color border: dark ? "#2b354a" : "#d5deec"
    readonly property color divider: dark ? "#232c3d" : "#e1e8f2"

    readonly property color textPrimary: dark ? "#eef2f9" : "#161d2b"
    readonly property color textSecondary: dark ? "#9aa7be" : "#56647c"
    readonly property color textOnAccent: "#ffffff"

    readonly property color primary: dark ? "#4da3ff" : "#1f78d8"
    readonly property color primaryHover: dark ? "#66b2ff" : "#1967bd"
    readonly property color primarySubtle: dark ? "#1c3352" : "#e2f0ff"

    readonly property color success: dark ? "#3ecf8e" : "#16835d"
    readonly property color successSubtle: dark ? "#143529" : "#e0f5ec"

    readonly property color warning: dark ? "#f0b44c" : "#b86b00"
    readonly property color warningSubtle: dark ? "#382c16" : "#fdf1db"

    readonly property color danger: dark ? "#f06a6a" : "#c73535"
    readonly property color dangerSubtle: dark ? "#3a1b20" : "#fde7e7"

    readonly property int radiusSmall: 6
    readonly property int radiusMedium: 10
    readonly property int radiusLarge: 14
    readonly property string fontFamily: "Noto Sans"
    readonly property string monoFamily: "Hack"
}
