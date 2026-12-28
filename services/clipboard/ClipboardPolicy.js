.pragma library

// Pure policy helpers for native KDE Klipper clipboard history integration
// (no QML or D-Bus dependencies; unit-testable in Node vm).
//
// Safety & privacy invariants:
//   - Fail-closed ownership verification: never load KlipperHost unless the
//     D-Bus `NameHasOwner("org.kde.klipper")` probe succeeded (`ownerChecked`
//     AND `ownerCheckOk`) and confirmed NO external owner exists.
//   - Zero competition: if Plasma (or any external KDE service) owns
//     `org.kde.klipper`, stay strictly hands-off ("external").
//   - Privacy: reasons strictly about service ownership and plugin
//     availability — NEVER accepts, inspects, stores, or logs clipboard data.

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

    // Fail-closed: if the D-Bus ownership probe has not yet run, wait before
    // loading; if the probe itself failed (e.g. missing qdbus6 / bus error),
    // report unavailable and NEVER risk competing with an unchecked owner.
    var checked = ctx.ownerChecked === undefined ? true : Boolean(ctx.ownerChecked);
    var checkOk = ctx.ownerCheckOk === undefined ? true : Boolean(ctx.ownerCheckOk);

    if (!checked) {
        return {
            mode: "starting",
            shouldLoadHost: false,
            canOpenHistory: false
        };
    }

    if (!checkOk || ctx.hostFailed) {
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
