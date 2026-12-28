.pragma library

// Deterministic, shared MPRIS media source selection policy (no QML
// dependencies; unit-testable in Node vm).
//
// Classifies local vs remote players strictly from verified MPRIS D-Bus and
// desktop-entry metadata (never fragile title/name guessing):
//   - KDE Connect exports remote phone players under the verified D-Bus prefix
//     "org.mpris.MediaPlayer2.kdeconnect" and/or desktopEntry containing
//     "kdeconnect".
//
// Selection rules:
//   1. Explicit user selection (`explicitKey`) always wins while that player
//      remains connected (supports picking any local OR remote player).
//   2. Otherwise, local players are strictly preferred by default:
//      a. If the currently retained player (`currentKey`) is still present and
//         local:
//         - Switch ONLY if it is NOT playing AND another local player is
//           actively Playing.
//         - Otherwise RETAIN the current local player (never unexpectedly jump
//           to KDE Connect or another idle player when local playback pauses).
//      b. Else select the first Playing local player.
//      c. Else select the first local player.
//   3. If NO local players exist:
//      a. When `allowRemotePlayers` is true, select the first Playing remote
//         player, else retain `currentKey` if still present, else first remote.
//      b. When `allowRemotePlayers` is false (default), return null for auto
//         selection (remote players remain visible for explicit selection).

var KDECONNECT_DBUS_PREFIX = "org.mpris.mediaplayer2.kdeconnect";

function playerKey(player) {
    if (!player || typeof player !== "object") return "";
    var dbus = String(player.dbusName || "").trim();
    if (dbus) return dbus;
    var uid = String(player.uniqueId || "").trim();
    if (uid) return uid;
    var desktop = String(player.desktopEntry || "").trim();
    if (desktop) return "desktop:" + desktop;
    var ident = String(player.identity || "").trim();
    return ident ? ("identity:" + ident) : "";
}

function isRemotePlayer(player) {
    if (!player || typeof player !== "object") return false;
    var dbus = String(player.dbusName || "").trim().toLowerCase();
    if (dbus.indexOf(KDECONNECT_DBUS_PREFIX) === 0) {
        return true;
    }
    var desktop = String(player.desktopEntry || "").trim().toLowerCase().replace(/\.desktop$/, "");
    if (desktop === "org.kde.kdeconnect" ||
        desktop === "org.kde.kdeconnect.daemon" ||
        desktop === "org.kde.kdeconnect.app" ||
        desktop === "kdeconnect" ||
        desktop.indexOf("org.kde.kdeconnect.") === 0) {
        return true;
    }
    return false;
}

function isPlayingPlayer(player) {
    if (!player || typeof player !== "object") return false;
    if (player.isPlaying === true) return true;
    // Quickshell MprisPlaybackState.Playing === 1 (or string "Playing" in mocks)
    if (player.playbackState === 1 || player.playbackState === "Playing") return true;
    return false;
}

function describePlayer(player) {
    var key = playerKey(player);
    var remote = isRemotePlayer(player);
    var caps = playerCapabilities(player);
    return {
        key: key,
        isRemote: remote,
        isLocal: !remote,
        isPlaying: isPlayingPlayer(player),
        canControl: caps.canControl,
        canPlay: caps.canPlay,
        canPause: caps.canPause,
        canTogglePlaying: caps.canTogglePlaying,
        canGoNext: caps.canGoNext,
        canGoPrevious: caps.canGoPrevious,
        canSeek: caps.canSeek,
        identity: String((player && player.identity) ? player.identity : ""),
        dbusName: String((player && player.dbusName) ? player.dbusName : ""),
        desktopEntry: String((player && player.desktopEntry) ? player.desktopEntry : "")
    };
}

function canPlayFromFlags(canControl, canPlay) {
    return Boolean(canControl) && Boolean(canPlay);
}

function canPauseFromFlags(canControl, canPause) {
    return Boolean(canControl) && Boolean(canPause);
}

function canToggleFromFlags(isPlaying, canControl, canPlay, canPause) {
    if (!canControl) return false;
    return isPlaying ? Boolean(canPause) : Boolean(canPlay);
}

function playerCapabilities(player) {
    if (!player || typeof player !== "object") {
        return {
            canControl: false,
            canPlay: false,
            canPause: false,
            canTogglePlaying: false,
            canGoNext: false,
            canGoPrevious: false,
            canSeek: false
        };
    }
    var ctrl = Boolean(player.canControl);
    var playing = isPlayingPlayer(player);
    var canPlay = canPlayFromFlags(ctrl, player.canPlay);
    var canPause = canPauseFromFlags(ctrl, player.canPause);
    return {
        canControl: ctrl,
        canPlay: canPlay,
        canPause: canPause,
        canTogglePlaying: canToggleFromFlags(playing, ctrl, player.canPlay, player.canPause),
        canGoNext: ctrl && Boolean(player.canGoNext),
        canGoPrevious: ctrl && Boolean(player.canGoPrevious),
        canSeek: ctrl && Boolean(player.canSeek)
    };
}

