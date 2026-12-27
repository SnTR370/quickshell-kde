pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Services.Pipewire
import "../core/Log.js" as Log
import "../applications/LaunchEnv.js" as LaunchEnv
import "AudioPolicy.js" as AudioPolicy

Singleton {
    id: root

    readonly property var _allNodes: (Pipewire.nodes && Pipewire.nodes.values) ? Pipewire.nodes.values : []
    readonly property var _candidateNodes: {
        const res = [];
        if (Pipewire.defaultAudioSink) res.push(Pipewire.defaultAudioSink);
        if (Pipewire.defaultAudioSource) res.push(Pipewire.defaultAudioSource);
        for (let i = 0; i < _allNodes.length; i++) {
            const n = _allNodes[i];
            if (n && !n.isStream && n.audio !== null && res.indexOf(n) === -1) {
                res.push(n);
            }
        }
        return res;
    }

    PwObjectTracker {
        objects: root._candidateNodes
    }

    readonly property bool ready: Pipewire.ready
    readonly property var defaultSink: Pipewire.defaultAudioSink
    readonly property var defaultSource: Pipewire.defaultAudioSource

    readonly property var outputDevices: AudioPolicy.filterOutputDevices(root._allNodes, root.defaultSink ? root.defaultSink.id : -1)
    readonly property var inputDevices: AudioPolicy.filterInputDevices(root._allNodes, root.defaultSource ? root.defaultSource.id : -1)

    readonly property real volume: (defaultSink && defaultSink.audio) ? defaultSink.audio.volume : 0.0
    readonly property bool muted: (defaultSink && defaultSink.audio) ? defaultSink.audio.muted : false
    readonly property string sinkDescription: AudioPolicy.deviceDisplayName(defaultSink, "Default Output")

    readonly property real inputVolume: (defaultSource && defaultSource.audio) ? defaultSource.audio.volume : 0.0
    readonly property bool inputMuted: (defaultSource && defaultSource.audio) ? defaultSource.audio.muted : false
    readonly property string sourceDescription: AudioPolicy.deviceDisplayName(defaultSource, "Default Microphone")

    readonly property bool isHeadphone: AudioPolicy.deviceIcon(defaultSink, true) === "audio-headphones"

    function deviceName(node, isOutput) {
        return AudioPolicy.deviceDisplayName(node, isOutput ? "Output Device" : "Input Device");
    }

    function deviceIcon(node, isOutput) {
        return AudioPolicy.deviceIcon(node, isOutput);
    }

    function selectOutputDevice(node) {
        if (!node) return false;
        if (Pipewire.ready) {
            Pipewire.preferredDefaultAudioSink = node;
            return true;
        }
        if (node.id !== undefined && Number(node.id) > 0) {
            Quickshell.execDetached(["wpctl", "set-default", String(node.id)]);
            return true;
        }
        return false;
    }

    function selectInputDevice(node) {
        if (!node) return false;
        if (Pipewire.ready) {
            Pipewire.preferredDefaultAudioSource = node;
            return true;
        }
        if (node.id !== undefined && Number(node.id) > 0) {
            Quickshell.execDetached(["wpctl", "set-default", String(node.id)]);
            return true;
        }
        return false;
    }

    function triggerNativeVolumeOSD(percent, maxPercent) {
        const max = maxPercent !== undefined ? maxPercent : 150;
        Quickshell.execDetached(["qdbus6", "org.kde.plasmashell", "/org/kde/osdService", "org.kde.osdService.volumeChanged", String(percent), String(max)]);
    }

    function triggerNativeMicOSD(percent) {
        Quickshell.execDetached(["qdbus6", "org.kde.plasmashell", "/org/kde/osdService", "org.kde.osdService.microphoneVolumeChanged", String(percent)]);
    }

    function setVolume(val, showOsd) {
        const clamped = Math.max(0.0, Math.min(1.5, val));
        if (defaultSink && defaultSink.audio) {
            defaultSink.audio.volume = clamped;
        } else {
            Quickshell.execDetached(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", String(clamped)]);
        }
        if (showOsd) {
            triggerNativeVolumeOSD(Math.round(clamped * 100), 150);
        }
    }

    function increaseVolume(step) {
        // Invoke KDE native KMix shortcut for system volume stepping and native 0..150 OSD feedback
        Quickshell.execDetached(["qdbus6", "org.kde.kglobalaccel", "/component/kmix", "org.kde.kglobalaccel.Component.invokeShortcut", "increase_volume"]);
    }

    function decreaseVolume(step) {
        // Invoke KDE native KMix shortcut for system volume stepping and native 0..150 OSD feedback
        Quickshell.execDetached(["qdbus6", "org.kde.kglobalaccel", "/component/kmix", "org.kde.kglobalaccel.Component.invokeShortcut", "decrease_volume"]);
    }

    function toggleMute() {
        Quickshell.execDetached(["qdbus6", "org.kde.kglobalaccel", "/component/kmix", "org.kde.kglobalaccel.Component.invokeShortcut", "mute"]);
    }

    function toggleInputMute() {
        Quickshell.execDetached(["qdbus6", "org.kde.kglobalaccel", "/component/kmix", "org.kde.kglobalaccel.Component.invokeShortcut", "mic_mute"]);
    }

    function setInputVolume(val, showOsd) {
        const clamped = Math.max(0.0, Math.min(1.0, val));
        if (defaultSource && defaultSource.audio) {
            defaultSource.audio.volume = clamped;
        } else {
            Quickshell.execDetached(["wpctl", "set-volume", "@DEFAULT_AUDIO_SOURCE@", String(clamped)]);
        }
        if (showOsd) {
            triggerNativeMicOSD(Math.round(clamped * 100));
        }
    }

    function openVolumeControl() {
        const cmd = ["kcmshell6", "kcm_pulseaudio"];
        const envOverrides = LaunchEnv.userAppEnvironmentOverrides({
            home: Quickshell.env("HOME"),
            xdgConfigHome: Quickshell.env("XDG_CONFIG_HOME"),
            xdgCacheHome: Quickshell.env("XDG_CACHE_HOME"),
            xdgRuntimeDir: Quickshell.env("XDG_RUNTIME_DIR"),
            userXdgConfigHome: Quickshell.env("QS_KDE_USER_XDG_CONFIG_HOME"),
            userXdgCacheHome: Quickshell.env("QS_KDE_USER_XDG_CACHE_HOME")
        });
        if (envOverrides) {
            Quickshell.execDetached({ command: cmd, environment: envOverrides });
        } else {
            Quickshell.execDetached(cmd);
        }
    }
}
