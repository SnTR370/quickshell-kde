import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "."

Surface {
    id: root

    property var barWindowRef: null
    property string surfaceEdge: "top"
    property bool popupOpen: false

    readonly property bool isVertical: surfaceEdge === "left" || surfaceEdge === "right"
    // Very thin vertical bars cannot fit "hh:mm" horizontally; stack the
    // hours and minutes instead of letting the module escape the bar.
    readonly property bool compactVertical: isVertical && ConfigService.barHeight < 40

    implicitHeight: isVertical ? BarStyle.verticalItemHeight : BarStyle.itemHeight
    implicitWidth: layout.implicitWidth + BarStyle.horizontalPadding
    elevation: 0
    radius: Theme.radiusSmall
    borderVisible: false
    color: clockMouse.pressed ? Theme.pressFill
        : (root.popupOpen ? Theme.alpha(Theme.primary, 0.18)
        : (clockMouse.containsMouse ? Theme.hoverFill : "transparent"))

    onVisibleChanged: {
        if (!root.visible && root.popupOpen) root.popupOpen = false;
    }

    property string currentTime: ""
    property string currentDate: ""

    function updateTime() {
        const now = new Date();
        root.currentTime = I18n.formatTime(now, true);
        root.currentDate = I18n.formatShortDate(now);
    }

    Connections {
        target: I18n
        function onLanguageChanged() {
            root.updateTime();
        }
    }

    Timer {
        interval: 1000
        running: true
        repeat: true
        onTriggered: root.updateTime()
    }

    Component.onCompleted: updateTime()

    RowLayout {
        id: layout
        anchors.centerIn: parent
        spacing: BarStyle.moduleSpacing

        SvgIcon {
            icon: "preferences-system-time"
            size: BarStyle.iconSize
            color: Theme.primary
            visible: !root.isVertical
        }

        Text {
            text: root.isVertical ? root.currentTime.substring(0, 5) : root.currentTime
            visible: !root.compactVertical
            color: Theme.foreground
            font.family: Theme.fontFamilyMono
            font.pixelSize: BarStyle.fontSize
            font.weight: Font.DemiBold
        }

        Column {
            visible: root.compactVertical
            spacing: -1

            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: root.currentTime.substring(0, 2)
                color: Theme.foreground
                font.family: Theme.fontFamilyMono
                font.pixelSize: Math.max(9, BarStyle.fontSize - 2)
                font.weight: Font.DemiBold
            }

            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: root.currentTime.substring(3, 5)
                color: Theme.foreground
                font.family: Theme.fontFamilyMono
                font.pixelSize: Math.max(9, BarStyle.fontSize - 2)
                font.weight: Font.DemiBold
            }
        }

        Rectangle {
            visible: !root.isVertical && root.currentDate.length > 0
            implicitWidth: 3
            implicitHeight: 3
            radius: 1.5
            color: Theme.alpha(Theme.foreground, 0.42)
        }

        Text {
            text: root.currentDate
            color: Theme.alpha(Theme.foreground, 0.80)
            font.family: Theme.fontFamily
            font.pixelSize: BarStyle.captionSize
            font.weight: Font.Medium
            visible: !root.isVertical
        }
    }

    Loader {
        id: popupLoader
        active: root.popupOpen
        sourceComponent: CalendarPopup {
            parentWindow: root.barWindowRef || root.Window.window
            anchorItem: root
            edge: root.surfaceEdge
            popupKind: "calendar"
            onClosed: root.popupOpen = false
        }
    }

    MouseArea {
        id: clockMouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: mouse => {
            if (mouse.button === Qt.RightButton) {
                root.popupOpen = false;
                PopupService.closeActivePopup();
                KWinService.toggleKdeSettings("kcm_clock");
            } else {
                PopupService.toggle(root, root.popupOpen, v => { root.popupOpen = v; }, "calendar");
            }
        }
    }
}
