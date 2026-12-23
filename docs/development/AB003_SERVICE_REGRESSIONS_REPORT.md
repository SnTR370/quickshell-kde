# Operation AB-003 Service Regressions Report

## Overview
Two critical reliability bugs in the notification and brightness services were identified and corrected. Both involved incorrect assumptions regarding unit boundaries and QML reactivity invariants.

## Issue 1: Notification Timeout Unit Mismatch

### Root Cause
The internal logic in `NotificationBadges.js` treated `Notification.expireTimeout` as milliseconds, comparing it directly against `Date.now() - timestamp`. However, the Quickshell `Notification` API provides this value in **seconds**. This resulted in notifications expiring almost immediately upon receipt (e.g., a 2s timeout was treated as 2ms).

### Correction
Normalized the unit boundary in `makeBadgeItem()`. Positive `expireTimeout` values are now multiplied by 1000 to convert seconds to milliseconds for consistency with JS timing. Sentinel values (`-1` for never, `0` for default) are preserved without scaling.

### Validation
- **Regression Tests**: Updated `tests/test_dock_notification_badges.py` to reflect the actual API contract by passing seconds in mock objects instead of milliseconds.
- **Outcome**: Passed all 16 pure JS/Node helper tests.

### Changed Files
- `services/notifications/NotificationBadges.js`
- `tests/test_dock_notification_badges.py`

---

## Issue 2: Multi-Display Brightness Reactivity

### Root Cause
`BrightnessService.qml` utilized a `var` array of plain JS objects for the `displays` property. Updates to display brightness were performed via in-place mutation (e.g., `root.displays[i].brightness = newValue`). Because the array reference remained identical, the QML engine did not detect a property change, causing dependent UI bindings to stall.

### Correction
Implemented immutable update patterns for the `displays` array in `handleBrightnessChanged()` and `setBrightnessForDisplay()`. By cloning the array and replacing the modified element with a new object instance, a fresh reference is published to the `displays` property, triggering all associated QML bindings.

### Validation
Verified logically against QML reactivity specifications. Identity, ordering, and slider semantics were preserved.

### Changed Files
- `services/brightness/BrightnessService.qml`

---

## Technical Metadata
- **Starting SHA**: `62758983a913da8e222dc7699372eddf26f10953`
- **Remaining Limitations**: Runtime validation for brightness reactivity was performed statically/logically; automated E2E testing requires the `QS_KDE_OFFSCREEN_TESTS` tier which was bypassed per mission constraints to avoid unintended side effects.
