import QtQuick
import "../services"

Item {
    id: root

    property real value: 0.5
    property real minimumValue: 0.0
    property real maximumValue: 1.0
    property real stepSize: 0.05
    property color trackColor: Theme.surfaceVariant
    property color progressColor: Theme.primary
    property color handleColor: Theme.foreground
    property real trackHeight: 6
    property real handleSize: 14

    signal valueModified(real newValue)

    implicitWidth: 150
    implicitHeight: 24
    opacity: root.enabled ? 1.0 : 0.48

    // Interaction-value contract.
    //
    // QML offers no way to ask whether a property is currently bound, so the
    // component cannot auto-detect "controlled" (value bound to a model) vs
    // "uncontrolled" (value owned by the slider) usage. Instead the consumer
    // selects the mode explicitly:
    //
    //   false (default, legacy): interaction assigns `value` directly, so an
    //     uncontrolled slider's public value follows mouse/wheel input. This
    //     is byte-for-byte the pre-fix behaviour, including the fact that a
    //     declarative `value:` binding is replaced by the first interaction.
    //
    //   true (opt-in): `value` is input-only. Interaction renders from
    //     `_interactiveValue` and reports through valueModified, so a
    //     declarative binding (e.g. `value: AudioService.volume`) survives and
    //     later external updates keep moving the slider. Consumers using this
    //     mode must update their model in onValueModified.
    //
    // In-repo consumers that bind `value` to a service and apply
    // valueModified set this to true.
    property bool preserveValueBinding: false

    property real _interactiveValue: 0.0
    property bool _userInteracting: false
    readonly property real _displayValue: (root.preserveValueBinding && root._userInteracting) ? root._interactiveValue : value

    onValueChanged: {
        if (root.preserveValueBinding && root._userInteracting) {
            _interactiveValue = value;
            _userInteracting = false;
        }
    }

    function clamp(val) {
        return Math.max(root.minimumValue, Math.min(root.maximumValue, val));
    }

    function beginInteraction(newValue) {
        if (!root.enabled) return;
        root._interactiveValue = newValue;
        if (root.preserveValueBinding) {
            root._userInteracting = true;
        } else {
            // Legacy/uncontrolled contract: the slider owns `value`.
            root.value = newValue;
        }
        root.valueModified(newValue);
    }

    // Background track
    Rectangle {
        id: track
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        height: root.trackHeight
        radius: height / 2
        color: Theme.alpha(root.trackColor, Theme.isDarkTheme ? 0.85 : 0.95)
        border.width: 1
        border.color: Theme.divider

        // Active fill
        Rectangle {
            id: progress
            anchors.left: parent.left
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            width: Math.max(0, Math.min(parent.width, parent.width * ((root._displayValue - root.minimumValue) / (root.maximumValue - root.minimumValue))))
            radius: parent.radius
            color: root.progressColor
            Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }
        }
    }

    // Tactile handle with subtle focus/hover halo
    Rectangle {
        id: handleHalo
        anchors.centerIn: handle
        width: handle.width + 8
        height: handle.height + 8
        radius: width / 2
        color: Theme.alpha(root.progressColor, sliderMouse.pressed ? 0.28 : (sliderMouse.containsMouse ? 0.16 : 0.0))
        Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }
    }

    Rectangle {
        id: handle
        x: Math.max(0, Math.min(root.width - width, progress.width - (width / 2)))
        anchors.verticalCenter: parent.verticalCenter
        width: root.handleSize
        height: root.handleSize
        radius: width / 2
        color: root.handleColor
        border.color: (sliderMouse.containsMouse || sliderMouse.pressed) ? root.progressColor : Theme.glassBorder
        border.width: (sliderMouse.containsMouse || sliderMouse.pressed) ? 2 : 1
        scale: sliderMouse.pressed ? 1.18 : (sliderMouse.containsMouse ? 1.12 : 1.0)

        Behavior on scale { NumberAnimation { duration: Theme.animDurationFast; easing.type: Theme.animEasing } }
        Behavior on border.color { ColorAnimation { duration: Theme.animDurationFast } }
    }

    MouseArea {
        id: sliderMouse
        anchors.fill: parent
        enabled: root.enabled
        hoverEnabled: root.enabled
        cursorShape: root.enabled ? Qt.PointingHandCursor : Qt.ForbiddenCursor

        function updateFromMouse(mouseX) {
            const ratio = Math.max(0.0, Math.min(1.0, mouseX / root.width));
            const range = root.maximumValue - root.minimumValue;
            const rawVal = root.minimumValue + (ratio * range);
            const stepped = Math.round(rawVal / root.stepSize) * root.stepSize;
            const finalVal = root.clamp(stepped);
            root.beginInteraction(finalVal);
        }

        onPressed: mouse => updateFromMouse(mouse.x)
        onPositionChanged: mouse => {
            if (pressed) updateFromMouse(mouse.x);
        }
        onWheel: wheel => {
            const delta = wheel.angleDelta.y > 0 ? root.stepSize : -root.stepSize;
            const next = root.clamp(root._displayValue + delta);
            root.beginInteraction(next);
        }
    }
}
