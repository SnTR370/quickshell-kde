pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Services.Mpris
import "../config"
import "MprisPolicy.js" as MprisPolicy

// Shared MPRIS media service across Top Bar, MediaPopup, and Control Center.
// Implements a deterministic, acyclic local-first media source policy with
// paused-player retention, explicit player selection, optional KDE Connect
// participation, and strict MPRIS capability gating for transport actions.
Singleton {
    id: root

    readonly property var players: Mpris.players ? Mpris.players.values : []
    readonly property int totalPlayerCount: players ? players.length : 0

    // Retained policy state — mutated exclusively inside recomputeSelection()
    // and selectPlayer()/clearExplicitSelection() so no declarative binding
    // reads and writes the same selection property (zero binding loops).
    property string currentPlayerKey: ""
    property string explicitPlayerKey: ""
    property bool _recomputing: false

    // Resolved active selection state updated atomically by recomputeSelection().
    property var activePlayer: null
    property string activePlayerKey: ""
    property bool isActivePlayerRemote: false
    property bool hasExplicitSelection: false
    property int localPlayerCount: 0
    property int remotePlayerCount: 0
    property var availablePlayers: []

    // `hasPlayers` reflects whether an active media player is currently selected
    // for playback controls; `hasAvailablePlayers` is true whenever any player
    // (including a remote KDE Connect player available for explicit pick) exists.
    readonly property int playerCount: root.activePlayer
        ? Math.max(1, root.localPlayerCount + ((ConfigService.mediaAllowRemotePlayers || root.hasExplicitSelection) ? root.remotePlayerCount : 0))
        : 0
    readonly property bool hasPlayers: root.activePlayer !== null
    readonly property bool hasAvailablePlayers: root.totalPlayerCount > 0

    function _playerPresent(list, key) {
        if (!key || !list) return false;
        for (let i = 0; i < list.length; i++) {
            if (MprisPolicy.playerKey(list[i]) === key) {
                return true;
            }
        }
        return false;
    }

    function _buildAvailablePlayers(list, activeKey, explicitKey) {
        const out = [];
        for (let i = 0; i < list.length; i++) {
            const p = list[i];
            if (!p) continue;
            const desc = MprisPolicy.describePlayer(p);
            desc.selected = (desc.key.length > 0 && desc.key === activeKey);
            desc.explicit = (desc.key.length > 0 && desc.key === explicitKey);
            desc.trackTitle = p.trackTitle || "";
            out.push(desc);
        }
        return out;
    }

    function recomputeSelection() {
        if (root._recomputing) return;
        root._recomputing = true;
        try {
            const list = root.players || [];

            // Clear explicit or retained keys only once that player has
            // actually disappeared from the MPRIS bus.
            if (root.explicitPlayerKey.length > 0 && !root._playerPresent(list, root.explicitPlayerKey)) {
                root.explicitPlayerKey = "";
            }
            if (root.currentPlayerKey.length > 0 && !root._playerPresent(list, root.currentPlayerKey)) {
                root.currentPlayerKey = "";
            }

            const sel = MprisPolicy.selectPlayer(list, {
                explicitKey: root.explicitPlayerKey,
                currentKey: root.currentPlayerKey,
                allowRemotePlayers: ConfigService.mediaAllowRemotePlayers
            });

            const nextPlayer = sel ? sel.player : null;
            const nextKey = sel ? sel.key : "";
            const nextRemote = sel ? Boolean(sel.isRemote) : false;
            const nextExplicit = sel ? Boolean(sel.explicitRetained) : false;
            const nextLocalCount = sel ? sel.localCount : 0;
            const nextRemoteCount = sel ? sel.remoteCount : 0;

            // Preserve the last appropriate local player key across temporary
            // explicit remote selections so clicking Auto returns cleanly to
            // the previously active local player rather than jumping elsewhere.
            if (nextPlayer && !nextRemote) {
                root.currentPlayerKey = nextKey;
            } else if (!nextExplicit) {
                root.currentPlayerKey = nextKey;
            }
            if (root.activePlayer !== nextPlayer) root.activePlayer = nextPlayer;
            if (root.activePlayerKey !== nextKey) root.activePlayerKey = nextKey;
            if (root.isActivePlayerRemote !== nextRemote) root.isActivePlayerRemote = nextRemote;
            if (root.hasExplicitSelection !== nextExplicit) root.hasExplicitSelection = nextExplicit;
            if (root.localPlayerCount !== nextLocalCount) root.localPlayerCount = nextLocalCount;
            if (root.remotePlayerCount !== nextRemoteCount) root.remotePlayerCount = nextRemoteCount;
            root.availablePlayers = root._buildAvailablePlayers(list, nextKey, root.explicitPlayerKey);
        } finally {
            root._recomputing = false;
        }
    }

    Component.onCompleted: root.recomputeSelection()
    onPlayersChanged: root.recomputeSelection()

    Connections {
        target: ConfigService
        function onMediaAllowRemotePlayersChanged() {
            root.recomputeSelection();
        }
    }

    // Track per-player playback state and capability changes reactively so
    // starting a second local player switches cleanly while pausing retains the
    // active local player, and source chips reflect live state.
    Instantiator {
        model: root.players
        delegate: Connections {
            required property var modelData
            target: modelData
            ignoreUnknownSignals: true
            function onPlaybackStateChanged() {
                root.recomputeSelection();
            }
            function onIsPlayingChanged() {
                root.recomputeSelection();
            }
            function onIdentityChanged() {
                root.recomputeSelection();
            }
            function onDesktopEntryChanged() {
                root.recomputeSelection();
            }
            function onTrackTitleChanged() {
                root.recomputeSelection();
            }
            function onCanControlChanged() {
                root.recomputeSelection();
            }
            function onCanPlayChanged() {
                root.recomputeSelection();
            }
            function onCanPauseChanged() {
                root.recomputeSelection();
            }
        }
    }

    // Selecting a source ONLY updates selection state — never toggles playback.
    function selectPlayer(key) {
        const clean = String(key || "").trim();
        if (!clean) {
            root.clearExplicitSelection();
            return false;
        }
        const list = root.players || [];
        let picked = null;
        for (let i = 0; i < list.length; i++) {
            if (MprisPolicy.playerKey(list[i]) === clean) {
                picked = list[i];
                break;
            }
        }
        if (!picked) {
            return false;
        }
        root.explicitPlayerKey = clean;
        if (!MprisPolicy.isRemotePlayer(picked)) {
            root.currentPlayerKey = clean;
        }
        root.recomputeSelection();
        return true;
    }

    function clearExplicitSelection() {
        root.explicitPlayerKey = "";
        root.recomputeSelection();
    }

    // Reactive properties read directly from root.activePlayer so Qt registers
    // all native MprisPlayer property-change dependencies cleanly.
    readonly property bool isPlaying: root.activePlayer
        ? (root.activePlayer.playbackState === MprisPlaybackState.Playing || root.activePlayer.isPlaying === true)
        : false
    readonly property string trackTitle: root.activePlayer ? (root.activePlayer.trackTitle || "") : ""
    readonly property string trackArtist: {
        if (!root.activePlayer) return "";
        if (Array.isArray(root.activePlayer.trackArtists)) {
            return root.activePlayer.trackArtists.join(", ");
        }
        if (typeof root.activePlayer.trackArtists === "string" && root.activePlayer.trackArtists.length > 0) {
            return root.activePlayer.trackArtists;
        }
        return root.activePlayer.trackArtist || "";
    }
    readonly property string trackArtUrl: root.activePlayer ? (root.activePlayer.trackArtUrl || "") : ""
    readonly property real trackLength: root.activePlayer ? (root.activePlayer.length || 0) : 0
    readonly property real trackPosition: root.activePlayer ? (root.activePlayer.position || 0) : 0
    readonly property bool canControl: root.activePlayer ? Boolean(root.activePlayer.canControl) : false
    readonly property bool canPlay: root.activePlayer
        ? MprisPolicy.canPlayFromFlags(Boolean(root.activePlayer.canControl), Boolean(root.activePlayer.canPlay))
        : false
    readonly property bool canPause: root.activePlayer
        ? MprisPolicy.canPauseFromFlags(Boolean(root.activePlayer.canControl), Boolean(root.activePlayer.canPause))
        : false
    readonly property bool canTogglePlaying: root.activePlayer
        ? MprisPolicy.canToggleFromFlags(root.isPlaying, root.canControl, Boolean(root.activePlayer.canPlay), Boolean(root.activePlayer.canPause))
        : false
    readonly property bool canGoNext: root.canControl && Boolean(root.activePlayer && root.activePlayer.canGoNext)
    readonly property bool canGoPrevious: root.canControl && Boolean(root.activePlayer && root.activePlayer.canGoPrevious)
    readonly property bool canSeek: root.canControl && Boolean(root.activePlayer && root.activePlayer.canSeek)
    readonly property string playerIdentity: root.activePlayer ? (root.activePlayer.identity || "") : ""

    function play() {
        if (!root.activePlayer || !MprisPolicy.canExecuteTransport(root.activePlayer, "play")) {
            return false;
        }
        if (typeof root.activePlayer.play === "function") {
            root.activePlayer.play();
            return true;
        }
        return false;
    }

    function pause() {
        if (!root.activePlayer || !MprisPolicy.canExecuteTransport(root.activePlayer, "pause")) {
            return false;
        }
        if (typeof root.activePlayer.pause === "function") {
            root.activePlayer.pause();
            return true;
        }
        return false;
    }

    function playPause() {
        if (!root.activePlayer) return false;
        const action = MprisPolicy.resolvePlayPauseAction(root.activePlayer);
        if (action === "pause") {
            return root.pause();
        }
        if (action === "play") {
            return root.play();
        }
        return false;
    }

    function next() {
        if (!root.activePlayer || !MprisPolicy.canExecuteTransport(root.activePlayer, "next")) {
            return false;
        }
        if (typeof root.activePlayer.next === "function") {
            root.activePlayer.next();
            return true;
        }
        return false;
    }

    function previous() {
        if (!root.activePlayer || !MprisPolicy.canExecuteTransport(root.activePlayer, "previous")) {
            return false;
        }
        if (typeof root.activePlayer.previous === "function") {
            root.activePlayer.previous();
            return true;
        }
        return false;
    }

    function seek(position) {
        if (!root.activePlayer || !MprisPolicy.canExecuteTransport(root.activePlayer, "seek")) {
            return false;
        }
        const pos = Number(position);
        if (!Number.isFinite(pos) || pos < 0) return false;
        root.activePlayer.position = pos;
        return true;
    }
}
