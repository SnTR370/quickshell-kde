.pragma library

// Pure PipeWire audio device filtering, naming, icon & sorting helpers.
// Zero QML/Qt dependencies so every rule is unit-testable under Node vm.

function _isMonitorSource(node) {
    if (!node) return false;
    var name = String(node.name || "").toLowerCase();
    if (name.indexOf(".monitor") !== -1) return true;
    var desc = String(node.description || "").toLowerCase();
    if (desc.indexOf("monitor of ") === 0) return true;
    var props = node.properties || {};
    var mediaClass = String(props["media.class"] || "").toLowerCase();
    if (mediaClass === "audio/sink" && !node.isSink) return true;
    if (String(props["node.virtual"] || "").toLowerCase() === "true" && mediaClass.indexOf("monitor") !== -1) {
        return true;
    }
    return false;
}

function isAudioOutputNode(node) {
    if (!node || node.isStream) return false;
    if (!node.isSink) return false;
    if (node.audio === null || node.audio === undefined) return false;
    var props = node.properties || {};
    var mediaClass = String(props["media.class"] || "");
    if (mediaClass && mediaClass.indexOf("Audio/Sink") === -1 && mediaClass.indexOf("Audio/Duplex") === -1) {
        return false;
    }
    return true;
}

function isAudioInputNode(node) {
    if (!node || node.isStream) return false;
    if (node.isSink) return false;
    if (node.audio === null || node.audio === undefined) return false;
    if (_isMonitorSource(node)) return false;
    var props = node.properties || {};
    var mediaClass = String(props["media.class"] || "");
    if (mediaClass && mediaClass.indexOf("Audio/Source") === -1 && mediaClass.indexOf("Audio/Duplex") === -1) {
        return false;
    }
    return true;
}

function deviceDisplayName(node, fallback) {
    if (!node) return fallback || "Audio Device";
    var nick = String(node.nickname || "").trim();
    var desc = String(node.description || "").trim();
    var name = String(node.name || "").trim();
    var props = node.properties || {};
    var propDesc = String(props["node.description"] || "").trim();
    if (nick && nick !== name) return nick;
    if (desc) return desc;
    if (propDesc) return propDesc;
    if (name) return name;
    return fallback || "Audio Device";
}

function deviceIcon(node, isOutput) {
    if (!isOutput) return "audio-input-microphone";
    var text = (deviceDisplayName(node, "") + " " + String(node && node.name ? node.name : "")).toLowerCase();
    if (text.indexOf("headphone") !== -1 || text.indexOf("headset") !== -1 || text.indexOf("earphone") !== -1 || text.indexOf("buds") !== -1 || text.indexOf("bluez") !== -1 || text.indexOf("bluetooth") !== -1) {
        return "audio-headphones";
    }
    if (text.indexOf("hdmi") !== -1 || text.indexOf("displayport") !== -1 || text.indexOf("monitor") !== -1) {
        return "video-display";
    }
    return "audio-speakers";
}

function sortDevices(nodes, activeId) {
    if (!nodes || !nodes.length) return [];
    var copy = nodes.slice();
    copy.sort(function(a, b) {
        var aAct = (activeId !== undefined && activeId !== null && a && a.id === activeId) ? 1 : 0;
        var bAct = (activeId !== undefined && activeId !== null && b && b.id === activeId) ? 1 : 0;
        if (aAct !== bAct) return bAct - aAct;
        return deviceDisplayName(a, "").localeCompare(deviceDisplayName(b, ""));
    });
    return copy;
}

function filterOutputDevices(nodes, activeId) {
    if (!nodes || !nodes.length) return [];
    var res = [];
    for (var i = 0; i < nodes.length; i++) {
        if (isAudioOutputNode(nodes[i])) res.push(nodes[i]);
    }
    return sortDevices(res, activeId);
}

function filterInputDevices(nodes, activeId) {
    if (!nodes || !nodes.length) return [];
    var res = [];
    for (var i = 0; i < nodes.length; i++) {
        if (isAudioInputNode(nodes[i])) res.push(nodes[i]);
    }
    return sortDevices(res, activeId);
}
