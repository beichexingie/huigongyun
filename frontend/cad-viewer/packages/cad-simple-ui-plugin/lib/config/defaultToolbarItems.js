import { AcApAnnotation, AcApDocManager, AcEdOpenMode } from '@mlightcad/cad-simple-viewer';
import { ICON_ANNOTATION, ICON_ANNOTATION_HIDE, ICON_ANNOTATION_SHOW, ICON_CLEAR_MEASUREMENTS, ICON_EXPORT, ICON_EXPORT_HTML, ICON_EXPORT_PDF, ICON_EXPORT_SVG, ICON_LAYER, ICON_MEASURE, ICON_MEASURE_ANGLE, ICON_MEASURE_ARC, ICON_MEASURE_AREA, ICON_MEASURE_DISTANCE, ICON_PAN, ICON_PLACEMENT_BOTTOM, ICON_PLACEMENT_LEFT, ICON_PLACEMENT_RIGHT, ICON_PLACEMENT_TOP, ICON_REV_CIRCLE, ICON_REV_CLOUD, ICON_REV_FREEDRAW, ICON_REV_RECT, ICON_SELECT, ICON_SWITCH_BG, ICON_THEME_DARK, ICON_THEME_LIGHT, ICON_TOOLBAR_PLACEMENT, ICON_ZOOM_EXTENT, ICON_ZOOM_WINDOW } from '../assets/icons';
var TOOLBAR_PLACEMENTS = [
    'top',
    'bottom',
    'left',
    'right'
];
var PLACEMENT_ICONS = {
    top: ICON_PLACEMENT_TOP,
    bottom: ICON_PLACEMENT_BOTTOM,
    left: ICON_PLACEMENT_LEFT,
    right: ICON_PLACEMENT_RIGHT
};
var PLACEMENT_LABELS = {
    top: 'toolbar.placementTop',
    bottom: 'toolbar.placementBottom',
    left: 'toolbar.placementLeft',
    right: 'toolbar.placementRight'
};
function createToolbarPlacementItem(context) {
    var _a;
    return {
        id: 'toolbar-placement',
        label: 'toolbar.placement',
        icon: ICON_TOOLBAR_PLACEMENT,
        requiresDocument: false,
        childIcon: 'selected',
        selectedChildId: "placement-".concat((_a = context === null || context === void 0 ? void 0 : context.getPlacement()) !== null && _a !== void 0 ? _a : 'right'),
        children: TOOLBAR_PLACEMENTS.map(function (placement) { return ({
            id: "placement-".concat(placement),
            label: PLACEMENT_LABELS[placement],
            icon: PLACEMENT_ICONS[placement],
            requiresDocument: false,
            action: function () { return context === null || context === void 0 ? void 0 : context.setPlacement(placement); }
        }); })
    };
}
/**
 * Returns whether the annotation layer is currently visible in the active document.
 *
 * @returns `true` when the annotation layer is on or no document is open.
 */
function isAnnotationVisible() {
    var _a;
    var db = (_a = AcApDocManager.instance.curDocument) === null || _a === void 0 ? void 0 : _a.database;
    if (!db)
        return true;
    var annotation = new AcApAnnotation(db);
    var layerName = annotation.getAnnotationLayer();
    var layer = db.tables.layerTable.getAt(layerName);
    return layer ? !layer.isOff : true;
}
/**
 * Builds the built-in toolbar item list (view, measure, export, review, theme, locale).
 *
 * @param context - Optional callbacks for theme and locale toggle items.
 * @returns Default {@link AcExToolbarItem} array.
 */
