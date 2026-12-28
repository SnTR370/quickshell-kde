.pragma library

// Pure policy helpers for native KDE Klipper clipboard history integration
// (no QML or D-Bus dependencies; unit-testable in Node vm).
//
// Privacy invariant: this policy only reasons about service ownership and
// plugin availability — it NEVER accepts, inspects, stores, or logs clipboard
// contents.

function resolveMode(ctx) {
    if (!ctx || typeof ctx !== "object") {
        return {
            mode: "unavailable",
            shouldLoadHost: false,
            canOpenHistory: false
        };
    }

    if (!ctx.isLiveKdeSession) {
        return {
            mode: "unavailable",
            shouldLoadHost: false,
            canOpenHistory: false
        };
    }

    // If Plasma (or another KDE component) already owns org.kde.klipper, stay
    // completely hands-off so there is never a duplicate Klipper instance.
    if (ctx.externalOwnerActive) {
        return {
            mode: "external",
            shouldLoadHost: false,
            canOpenHistory: true
        };
    }

    if (!ctx.enabled) {
        return {
            mode: "disabled",
            shouldLoadHost: false,
            canOpenHistory: false
        };
    }

    if (ctx.hostFailed) {
        return {
            mode: "unavailable",
            shouldLoadHost: false,
            canOpenHistory: false
        };
    }

    return {
        mode: ctx.hostLoaded ? "hosted" : "starting",
        shouldLoadHost: true,
        canOpenHistory: Boolean(ctx.hostLoaded)
    };
}
