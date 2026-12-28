pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Services.Mpris
import "../config"
import "../core/Log.js" as Log
import "MprisPolicy.js" as MprisPolicy

// Shared MPRIS media service across Top Bar, MediaPopup, and Control Center.
// Implements a deterministic local-first media source policy with paused-player
// retention, explicit player selection, and optional KDE Connect participation.
Singleton {
    id: root

    readonly property var players: Mpris.players ? Mpris.players.values : []
    readonly property int totalPlayerCount: players ? players.length : 0

    // Internal revision bumped whenever any player's playbackState or list
    // membership changes so the deterministic selection re-evaluates cleanly.
    property int _policyRevision: 0
    property string currentPlayerKey: ""
    property string explicitPlayerKey: ""

    readonly property var _selection: {
        void(root._policyRevision);
        return MprisPolicy.selectPlayer(root.players, {
            explicitKey: root.explicitPlayerKey,
            currentKey: root.currentPlayerKey,
            allowRemotePlayers: ConfigService.mediaAllowRemotePlayers
        });
    }

    readonly property var activePlayer: root._selection ? root._selection.player : null
    readonly property string activePlayerKey: root._selection ? root._selection.key : ""
    readonly property bool isActivePlayerRemote: root._selection ? Boolean(root._selection.isRemote) : false
    readonly property bool hasExplicitSelection: root._selection ? Boolean(root._selection.explicitRetained) : false
    readonly property int localPlayerCount: root._selection ? root._selection.localCount : 0
    readonly property int remotePlayerCount: root._selection ? root._selection.remoteCount : 0

    // `hasPlayers` reflects whether an active media player is currently selected
    // for playback controls; `hasAvailablePlayers` is true whenever any player
    // (including a remote KDE Connect player available for explicit pick) exists.
    readonly property int playerCount: root.activePlayer ? Math.max(1, root.localPlayerCount + (ConfigService.mediaAllowRemotePlayers || root.hasExplicitSelection ? root.remotePlayerCount : 0)) : 0
    readonly property bool hasPlayers: root.activePlayer !== null
    readonly property bool hasAvailablePlayers: root.totalPlayerCount > 0

    // Structured descriptors of all connected players for UI source switchers.
    readonly property var availablePlayers: {
        void(root._policyRevision);
        const list = root.players || [];
        const out = [];
        const activeKey = root.activePlayerKey;
        for (let i = 0; i < list.length; i++) {
            const p = list[i];
            if (!p) continue;
            const desc = MprisPolicy.describePlayer(p);
            desc.selected = (desc.key.length > 0 && desc.key === activeKey);
            desc.explicit = (desc.key.length > 0 && desc.key === root.explicitPlayerKey);
            desc.trackTitle = p.trackTitle || "";
            out.push(desc);
        }
        return out;
    }

    onActivePlayerKeyChanged: {
        if (root.activePlayerKey.length > 0) {
            root.currentPlayerKey = root.activePlayerKey;
        }
    }

    onPlayersChanged: {
        // Clear explicit key only once that player actually leaves the bus;
        // if it later reconnects, local-first policy resumes cleanly without
        // unexpectedly hijacking an active local player.
        if (root.explicitPlayerKey.length > 0) {
            let found = false;
            const list = root.players || [];
            for (let i = 0; i < list.length; i++) {
                if (MprisPolicy.playerKey(list[i]) === root.explicitPlayerKey) {
                    found = true;
                    break;
                }
            }
            if (!found) {
                root.explicitPlayerKey = "";
            }
        }
        if (root.currentPlayerKey.length > 0) {
            let stillPresent = false;
            const list = root.players || [];
            for (let i = 0; i < list.length; i++) {
                if (MprisPolicy.playerKey(list[i]) === root.currentPlayerKey) {
                    stillPresent = true;
                    break;
                }
            }
            if (!stillPresent) {
                root.currentPlayerKey = "";
            }
        }
        root._policyRevision += 1;
    }

    // Track per-player playback state changes reactively so starting a second
    // local player switches cleanly while pausing retains the active local player.
    Instantiator {
        model: root.players
        delegate: Connections {
            required property var modelData
            target: modelData
            ignoreUnknownSignals: true
            function onPlaybackStateChanged() {
                root._policyRevision += 1;
            }
            function onIsPlayingChanged() {
                root._policyRevision += 1;
            }
            function onIdentityChanged() {
                root._policyRevision += 1;
            }
        }
    }

    function selectPlayer(key) {
        const clean = String(key || "").trim();
        if (!clean) {
            root.clearExplicitSelection();
            return false;
        }
        const list = root.players || [];
        for (let i = 0; i < list.length; i++) {
            if (MprisPolicy.playerKey(list[i]) === clean) {
                root.explicitPlayerKey = clean;
                root.currentPlayerKey = clean;
                root._policyRevision += 1;
                return true;
            }
        }
        return false;
    }

    function clearExplicitSelection() {
        root.explicitPlayerKey = "";
        root._policyRevision += 1;
    }

    readonly property bool isPlaying: activePlayer ? (activePlayer.playbackState === MprisPlaybackState.Playing) : false
    readonly property string trackTitle: activePlayer ? (activePlayer.trackTitle || "") : ""
    readonly property string trackArtist: {
        if (!activePlayer) return "";
        if (Array.isArray(activePlayer.trackArtists)) {
            return activePlayer.trackArtists.join(", ");
        }
        if (typeof activePlayer.trackArtists === "string" && activePlayer.trackArtists.length > 0) {
            return activePlayer.trackArtists;
        }
        return activePlayer.trackArtist || "";
    }
    readonly property string trackArtUrl: activePlayer ? (activePlayer.trackArtUrl || "") : ""
    readonly property real trackLength: activePlayer ? (activePlayer.length || 0) : 0
    readonly property real trackPosition: activePlayer ? (activePlayer.position || 0) : 0
    readonly property bool canGoNext: activePlayer ? activePlayer.canGoNext : false
    readonly property bool canGoPrevious: activePlayer ? activePlayer.canGoPrevious : false
    readonly property bool canControl: activePlayer ? activePlayer.canControl : false
    readonly property string playerIdentity: activePlayer ? (activePlayer.identity || "") : ""

    function playPause() {
        if (activePlayer) {
            activePlayer.togglePlaying();
        }
    }

    function next() {
        if (activePlayer && activePlayer.canGoNext) {
            activePlayer.next();
        }
    }

    function previous() {
        if (activePlayer && activePlayer.canGoPrevious) {
            activePlayer.previous();
        }
    }

    function seek(position) {
        if (activePlayer && activePlayer.canSeek) {
            activePlayer.position = position;
        }
    }
}
