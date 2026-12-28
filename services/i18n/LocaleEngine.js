.pragma library

// Pure locale resolution and translation lookup helpers (no QML dependencies;
// unit-testable in Node vm).

var SUPPORTED_LANGUAGES = ["en", "tr"];
var DEFAULT_LANGUAGE = "en";

// Normalize locale identifiers such as "tr_TR.UTF-8", "tr-TR", "tr@euro",
// "en_GB.UTF-8", "C.UTF-8" into a supported two-letter language code ("en" or "tr").
function resolveLanguage(localeInput, overrideLanguage) {
    var ov = String(overrideLanguage === undefined || overrideLanguage === null ? "" : overrideLanguage).trim().toLowerCase();
    if (ov && ov !== "system" && ov !== "auto") {
        var ovCode = _extractLangCode(ov);
        if (SUPPORTED_LANGUAGES.indexOf(ovCode) !== -1) {
            return ovCode;
        }
    }

    var candidates = [];
    if (Array.isArray(localeInput)) {
        for (var i = 0; i < localeInput.length; i++) {
            if (localeInput[i]) candidates.push(String(localeInput[i]));
        }
    } else if (localeInput !== undefined && localeInput !== null) {
        var raw = String(localeInput);
        // Handle GNU LANGUAGE colon-separated preference lists (e.g. "tr_TR:tr:en_US")
        var parts = raw.split(":");
        for (var j = 0; j < parts.length; j++) {
            if (parts[j]) candidates.push(parts[j]);
        }
    }

    for (var k = 0; k < candidates.length; k++) {
        var item = candidates[k].trim();
        if (!item) continue;
        var lower = item.toLowerCase();
        if (lower === "c" || lower === "posix" || lower.indexOf("c.") === 0) {
            return DEFAULT_LANGUAGE;
        }
        var code = _extractLangCode(lower);
        if (SUPPORTED_LANGUAGES.indexOf(code) !== -1) {
            return code;
        }
    }
    return DEFAULT_LANGUAGE;
}

function _extractLangCode(raw) {
    var clean = String(raw || "").trim().toLowerCase();
    if (!clean) return "";
    clean = clean.split(".")[0];
    clean = clean.split("@")[0];
    clean = clean.replace(/-/g, "_");
    return clean.split("_")[0];
}

// Resolve a Qt locale name string (e.g. "tr_TR" or "en_US") for date/time
// formatting based on system locale and optional override.
function resolveQtLocaleName(systemLocaleName, overrideLanguage) {
    var ov = String(overrideLanguage === undefined || overrideLanguage === null ? "" : overrideLanguage).trim().toLowerCase();
    if (ov === "tr") return "tr_TR";
    if (ov === "en") return "en_US";
    var sys = String(systemLocaleName || "").trim();
    if (!sys || sys === "C" || sys === "POSIX") return "en_US";
    return sys.split(".")[0].split("@")[0].replace(/-/g, "_");
}

// Interpolate positional (%1, %2, ...) and named ({key}) placeholders.
function interpolate(template, params) {
    var out = String(template === undefined || template === null ? "" : template);
    if (params === undefined || params === null) return out;

    if (Array.isArray(params)) {
        for (var i = 0; i < params.length; i++) {
            var token = "%" + (i + 1);
            var val = params[i] === undefined || params[i] === null ? "" : String(params[i]);
            out = out.split(token).join(val);
        }
        return out;
    }

    if (typeof params === "object") {
        var keys = Object.keys(params);
        for (var k = 0; k < keys.length; k++) {
            var key = keys[k];
            var pVal = params[key] === undefined || params[key] === null ? "" : String(params[key]);
            out = out.split("{" + key + "}").join(pVal);
        }
        return out;
    }

    return out.split("%1").join(String(params));
}

// Look up a key in the active language catalog, falling back cleanly to
// English and finally to the key itself.
function translate(catalogs, lang, key, params) {
    var k = String(key === undefined || key === null ? "" : key);
    if (!k) return "";
    var active = catalogs && catalogs[lang] ? catalogs[lang] : null;
    var fallback = catalogs && catalogs[DEFAULT_LANGUAGE] ? catalogs[DEFAULT_LANGUAGE] : null;
    var raw = null;
    if (active && typeof active[k] === "string" && active[k].length > 0) {
        raw = active[k];
    } else if (fallback && typeof fallback[k] === "string" && fallback[k].length > 0) {
        raw = fallback[k];
    } else {
        raw = k;
    }
    return interpolate(raw, params);
}

function translatePlural(catalogs, lang, singularKey, pluralKey, count, params) {
    var n = Number(count);
    var useSingular = (n === 1);
    var merged = {};
    if (params && typeof params === "object" && !Array.isArray(params)) {
        var keys = Object.keys(params);
        for (var i = 0; i < keys.length; i++) merged[keys[i]] = params[keys[i]];
    }
    if (merged.count === undefined) merged.count = count;
    return translate(catalogs, lang, useSingular ? singularKey : pluralKey, merged);
}