export function createDefaultToolbarItems(context) {
    var getTheme = function () { var _a; return (_a = context === null || context === void 0 ? void 0 : context.getTheme()) !== null && _a !== void 0 ? _a : 'light'; };
    var toggleTheme = function () {
        var next = getTheme() === 'dark' ? 'light' : 'dark';
        context === null || context === void 0 ? void 0 : context.setTheme(next);
    };
    var items = [
        {
            id: 'select',
            label: 'toolbar.select',
            icon: ICON_SELECT,
            command: 'select'
        },
        {
            id: 'pan',
            label: 'toolbar.pan',
            icon: ICON_PAN,
            command: 'pan'
        },
        {
            id: 'zoom-extent',
            label: 'toolbar.zoomExtent',
            icon: ICON_ZOOM_EXTENT,
            command: 'zoom\nall'
        },
        {
            id: 'zoom-window',
            label: 'toolbar.zoomWindow',
            icon: ICON_ZOOM_WINDOW,
            command: 'zoom\nwindow'
        },
        {
            id: 'layer',
            label: 'toolbar.layer',
            icon: ICON_LAYER,
            command: 'layer'
        },
        {
            id: 'measure',
            label: 'toolbar.measure',
            icon: ICON_MEASURE,
            children: [
                {
                    id: 'measure-distance',
                    label: 'toolbar.measureDistance',
                    icon: ICON_MEASURE_DISTANCE,
                    command: 'measuredistance'
                },
                {
                    id: 'measure-angle',
                    label: 'toolbar.measureAngle',
                    icon: ICON_MEASURE_ANGLE,
                    command: 'measureangle'
                },
                {
                    id: 'measure-area',
                    label: 'toolbar.measureArea',
                    icon: ICON_MEASURE_AREA,
                    command: 'measurearea'
                },
                {
                    id: 'measure-arc',
                    label: 'toolbar.measureArc',
                    icon: ICON_MEASURE_ARC,
                    command: 'measurearc'
                },
                {
                    id: 'clear-measurements',
                    label: 'toolbar.clearMeasurements',
                    icon: ICON_CLEAR_MEASUREMENTS,
                    command: 'clearmeasurements'
                }
            ]
        },
        {
            id: 'export',
            label: 'toolbar.export',
            icon: ICON_EXPORT,
            children: [
                {
                    id: 'export-html',
                    label: 'toolbar.exportHtml',
                    icon: ICON_EXPORT_HTML,
                    command: 'chtml'
                },
                {
                    id: 'export-pdf',
                    label: 'toolbar.exportPdf',
                    icon: ICON_EXPORT_PDF,
                    command: 'cpdf'
                },
                {
                    id: 'export-svg',
                    label: 'toolbar.exportSvg',
                    icon: ICON_EXPORT_SVG,
                    command: 'csvg'
                }
            ]
        },
        {
            id: 'annotation',
            label: 'toolbar.annotation',
            icon: ICON_ANNOTATION,
            minOpenMode: AcEdOpenMode.Review,
            children: [
                {
                    id: 'rev-freedraw',
                    label: 'toolbar.revFreehand',
                    icon: ICON_REV_FREEDRAW,
                    command: 'sketch'
                },
                {
                    id: 'rev-rect',
                    label: 'toolbar.revRect',
                    icon: ICON_REV_RECT,
                    command: 'revrect'
                },
                {
                    id: 'rev-cloud',
                    label: 'toolbar.revCloud',
                    icon: ICON_REV_CLOUD,
                    command: 'revcloud'
                },
                {
                    id: 'rev-circle',
                    label: 'toolbar.revCircle',
                    icon: ICON_REV_CIRCLE,
                    command: 'revcircle'
                }
            ]
        },
        {
            id: 'rev-vis',
            minOpenMode: AcEdOpenMode.Review,
            toggle: {
                getValue: isAnnotationVisible,
                on: {
                    label: 'toolbar.showAnnotation',
                    icon: ICON_ANNOTATION_SHOW,
                    command: 'revvis'
                },
                off: {
                    label: 'toolbar.hideAnnotation',
                    icon: ICON_ANNOTATION_HIDE,
                    command: 'revvis'
                }
            }
        },
        {
            type: 'separator',
            id: 'sep-settings'
        },
        {
            id: 'switch-bg',
            label: 'toolbar.switchBg',
            icon: ICON_SWITCH_BG,
            command: 'switchbg',
            minOpenMode: AcEdOpenMode.Review
        },
        createToolbarPlacementItem(context),
        {
            id: 'theme',
            requiresDocument: false,
            toggle: {
                getValue: function () { return getTheme() === 'light'; },
                on: {
                    label: 'toolbar.themeLight',
                    icon: ICON_THEME_LIGHT,
                    action: toggleTheme
                },
                off: {
                    label: 'toolbar.themeDark',
                    icon: ICON_THEME_DARK,
                    action: toggleTheme
                }
            }
        },
        {
            id: 'locale',
            requiresDocument: false,
            toggle: {
                getValue: function () { var _a; return ((_a = context === null || context === void 0 ? void 0 : context.getLocale()) !== null && _a !== void 0 ? _a : 'en') === 'en'; },
                on: {
                    label: 'toolbar.localeEn',
                    icon: '<span style="font-size:10px;font-weight:700;line-height:1">EN</span>',
                    action: function () { return context === null || context === void 0 ? void 0 : context.toggleLocale(); }
                },
                off: {
                    label: 'toolbar.localeZh',
                    icon: '<span style="font-size:10px;font-weight:700;line-height:1">中</span>',
                    action: function () { return context === null || context === void 0 ? void 0 : context.toggleLocale(); }
                }
            }
        }
    ];
    return items;
}
//# sourceMappingURL=defaultToolbarItems.js.map