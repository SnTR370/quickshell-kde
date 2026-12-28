import QtQuick
import QtQuick.Controls

CheckBox {
    id: control

    property var theme: null

    padding: 0
    spacing: 10
    activeFocusOnTab: true
    hoverEnabled: true

    indicator: Rectangle {
        implicitWidth: 18
        implicitHeight: 18
        x: control.leftPadding
        y: (control.height - height) / 2
        radius: 4
        color: {
            if (!control.theme) return control.checked ? "#4da3ff" : "#1f2636";
            if (!control.enabled) return control.theme.surfaceSubtle;
            if (control.checked) {
                return control.hovered ? control.theme.primaryHover : control.theme.primary;
            }
            return control.hovered ? control.theme.surfaceHover : control.theme.surfaceSubtle;
        }
        border.width: control.activeFocus ? 2 : 1
        border.color: {
            if (!control.theme) return "#4da3ff";
            if (control.activeFocus) return control.theme.primary;
            if (!control.enabled) return control.theme.divider;
            if (control.checked || control.hovered) return control.theme.primary;
            return control.theme.border;
        }

        Text {
            anchors.centerIn: parent
            visible: control.checked
            text: "\u2713"
            color: control.theme ? control.theme.textOnAccent : "#ffffff"
            font.pixelSize: 12
            font.weight: Font.Bold
        }
    }

    contentItem: Text {
        text: control.text
        color: {
            if (!control.theme) return "#eef2f9";
            return control.enabled ? control.theme.textPrimary : control.theme.textSecondary;
        }
        font.family: control.theme ? control.theme.fontFamily : "sans-serif"
        font.pixelSize: 12
        leftPadding: control.indicator.width + control.spacing
        verticalAlignment: Text.AlignVCenter
        wrapMode: Text.Wrap
    }
}
