# Operation AB-003 Service Regressions Report

## Overview
Two critical reliability bugs in the notification and brightness services were identified and corrected. This report incorporates findings and corrections from an independent review cycle.

## Issue 1: Notification Timeout Unit Mismatch

### Root Cause
The internal logic in `NotificationBadges.js` treated `Notification.expireTimeout` as milliseconds, comparing it directly against `Date.now() - timestamp`. However, the Quickshell `Notification` API (following the Freedesktop specification) provides this value in **seconds**. This resulted in notifications expiring almost immediately upon receipt.

### Correction
Normalized the unit boundary in `makeBadgeItem()`. Positive `expireTimeout` values are now multiplied by 1000 to convert seconds to milliseconds for consistency with JS timing. 

Regarding sentinel values:
- `0`: Defined by Freedesktop as "**never expire**". Handled by excluding from the sweeper.
- `-1`: Defined by Freedesktop as "**server-defined expiration policy**". Handled by excluding from the shell's local sweeper, deferring to the native server's policy.

Conversion is performed exactly once during the creation of the badge item snapshot.

### Validation
- **Regression Tests**: Expanded `tests/test_dock_notification_badges.py` to comprehensively cover:
    - Positive timeouts before expiration.
    - Exact expiration boundary (inclusive).
    - Positive timeouts after expiration.
    - Fractional seconds.
    - Preservation of non-positive sentinels (`0`, `-1`).
- **Outcome**: Passed all 16 pure JS/Node helper tests.

### Changed Files
- `services/notifications/NotificationBadges.js`
- `tests/test_dock_notification_badges.py`

---

## Issue 2: Multi-Display Brightness Reactivity

### Root Cause
`BrightnessService.qml` utilized a `var` array of plain JS objects for the `displays` property. Updates to display brightness were performed via in-place mutation, preventing the QML engine from detecting property changes and stalling dependent UI bindings.

### Correction
Implemented immutable update patterns for the `displays` array in `handleBrightnessChanged()` and `setBrightnessForDisplay()`. By cloning the array and replacing the modified element with a new object instance, a fresh reference is published to the `displays` property, triggering all associated QML bindings.

During review, it was discovered that the D-Bus method name was incorrectly altered. This has been restored to the correct fully qualified per-display method: `org.kde.ScreenBrightness.Display.SetBrightness`.

### Validation
Verified logically against QML reactivity specifications. Identity, ordering, and slider semantics were preserved. Static analysis conducted via `qmllint`.

### Changed Files
- `services/brightness/BrightnessService.qml`

---

## Review Remediation
Following an independent review, the following corrective actions were taken:
1. **D-Bus Method Restoration**: Restored `org.kde.ScreenBrightness.Display.SetBrightness` in `BrightnessService.qml`.
2. **Sentinel Semantic Correction**: Updated this report to accurately reflect Freedesktop notification timeout sentinel meanings (`0` = never expire, `-1` = server policy).
3. **Expanded Validation**: Increased regression test coverage for notification timeouts to include fractional seconds and precise boundaries.

## Technical Metadata
- **Starting SHA**: `62758983a913da8e222dc7699372eddf26f10953`
- **Implementation Commit SHAs**:
    - Notifications Fix: `fe665e8`
    - Brightness Fix: `28d49f6`
    - Review Remediations: (Refer to final commit)
- **Remaining Limitations**: Runtime validation for brightness reactivity remains logical/static; full E2E runtime tests require `QS_KDE_OFFSCREEN_TESTS` which are bypassed to maintain safe-by-default posture.
