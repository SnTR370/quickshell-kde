import QtQuick

Rectangle {
    id: pill

    property string text: ""
    property string tone: "muted" // "ok" | "info" | "warning" | "danger" | "muted"
    property var theme: null

    readonly property color bgColor: {
        if (!theme) return "#252e42";
        if (tone === "ok") return theme.successSubtle;
        if (tone === "info") return theme.primarySubtle;
        if (tone === "warning") return theme.warningSubtle;
        if (tone === "danger") return theme.dangerSubtle;
        return theme.surfaceSubtle;
    }

    readonly property color fgColor: {
        if (!theme) return "#eef2f9";
        if (tone === "ok") return theme.success;
        if (tone === "info") return theme.primary;
        if (tone === "warning") return theme.warning;
        if (tone === "danger") return theme.danger;
        return theme.textSecondary;
    }

    implicitWidth: label.implicitWidth + 16
    implicitHeight: 22
    radius: 11
    color: bgColor
    border.width: 1
    border.color: Qt.rgba(fgColor.r, fgColor.g, fgColor.b, 0.35)

    Text {
        id: label
        anchors.centerIn: parent
        text: pill.text
        color: pill.fgColor
        font.family: pill.theme ? pill.theme.fontFamily : "sans-serif"
        font.pixelSize: 11
        font.weight: Font.DemiBold
    }
}
