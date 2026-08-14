var __assign = (this && this.__assign) || function () {
    __assign = Object.assign || function(t) {
        for (var s, i = 1, n = arguments.length; i < n; i++) {
            s = arguments[i];
            for (var p in s) if (Object.prototype.hasOwnProperty.call(s, p))
                t[p] = s[p];
        }
        return t;
    };
    return __assign.apply(this, arguments);
};
var __values = (this && this.__values) || function(o) {
    var s = typeof Symbol === "function" && Symbol.iterator, m = s && o[s], i = 0;
    if (m) return m.call(o);
    if (o && typeof o.length === "number") return {
        next: function () {
            if (o && i >= o.length) o = void 0;
            return { value: o && o[i++], done: !o };
        }
    };
    throw new TypeError(s ? "Object is not iterable." : "Symbol.iterator is not defined.");
};
/** Returns whether a toolbar config entry is a visual separator. */
export function isToolbarSeparatorItem(item) {
    return 'type' in item && item.type === 'separator';
}
/** Returns whether a toolbar config entry references a built-in preset button. */
export function isToolbarPresetRef(item) {
    return 'preset' in item && typeof item.preset === 'string';
}
/**
 * Creates a toolbar separator entry.
 *
 * @param id - Optional stable id for debugging.
 */
export function createToolbarSeparator(id) {
    return { type: 'separator', id: id };
}
/**
 * References a built-in toolbar button by id when composing a custom layout.
 *
 * @param preset - Preset id such as `'pan'` or `'measure'`.
 */
export function toolbarPreset(preset) {
    return { preset: preset };
}
/** Returns whether a resolved toolbar item list includes the given button id. */
export function toolbarItemsIncludeItem(items, itemId) {
    return items.some(function (item) {
        if (isToolbarSeparatorItem(item))
            return false;
        if (item.id === itemId)
            return true;
        return item.children
            ? toolbarItemsIncludeItem(item.children, itemId)
            : false;
    });
}
/** Registers button items (and nested children) in a preset lookup map. */
export function indexToolbarItems(items, map) {
    var e_1, _a;
    var _b;
    try {
        for (var items_1 = __values(items), items_1_1 = items_1.next(); !items_1_1.done; items_1_1 = items_1.next()) {
            var item = items_1_1.value;
            if (isToolbarSeparatorItem(item))
                continue;
            map.set(item.id, item);
            if ((_b = item.children) === null || _b === void 0 ? void 0 : _b.length) {
                indexToolbarItems(item.children, map);
            }
        }
    }
    catch (e_1_1) { e_1 = { error: e_1_1 }; }
    finally {
        try {
            if (items_1_1 && !items_1_1.done && (_a = items_1.return)) _a.call(items_1);
        }
        finally { if (e_1) throw e_1.error; }
    }
}
/**
 * Resolves preset references and nested children in a toolbar config list.
 *
 * @param items - Raw toolbar configuration entries.
 * @param presets - Built-in items keyed by id.
 */
export function expandToolbarItemConfigs(items, presets) {
    return items.flatMap(function (item) {
        var expanded = expandToolbarItemConfig(item, presets);
        return expanded ? [expanded] : [];
    });
}
function expandToolbarItemConfig(item, presets) {
    var _a, _b;
    if (isToolbarSeparatorItem(item)) {
        return {
            type: 'separator',
            id: (_a = item.id) !== null && _a !== void 0 ? _a : "separator-".concat(Math.random().toString(36).slice(2, 9))
        };
    }
    if (isToolbarPresetRef(item)) {
        var preset = presets.get(item.preset);
        if (!preset) {
            console.warn("[cad-simple-ui-plugin] Unknown toolbar preset \"".concat(item.preset, "\"."));
            return null;
        }
        return cloneToolbarItem(preset);
    }
    var buttonItem = item;
    if ((_b = buttonItem.children) === null || _b === void 0 ? void 0 : _b.length) {
        return __assign(__assign({}, buttonItem), { children: expandToolbarItemConfigs(buttonItem.children, presets) });
    }
    return buttonItem;
}
function cloneToolbarItem(item) {
    var _a;
    if (!((_a = item.children) === null || _a === void 0 ? void 0 : _a.length)) {
        return __assign({}, item);
    }
    return __assign(__assign({}, item), { children: item.children.map(function (child) { return cloneToolbarItem(child); }) });
}
//# sourceMappingURL=toolbarItemUtils.js.map