.pragma library

// Pure Launcher geometry, placement, dock-attachment, and responsive grid
// calculations (no QML dependencies; unit-testable in Node vm).

var BASE_WIDTH = 760;
var BASE_HEIGHT = 540;
var MIN_WIDTH = 460;
var MIN_HEIGHT = 360;
var MIN_SCALE = 0.80;
var MAX_SCALE = 1.30;
var DOCK_GAP = 12;
var EDGE_PAD = 24;

function clampScale(scale) {
    var n = Number(scale);
    if (!Number.isFinite(n)) return 1.0;
    return Math.round(Math.max(MIN_SCALE, Math.min(MAX_SCALE, n)) * 100) / 100;
}

function normalizePlacement(mode) {
    return mode === "dock" ? "dock" : "center";
}

function dockThickness(profile) {
    if (!profile || typeof profile !== "object") return 68;
    var iconSize = Number(profile.iconSize);
    if (!Number.isFinite(iconSize) || iconSize <= 0) iconSize = 44;
    var floating = profile.floating !== false;
    var edgeOffset = Number(profile.edgeOffset);
    if (!Number.isFinite(edgeOffset) || edgeOffset < 0) edgeOffset = 8;
    return Math.round(iconSize + 16 + (floating ? edgeOffset : 0));
}

function barThickness(barCfg) {
    if (!barCfg || !barCfg.visible) return 0;
    var h = Number(barCfg.height);
    if (!Number.isFinite(h) || h <= 0) h = 32;
    var floating = barCfg.floating !== false;
    var off = Number(barCfg.edgeOffset);
    if (!Number.isFinite(off) || off < 0) off = 8;
    return Math.round(h + (floating ? off : 0));
}

// Compute complete Launcher PanelWindow placement and dimensions:
//   ctx = {
//     placement: "center" | "dock",
//     scale: 0.80..1.30,
//     screenWidth: number,
//     screenHeight: number,
//     dockAvailable: bool,
//     dockProfile: { edge, floating, edgeOffset, iconSize },
//     bar: { visible, edge, height, floating, edgeOffset }
//   }
function computeLayout(ctx) {
    var c = ctx || {};
    var sw = (typeof c.screenWidth === "number" && Number.isFinite(c.screenWidth) && c.screenWidth > 0)
        ? Math.floor(c.screenWidth)
        : 1280;
    var sh = (typeof c.screenHeight === "number" && Number.isFinite(c.screenHeight) && c.screenHeight > 0)
        ? Math.floor(c.screenHeight)
        : 800;

    var scale = clampScale(c.scale);
    var requested = normalizePlacement(c.placement);
    var dockOk = Boolean(c.dockAvailable);
    var effectivePlacement = (requested === "dock" && dockOk) ? "dock" : "center";

    var dockProf = c.dockProfile || {};
    var dockEdge = String(dockProf.edge || "bottom");
    if (dockEdge !== "top" && dockEdge !== "bottom" && dockEdge !== "left" && dockEdge !== "right") {
        dockEdge = "bottom";
    }

    var anchors = { top: false, bottom: false, left: false, right: false };
    var margins = { top: 0, bottom: 0, left: 0, right: 0 };

    var reservedW = EDGE_PAD * 2;
    var reservedH = EDGE_PAD * 2;
    var barThick = barThickness(c.bar);
    var barEdge = (c.bar && c.bar.edge) ? String(c.bar.edge) : "top";

    if (barThick > 0) {
        if (barEdge === "left" || barEdge === "right") {
            reservedW += barThick + 8;
        } else {
            reservedH += barThick + 8;
        }
    }

    if (effectivePlacement === "dock") {
        var dThick = dockThickness(dockProf);
        var attachOffset = dThick + DOCK_GAP;
        if (dockEdge === "bottom") {
            anchors.bottom = true;
            margins.bottom = attachOffset;
            reservedH += attachOffset;
        } else if (dockEdge === "top") {
            anchors.top = true;
            margins.top = attachOffset;
            reservedH += attachOffset;
        } else if (dockEdge === "left") {
            anchors.left = true;
            margins.left = attachOffset;
            reservedW += attachOffset;
        } else if (dockEdge === "right") {
            anchors.right = true;
            margins.right = attachOffset;
            reservedW += attachOffset;
        }
    }

    var availW = Math.max(320, sw - reservedW);
    var availH = Math.max(280, sh - reservedH);

    var targetW = Math.round(BASE_WIDTH * scale);
    var targetH = Math.round(BASE_HEIGHT * scale);

    var width = Math.min(availW, Math.max(Math.min(MIN_WIDTH, availW), targetW));
    var height = Math.min(availH, Math.max(Math.min(MIN_HEIGHT, availH), targetH));

    var sidebarWidth = Math.round(Math.max(140, Math.min(220, 172 * scale)));
    if (width < 580) {
        sidebarWidth = Math.min(sidebarWidth, 144);
    }

    var outerMargin = Math.round(Math.max(12, Math.min(24, 18 * scale)));
    var tileMinWidth = Math.round(Math.max(94, Math.min(136, 112 * scale)));
    var tileHeight = Math.round(Math.max(98, Math.min(144, 116 * scale)));
    var iconSize = Math.round(Math.max(34, Math.min(54, 42 * scale)));

    return {
        effectivePlacement: effectivePlacement,
        usedFallback: requested === "dock" && !dockOk,
        dockEdge: dockEdge,
        scale: scale,
        width: width,
        height: height,
        anchors: anchors,
        margins: margins,
        sidebarWidth: sidebarWidth,
        outerMargin: outerMargin,
        tileMinWidth: tileMinWidth,
        tileHeight: tileHeight,
        iconSize: iconSize
    };
}

// Compute even grid cell width from the actual GridView width so tiles never
// leave an awkward ragged right gutter.
function computeGridMetrics(gridWidth, tileMinWidth, tileHeight) {
    var gw = Math.max(0, Math.floor(Number(gridWidth) || 0));
    var minW = Math.max(84, Math.round(Number(tileMinWidth) || 112));
    var cellH = Math.max(92, Math.round(Number(tileHeight) || 116));
    if (gw <= 0) {
        return { columns: 1, cellWidth: minW, cellHeight: cellH };
    }
    var cols = Math.max(2, Math.floor(gw / minW));
    if (gw < minW * 2) cols = 1;
    var cellW = Math.floor(gw / cols);
    return {
        columns: cols,
        cellWidth: Math.max(84, cellW),
        cellHeight: cellH
    };
}
