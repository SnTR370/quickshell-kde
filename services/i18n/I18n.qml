pragma Singleton
import QtQuick
import Quickshell
import "../config"
import "LocaleEngine.js" as LocaleEngine
import "translations/en.js" as EnCatalog
import "translations/tr.js" as TrCatalog

Singleton {
    id: root

    readonly property var _catalogs: ({
        "en": EnCatalog.MESSAGES,
        "tr": TrCatalog.MESSAGES
    })

    // Detect active KDE/Qt system locale from environment + Qt.locale().
    readonly property string systemLocaleName: {
        const envOrder = [
            Quickshell.env("LC_ALL"),
            Quickshell.env("LC_MESSAGES"),
            Quickshell.env("LANGUAGE"),
            Quickshell.env("LANG")
        ];
        for (let i = 0; i < envOrder.length; i++) {
            const raw = String(envOrder[i] || "").trim();
            if (raw.length > 0) {
                return raw.split(":")[0];
            }
        }
        return Qt.locale().name || "en_US";
    }

    readonly property string language: LocaleEngine.resolveLanguage(
        [
            Quickshell.env("LC_ALL"),
            Quickshell.env("LC_MESSAGES"),
            Quickshell.env("LANGUAGE"),
            Quickshell.env("LANG"),
            Qt.locale().name
        ],
        ConfigService.languageOverride
    )

    readonly property string qtLocaleName: LocaleEngine.resolveQtLocaleName(
        root.systemLocaleName,
        ConfigService.languageOverride
    )

    readonly property var locale: Qt.locale(root.qtLocaleName)

    function tr(key, params) {
        return LocaleEngine.translate(root._catalogs, root.language, key, params);
    }

    function trn(singularKey, pluralKey, count, params) {
        return LocaleEngine.translatePlural(root._catalogs, root.language, singularKey, pluralKey, count, params);
    }

    function formatTime(dateObj, includeSeconds) {
        const d = dateObj || new Date();
        return root.locale.toString(d, includeSeconds ? "hh:mm:ss" : "hh:mm");
    }

    function formatShortDate(dateObj) {
        const d = dateObj || new Date();
        return root.locale.toString(d, root.language === "tr" ? "d MMM ddd" : "ddd, d MMM");
    }

    function formatLongDate(dateObj) {
        const d = dateObj || new Date();
        return root.locale.toString(d, Locale.LongFormat);
    }

    function edgeLabel(edge) {
        switch (String(edge || "").toLowerCase()) {
            case "top": return root.tr("common.top");
            case "bottom": return root.tr("common.bottom");
            case "left": return root.tr("common.left");
            case "right": return root.tr("common.right");
            default: return String(edge || "");
        }
    }

    function powerStateLabel(rawState) {
        switch (String(rawState || "").trim()) {
            case "Charging": return root.tr("power.stateCharging");
            case "Discharging": return root.tr("power.stateDischarging");
            case "Fully Charged": return root.tr("power.stateFull");
            case "Plugged In": return root.tr("power.statePendingCharge");
            case "Unknown": return root.tr("power.stateUnknown");
            default: return String(rawState || "");
        }
    }
}
