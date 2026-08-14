/**
 * Fills in default option values and derived flags for plugin initialization.
 *
 * @param options - Raw plugin options from the caller.
 */
export function normalizePluginOptions(options) {
    var _a, _b, _c, _d, _e, _f, _g, _h, _j, _k, _l, _m, _o, _p, _q, _r, _s, _t, _u, _v, _w, _x, _y, _z;
    if (options === void 0) { options = {}; }
    var dockPanelEnabled = ((_a = options.dockPanel) === null || _a === void 0 ? void 0 : _a.enabled) === true;
    return {
        host: options.host,
        dockPanel: {
            enabled: dockPanelEnabled,
            defaultOpen: (_c = (_b = options.dockPanel) === null || _b === void 0 ? void 0 : _b.defaultOpen) !== null && _c !== void 0 ? _c : false,
            defaultSide: (_e = (_d = options.dockPanel) === null || _d === void 0 ? void 0 : _d.defaultSide) !== null && _e !== void 0 ? _e : 'left',
            defaultHeight: (_g = (_f = options.dockPanel) === null || _f === void 0 ? void 0 : _f.defaultHeight) !== null && _g !== void 0 ? _g : 240,
            defaultWidth: (_j = (_h = options.dockPanel) === null || _h === void 0 ? void 0 : _h.defaultWidth) !== null && _j !== void 0 ? _j : 280
        },
        toolbar: {
            enabled: (_l = (_k = options.toolbar) === null || _k === void 0 ? void 0 : _k.enabled) !== null && _l !== void 0 ? _l : true,
            placement: (_o = (_m = options.toolbar) === null || _m === void 0 ? void 0 : _m.placement) !== null && _o !== void 0 ? _o : 'right',
            items: (_q = (_p = options.toolbar) === null || _p === void 0 ? void 0 : _p.items) !== null && _q !== void 0 ? _q : 'default',
            appendItems: (_r = options.toolbar) === null || _r === void 0 ? void 0 : _r.appendItems,
            appendItemsAfter: (_s = options.toolbar) === null || _s === void 0 ? void 0 : _s.appendItemsAfter,
            appendItemsBefore: (_t = options.toolbar) === null || _t === void 0 ? void 0 : _t.appendItemsBefore,
            collapsible: (_v = (_u = options.toolbar) === null || _u === void 0 ? void 0 : _u.collapsible) !== null && _v !== void 0 ? _v : false,
            defaultCollapsed: (_x = (_w = options.toolbar) === null || _w === void 0 ? void 0 : _w.defaultCollapsed) !== null && _x !== void 0 ? _x : false,
            edgeOffset: (_z = (_y = options.toolbar) === null || _y === void 0 ? void 0 : _y.edgeOffset) !== null && _z !== void 0 ? _z : 8
        },
        shouldCreateDockPanel: dockPanelEnabled
    };
}
//# sourceMappingURL=normalizePluginOptions.js.map