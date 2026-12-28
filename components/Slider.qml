import QtQuick
import "../services"
import "SliderMath.js" as SliderMath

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
    property string accessibleName: ""

    signal valueModified(real newValue)

    implicitWidth: 150
    implicitHeight: 24
    opacity: root.enabled ? 1.0 : 0.48
    activeFocusOnTab: root.enabled

    Accessible.role: Accessible.Slider
    Accessible.name: root.accessibleName

    // Interaction-value contract.
    //
    // QML offers no way to ask whether a property is currently bound, so the
    // component cannot auto-detect "controlled" (value bound to a model) vs
    // "uncontrolled" (value owned by the slider) usage. Instead the consumer
    // selects the mode explicitly:
    //
    //   false (default, legacy): interaction assigns `value` directly, so an
    //     uncontrolled slider's public value follows mouse/wheel/keyboard input.
    //
    //   true (opt-in): `value` is input-only. Interaction renders from
    //     `_interactiveValue` and reports through valueModified, so a
    //     declarative binding (e.g. `value: AudioService.volume`) survives and
    //     later external updates keep moving the slider.
    property bool preserveValueBinding: false

    property real _interactiveValue: 0.0
    property bool _userInteracting: false
    property bool _dragging: false
    property real _lastEmittedValue: NaN
    readonly property bool pressed: root._dragging
    readonly property real _displayValue: (root.preserveValueBinding && (root._userInteracting || root._dragging))
        ? root._interactiveValue
        : root.value

    // While actively dragging, ignore stale asynchronous model updates (e.g.
    // PipeWire / ScreenBrightness confirming an earlier step) so the handle
    // never snaps backward or drops drag state mid-gesture. Once released,
    // external updates sync immediately.
    onValueChanged: {
        if (root.preserveValueBinding && root._userInteracting && !root._dragging) {
            root._interactiveValue = root.value;
            root._userInteracting = false;
        }
    }

    onEnabledChanged: {
        if (!root.enabled) {
            root._dragging = false;
            root._userInteracting = false;
            root._lastEmittedValue = NaN;
        }
    }

    function clamp(val) {
        return SliderMath.clamp(val, root.minimumValue, root.maximumValue);
    }

    function beginInteraction(newValue, forceEmit) {
        if (!root.enabled) return;
        const clamped = SliderMath.quantizeAndClamp(
            newValue, root.minimumValue, root.maximumValue, root.stepSize);
        const shouldEmit = Boolean(forceEmit)
            || !Number.isFinite(root._lastEmittedValue)
            || SliderMath.valuesDiffer(clamped, root._lastEmittedValue, root.stepSize);

        root._interactiveValue = clamped;
        if (root.preserveValueBinding) {
            root._userInteracting = true;
        } else {
            // Legacy/uncontrolled contract: the slider owns `value`.
            root.value = clamped;
        }
        if (shouldEmit) {
            root._lastEmittedValue = clamped;
            root.valueModified(clamped);
        }
    }

    function _stepBy(deltaSteps) {
        if (!root.enabled) return;
        const step = (Number.isFinite(root.stepSize) && root.stepSize > 0) ? root.stepSize : 0.05;
        const base = root._displayValue;
        const target = SliderMath.quantizeAndClamp(
            base + (deltaSteps * step), root.minimumValue, root.maximumValue, step);
        if (!SliderMath.valuesDiffer(target, base, step)) return;
        root._lastEmittedValue = NaN;
        root.beginInteraction(target, true);
    }

    function _jumpTo(targetVal) {
        if (!root.enabled) return;
        const target = SliderMath.clamp(targetVal, root.minimumValue, root.maximumValue);
        if (!SliderMath.valuesDiffer(target, root._displayValue, root.stepSize)) return;
        root._lastEmittedValue = NaN;
        root.beginInteraction(target, true);
    }

    Keys.onLeftPressed: event => {
        root._stepBy(-1);
        event.accepted = true;
    }
    Keys.onDownPressed: event => {
        root._stepBy(-1);
        event.accepted = true;
    }
    Keys.onRightPressed: event => {
        root._stepBy(1);
        event.accepted = true;
    }
    Keys.onUpPressed: event => {
        root._stepBy(1);
        event.accepted = true;
    }
    Keys.onPressed: event => {
        if (event.key === Qt.Key_Home) {
            root._jumpTo(root.minimumValue);
            event.accepted = true;
        } else if (event.key === Qt.Key_End) {
            root._jumpTo(root.maximumValue);
            event.accepted = true;
        }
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
        border.color: root.activeFocus ? Theme.alpha(Theme.primary, 0.72) : Theme.divider

        // Active fill
        Rectangle {
            id: progress
            anchors.left: parent.left
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            width: Math.max(0, Math.min(parent.width, parent.width * SliderMath.normalizedProgress(root._displayValue, root.minimumValue, root.maximumValue)))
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
        color: Theme.alpha(root.progressColor, root._dragging ? 0.28 : ((sliderMouse.containsMouse || root.activeFocus) ? 0.16 : 0.0))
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
        border.color: (sliderMouse.containsMouse || root._dragging || root.activeFocus) ? root.progressColor : Theme.glassBorder
        border.width: (sliderMouse.containsMouse || root._dragging || root.activeFocus) ? 2 : 1
        scale: root._dragging ? 1.18 : (sliderMouse.containsMouse ? 1.12 : 1.0)

        Behavior on scale { NumberAnimation { duration: Theme.animDurationFast; easing.type: Theme.animEasing } }
        Behavior on border.color { ColorAnimation { duration: Theme.animDurationFast } }
    }

    MouseArea {
        id: sliderMouse
        anchors.fill: parent
        enabled: root.enabled
        hoverEnabled: root.enabled
        acceptedButtons: Qt.LeftButton
        // Critical: prevent ancestor ScrollView / Flickable containers
        // (Settings pages, Control Center, AudioPopup, BrightnessPopup) from
        // stealing the pointer grab when dragging outside the slider's bounds.
        preventStealing: true
        cursorShape: root.enabled ? (root._dragging ? Qt.ClosedHandCursor : Qt.PointingHandCursor) : Qt.ForbiddenCursor

        function updateFromMouse(mouseX, forceEmit) {
            const finalVal = SliderMath.valueFromPointerX(
                mouseX, root.width, root.minimumValue, root.maximumValue, root.stepSize);
            root.beginInteraction(finalVal, forceEmit);
        }

        onPressed: mouse => {
            mouse.accepted = true;
            root._dragging = true;
            root._lastEmittedValue = NaN;
            updateFromMouse(mouse.x, true);
        }

        onPositionChanged: mouse => {
            if (pressed && root._dragging) {
                updateFromMouse(mouse.x, false);
            }
        }

        onReleased: mouse => {
            if (root._dragging) {
                updateFromMouse(mouse.x, false);
                root._dragging = false;
                root._lastEmittedValue = NaN;
                // If the bound model already matches the finalized value, drop
                // the temporary interactive override right away; otherwise keep
                // displaying `_interactiveValue` until the async model update
                // arrives (preserving smooth visual feedback and binding tests).
                if (root.preserveValueBinding && !SliderMath.valuesDiffer(root.value, root._interactiveValue, root.stepSize)) {
                    root._userInteracting = false;
                }
            }
        }

        onCanceled: {
            root._dragging = false;
            root._lastEmittedValue = NaN;
            if (root.preserveValueBinding) {
                root._userInteracting = false;
            }
        }

        onWheel: wheel => {
            wheel.accepted = true;
            const dir = wheel.angleDelta.y > 0 ? 1 : (wheel.angleDelta.y < 0 ? -1 : 0);
            if (dir !== 0) {
                root._stepBy(dir);
            }
        }
    }
}
