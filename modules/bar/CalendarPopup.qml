import QtQuick
import QtQuick.Layouts
import "../../services"
import "../../components"
import "CalendarMath.js" as CalendarMath

AnchoredPopup {
    id: root

    accessibleName: I18n.tr("bar.calendarTitle")
    backgroundOpacity: ConfigService.calendarOpacity
    uiScale: ConfigService.calendarScale
    implicitWidth: root.clampPopupWidth(root.sp(308, 252))
    implicitHeight: root.clampPopupHeight(calLayout.implicitHeight + root.sp(28, 20))

    property var now: new Date()
    property int viewYear: now.getFullYear()
    property int viewMonth: now.getMonth() + 1

    readonly property var appLocale: I18n.locale
    readonly property int todayYear: now.getFullYear()
    readonly property int todayMonth: now.getMonth() + 1
    readonly property int todayDay: now.getDate()
    readonly property bool isViewingTodayMonth: viewYear === todayYear && viewMonth === todayMonth

    readonly property var weekdayLabels: {
        const loc = root.appLocale;
        // Qt::DayOfWeek: 7 = Sunday, 1 = Monday .. 6 = Saturday
        const sunToSat = [
            loc.dayName(Locale.Sunday, Locale.ShortFormat),
            loc.dayName(Locale.Monday, Locale.ShortFormat),
            loc.dayName(Locale.Tuesday, Locale.ShortFormat),
            loc.dayName(Locale.Wednesday, Locale.ShortFormat),
            loc.dayName(Locale.Thursday, Locale.ShortFormat),
            loc.dayName(Locale.Friday, Locale.ShortFormat),
            loc.dayName(Locale.Saturday, Locale.ShortFormat)
        ];
        return CalendarMath.orderedWeekdays(loc.firstDayOfWeek, sunToSat);
    }

    readonly property var monthCells: CalendarMath.buildMonthGrid(
        root.viewYear,
        root.viewMonth,
        root.appLocale.firstDayOfWeek,
        root.todayYear,
        root.todayMonth,
        root.todayDay
    )

    function goToToday() {
        root.now = new Date();
        root.viewYear = root.now.getFullYear();
        root.viewMonth = root.now.getMonth() + 1;
    }

    function stepMonth(delta) {
        const next = CalendarMath.stepMonth(root.viewYear, root.viewMonth, delta);
        root.viewYear = next.year;
        root.viewMonth = next.month;
    }

    onVisibleChanged: {
        if (root.visible) {
            root.goToToday();
        }
    }

    Timer {
        interval: 1000
        running: root.visible
        repeat: true
        onTriggered: root.now = new Date()
    }

    ColumnLayout {
        id: calLayout
        anchors.fill: parent
        anchors.margins: root.sp(14, 10)
        spacing: root.sp(10, 6)

        // Current Time & Locale Date Header
        RowLayout {
            Layout.fillWidth: true
            spacing: 10

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2

                Text {
                    text: I18n.formatTime(root.now, true)
                    color: Theme.foreground
                    font.family: Theme.fontFamilyMono
                    font.pixelSize: root.sp(Theme.fontSizeTitle, 14)
                    font.weight: Font.DemiBold
                }

                Text {
                    text: I18n.formatLongDate(root.now)
                    color: Theme.foregroundMuted
                    font.family: Theme.fontFamily
                    font.pixelSize: root.sp(Theme.fontSizeSmall, 10)
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
            }

            IconButton {
                size: 28
                radius: 14
                backgroundColor: Theme.subtleFill
                icon: "preferences-system"
                iconSize: 15
                iconColor: Theme.foreground
                tooltip: I18n.tr("bar.calendarSettingsTooltip")
                onClicked: {
                    root.close();
                    KWinService.toggleKdeSettings("kcm_clock");
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: Theme.divider
        }

        // Month Navigation Row
        RowLayout {
            Layout.fillWidth: true
            spacing: 6

            IconButton {
                size: 28
                radius: 14
                backgroundColor: Theme.subtleFill
                icon: "go-previous"
                iconSize: 14
                iconColor: Theme.foreground
                tooltip: I18n.tr("bar.calendarPrevMonth")
                onClicked: root.stepMonth(-1)
            }

            Text {
                text: root.appLocale.monthName(root.viewMonth - 1, Locale.LongFormat) + " " + root.viewYear
                color: Theme.foreground
                font.family: Theme.fontFamily
                font.pixelSize: Theme.fontSizeMedium
                font.weight: Font.DemiBold
                horizontalAlignment: Text.AlignHCenter
                Layout.fillWidth: true
            }

            IconButton {
                visible: !root.isViewingTodayMonth
                text: I18n.tr("bar.calendarToday")
                size: 26
                radius: Theme.radiusSmall
                backgroundColor: Theme.alpha(Theme.primary, Theme.isDarkTheme ? 0.22 : 0.14)
                iconColor: Theme.primary
                tooltip: I18n.tr("bar.calendarReturnToday")
                onClicked: root.goToToday()
            }

            IconButton {
                size: 28
                radius: 14
                backgroundColor: Theme.subtleFill
                icon: "go-next"
                iconSize: 14
                iconColor: Theme.foreground
                tooltip: I18n.tr("bar.calendarNextMonth")
                onClicked: root.stepMonth(1)
            }
        }

        // Weekday Headers
        GridLayout {
            Layout.fillWidth: true
            columns: 7
            columnSpacing: 2
            rowSpacing: 2

            Repeater {
                model: root.weekdayLabels

                Text {
                    required property string modelData
                    Layout.fillWidth: true
                    Layout.preferredHeight: 22
                    text: modelData
                    color: Theme.foregroundMuted
                    font.family: Theme.fontFamily
                    font.pixelSize: Math.max(10, Theme.fontSizeCaption - 1)
                    font.weight: Font.DemiBold
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                }
            }
        }

        // 6-Week Calendar Grid
        GridLayout {
            Layout.fillWidth: true
            columns: 7
            columnSpacing: 2
            rowSpacing: 2

            Repeater {
                model: root.monthCells

                Rectangle {
                    id: dayCell
                    required property var modelData
                    Layout.fillWidth: true
                    implicitHeight: root.sp(32, 24)
                    radius: Theme.radiusSmall
                    color: dayCell.modelData.isToday
                        ? Theme.primary
                        : (dayMouse.containsMouse ? Theme.hoverFill : "transparent")
                    border.width: dayCell.modelData.isToday ? 1 : 0
                    border.color: Theme.alpha(Theme.contrastColor(Theme.primary), 0.25)
                    Behavior on color { ColorAnimation { duration: Theme.animDurationFast } }

                    Text {
                        anchors.centerIn: parent
                        text: String(dayCell.modelData.day)
                        color: dayCell.modelData.isToday
                            ? Theme.contrastColor(Theme.primary)
                            : (dayCell.modelData.inCurrentMonth
                                ? Theme.foreground
                                : Theme.alpha(Theme.foregroundMuted, 0.48))
                        font.family: Theme.fontFamily
                        font.pixelSize: root.sp(Theme.fontSizeSmall, 10)
                        font.weight: dayCell.modelData.isToday ? Font.Bold : (dayCell.modelData.inCurrentMonth ? Font.Medium : Font.Normal)
                    }

                    MouseArea {
                        id: dayMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: dayCell.modelData.inCurrentMonth ? Qt.ArrowCursor : Qt.PointingHandCursor
                        onClicked: {
                            if (!dayCell.modelData.inCurrentMonth) {
                                root.viewYear = dayCell.modelData.year;
                                root.viewMonth = dayCell.modelData.month;
                            }
                        }
                    }
                }
            }
        }
    }
}
