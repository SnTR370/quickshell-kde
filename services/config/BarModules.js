.pragma library

// Pure Top Bar module visibility helpers (no QML dependencies; unit-testable
// in Node vm).
//
// Visibility is stored as an independent map { moduleId: boolean } where
// omitted keys default to visible (true). Filtering slot lists preserves each
// module's configured slot and order, leaves zero empty layout gaps when
// hidden, and allows every module to be toggled independently without
// disabling underlying system services or Control Center panels.

function sanitizeVisibilityMap(rawMap, validModuleIds) {
    var out = {};
    if (!rawMap || typeof rawMap !== "object" || Array.isArray(rawMap)) {
        return out;
    }
    var validSet = null;
    if (Array.isArray(validModuleIds) && validModuleIds.length > 0) {
        validSet = {};
        for (var i = 0; i < validModuleIds.length; i++) {
            validSet[String(validModuleIds[i])] = true;
        }
    }
    var keys = Object.keys(rawMap);
    for (var k = 0; k < keys.length; k++) {
        var id = String(keys[k] || "").trim();
        if (!id) continue;
        if (validSet && !validSet[id]) continue;
        if (typeof rawMap[id] === "boolean") {
            out[id] = rawMap[id];
        }
    }
    return out;
}

function isModuleVisible(visibilityMap, moduleId) {
    var id = String(moduleId || "").trim();
    if (!id) return false;
    if (!visibilityMap || typeof visibilityMap !== "object") return true;
    if (visibilityMap[id] === false) return false;
    return true;
}

function setModuleVisible(visibilityMap, moduleId, visible, validModuleIds) {
    var id = String(moduleId || "").trim();
    if (!id) return sanitizeVisibilityMap(visibilityMap, validModuleIds);
    if (Array.isArray(validModuleIds) && validModuleIds.length > 0 && validModuleIds.indexOf(id) === -1) {
        return sanitizeVisibilityMap(visibilityMap, validModuleIds);
    }
    var next = sanitizeVisibilityMap(visibilityMap, validModuleIds);
    next[id] = Boolean(visible);
    return next;
}

function filterVisibleSlot(slotList, visibilityMap) {
    if (!slotList || typeof slotList === "string" || slotList.length === undefined) {
        return [];
    }
    var out = [];
    for (var i = 0; i < slotList.length; i++) {
        var id = slotList[i];
        if (typeof id === "string" && isModuleVisible(visibilityMap, id)) {
            out.push(id);
        }
    }
    return out;
}

function hiddenModuleCount(visibilityMap, validModuleIds) {
    if (!Array.isArray(validModuleIds)) return 0;
    var count = 0;
    for (var i = 0; i < validModuleIds.length; i++) {
        if (!isModuleVisible(visibilityMap, validModuleIds[i])) count += 1;
    }
    return count;
}

function moduleSlotName(moduleId, leftSlots, centerSlots, rightSlots, defaultSlot) {
    var id = String(moduleId || "");
    if (Array.isArray(leftSlots) && leftSlots.indexOf(id) !== -1) return "left";
    if (Array.isArray(centerSlots) && centerSlots.indexOf(id) !== -1) return "center";
    if (Array.isArray(rightSlots) && rightSlots.indexOf(id) !== -1) return "right";
    return defaultSlot || "right";
}