// Resolve the exact safe MPRIS transport method for a play/pause request.
// Returns "pause", "play", or "none" so callers never invoke play() when
// canPlay is false, pause() when canPause is false, or any action when
// canControl is false.
function resolvePlayPauseAction(player) {
    if (!player || typeof player !== "object" || !player.canControl) {
        return "none";
    }
    if (isPlayingPlayer(player)) {
        return player.canPause ? "pause" : "none";
    }
    return player.canPlay ? "play" : "none";
}

function canExecuteTransport(player, action) {
    if (!player || typeof player !== "object" || !player.canControl) {
        return false;
    }
    switch (action) {
        case "play":
            return Boolean(player.canPlay);
        case "pause":
            return Boolean(player.canPause);
        case "playPause":
            return resolvePlayPauseAction(player) !== "none";
        case "next":
            return Boolean(player.canGoNext);
        case "previous":
            return Boolean(player.canGoPrevious);
        case "seek":
            return Boolean(player.canSeek);
        default:
            return false;
    }
}

function selectPlayer(players, options) {
    var opts = options || {};
    var explicitKey = String(opts.explicitKey || "").trim();
    var currentKey = String(opts.currentKey || "").trim();
    var allowRemote = Boolean(opts.allowRemotePlayers);

    var list = [];
    if (players && typeof players !== "string" && players.length !== undefined) {
        for (var i = 0; i < players.length; i++) {
            if (players[i]) list.push(players[i]);
        }
    }

    if (list.length === 0) {
        return {
            player: null,
            key: "",
            isRemote: false,
            explicitRetained: false,
            localCount: 0,
            remoteCount: 0
        };
    }

    var byKey = {};
    var locals = [];
    var remotes = [];
    for (var j = 0; j < list.length; j++) {
        var p = list[j];
        var k = playerKey(p);
        if (k && !byKey[k]) byKey[k] = p;
        if (isRemotePlayer(p)) {
            remotes.push(p);
        } else {
            locals.push(p);
        }
    }

    function resultFor(target, explicitRetained) {
        if (!target) {
            return {
                player: null,
                key: "",
                isRemote: false,
                explicitRetained: false,
                localCount: locals.length,
                remoteCount: remotes.length
            };
        }
        return {
            player: target,
            key: playerKey(target),
            isRemote: isRemotePlayer(target),
            explicitRetained: Boolean(explicitRetained),
            localCount: locals.length,
            remoteCount: remotes.length
        };
    }

    // 1. Explicit selection survives while that player is present (local or remote).
    if (explicitKey && byKey[explicitKey]) {
        return resultFor(byKey[explicitKey], true);
    }

    // 2. Local-first deterministic selection.
    if (locals.length > 0) {
        var currentLocal = (currentKey && byKey[currentKey] && !isRemotePlayer(byKey[currentKey]))
            ? byKey[currentKey]
            : null;

        if (currentLocal) {
            if (isPlayingPlayer(currentLocal)) {
                return resultFor(currentLocal, false);
            }
            // Only switch away from a paused/stopped local player if ANOTHER
            // local player is actively Playing.
            for (var lp = 0; lp < locals.length; lp++) {
                if (locals[lp] !== currentLocal && isPlayingPlayer(locals[lp])) {
                    return resultFor(locals[lp], false);
                }
            }
            return resultFor(currentLocal, false);
        }

        for (var l = 0; l < locals.length; l++) {
            if (isPlayingPlayer(locals[l])) {
                return resultFor(locals[l], false);
            }
        }
        // Among non-playing local players, prefer one that actually advertises
        // playback capability over an idle unplayable browser/placeholder player.
        for (var c = 0; c < locals.length; c++) {
            var cand = locals[c];
            if (cand && cand.canControl !== false && (cand.canPlay !== false || cand.canPause !== false)) {
                if (cand.canPlay !== false) {
                    return resultFor(cand, false);
                }
            }
        }
        return resultFor(locals[0], false);
    }

    // 3. No local players present: remote players participate only when allowed.
    if (allowRemote && remotes.length > 0) {
        var currentRemote = (currentKey && byKey[currentKey] && isRemotePlayer(byKey[currentKey]))
            ? byKey[currentKey]
            : null;
        if (currentRemote && isPlayingPlayer(currentRemote)) {
            return resultFor(currentRemote, false);
        }
        for (var r = 0; r < remotes.length; r++) {
            if (isPlayingPlayer(remotes[r])) {
                return resultFor(remotes[r], false);
            }
        }
        return resultFor(currentRemote || remotes[0], false);
    }

    return resultFor(null, false);
}
