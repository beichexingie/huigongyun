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
var __read = (this && this.__read) || function (o, n) {
    var m = typeof Symbol === "function" && o[Symbol.iterator];
    if (!m) return o;
    var i = m.call(o), r, ar = [], e;
    try {
        while ((n === void 0 || n-- > 0) && !(r = i.next()).done) ar.push(r.value);
    }
    catch (error) { e = { error: error }; }
    finally {
        try {
            if (r && !r.done && (m = i["return"])) m.call(i);
        }
        finally { if (e) throw e.error; }
    }
    return ar;
};
var __spreadArray = (this && this.__spreadArray) || function (to, from, pack) {
    if (pack || arguments.length === 2) for (var i = 0, l = from.length, ar; i < l; i++) {
        if (ar || !(i in from)) {
            if (!ar) ar = Array.prototype.slice.call(from, 0, i);
            ar[i] = from[i];
        }
    }
    return to.concat(ar || Array.prototype.slice.call(from));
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
import { createDefaultToolbarItems } from './defaultToolbarItems';
import { expandToolbarItemConfigs, indexToolbarItems, isToolbarSeparatorItem } from './toolbarItemUtils';
/**
 * Builds a lookup map of built-in toolbar items keyed by id (includes nested submenu entries).
 *
 * @param context - Context for theme/locale toggle presets.
 */
export function createDefaultToolbarPresetMap(context) {
    var map = new Map();
    indexToolbarItems(createDefaultToolbarItems(context), map);
    return map;
}
/**
 * Inserts toolbar items at the configured position relative to a root item id.
 *
 * @param items - Base toolbar items.
 * @param toInsert - Items to insert from `appendItems`.
 * @param position - Optional anchor id (`after` or `before`); omitted means end.
 * @returns New item array with `toInsert` merged in.
 */
export function insertToolbarItemsAt(items, toInsert, position) {
    var _a;
    if (!toInsert.length)
        return items;
    var anchorId = (_a = position === null || position === void 0 ? void 0 : position.before) !== null && _a !== void 0 ? _a : position === null || position === void 0 ? void 0 : position.after;
    if (!anchorId) {
        return __spreadArray(__spreadArray([], __read(items), false), __read(toInsert), false);
    }
    var anchorIndex = items.findIndex(function (item) { return item.id === anchorId; });
    if (anchorIndex === -1) {
        return __spreadArray(__spreadArray([], __read(items), false), __read(toInsert), false);
    }
    var insertAt = (position === null || position === void 0 ? void 0 : position.before) ? anchorIndex : anchorIndex + 1;
    return __spreadArray(__spreadArray(__spreadArray([], __read(items.slice(0, insertAt)), false), __read(toInsert), false), __read(items.slice(insertAt)), false);
}
/**
 * Resolves the final toolbar item list from plugin options.
 *
 * Uses the default set when `items` is `'default'` or omitted, then merges
 * `appendItems` when present. Use `appendItemsAfter` or `appendItemsBefore` to
 * control insertion; otherwise items are appended at the end. When both anchor
 * options are set, `appendItemsBefore` takes precedence. Preset references
 * in custom lists are expanded from the built-in item map.
 *
 * @param options - Toolbar subsection of plugin options.
 * @param context - Context for default theme/locale toggle items.
 * @returns Resolved toolbar items ready for {@link AcExToolbar}.
 */
export function resolveToolbarItems(options, context) {
    var _a;
    var toolbar = options !== null && options !== void 0 ? options : {};
    var presets = createDefaultToolbarPresetMap(context);
    var items;
    if (toolbar.items === 'default' || toolbar.items == null) {
        items = createDefaultToolbarItems(context);
    }
    else {
        items = expandToolbarItemConfigs(toolbar.items, presets);
    }
    if ((_a = toolbar.appendItems) === null || _a === void 0 ? void 0 : _a.length) {
        items = insertToolbarItemsAt(items, expandToolbarItemConfigs(toolbar.appendItems, presets), {
            after: toolbar.appendItemsAfter,
            before: toolbar.appendItemsBefore
        });
    }
    return items;
}
/**
 * Returns whether a toolbar item should be shown for the given document open mode.
 *
 * @param item - Toolbar item to test.
 * @param openMode - Current document open mode.
 */
export function isToolbarItemVisible(item, openMode) {
    if (item.minOpenMode == null)
        return true;
    return openMode >= item.minOpenMode;
}
/**
 * Merges toggle branch fields into a toolbar item for rendering.
 *
 * @param item - Item that may define a `toggle` configuration.
 * @returns Item with effective label, icon, command, and action from the active branch.
 */
export function resolveEffectiveToolbarItem(item) {
    if (isToolbarSeparatorItem(item))
        return item;
    if (!item.toggle)
        return item;
    var active = item.toggle.getValue();
    var branch = active ? item.toggle.on : item.toggle.off;
    return __assign(__assign(__assign({}, item), branch), { id: item.id, toggle: item.toggle });
}
/**
 * Resolves the active submenu child for a parent toolbar item.
 *
 * @param item - Parent item with `children`.
 * @param activeChildId - Runtime-selected child id, if any.
 */
export function resolveSelectedChildItem(item, activeChildId) {
    var e_1, _a;
    var _b;
    if (!((_b = item.children) === null || _b === void 0 ? void 0 : _b.length))
        return undefined;
    var candidates = [activeChildId, item.selectedChildId].filter(function (id) { return Boolean(id); });
    var _loop_1 = function (id) {
        var match = item.children.find(function (child) { return child.id === id; });
        if (match)
            return { value: match };
    };
    try {
        for (var candidates_1 = __values(candidates), candidates_1_1 = candidates_1.next(); !candidates_1_1.done; candidates_1_1 = candidates_1.next()) {
            var id = candidates_1_1.value;
            var state_1 = _loop_1(id);
            if (typeof state_1 === "object")
                return state_1.value;
        }
    }
    catch (e_1_1) { e_1 = { error: e_1_1 }; }
    finally {
        try {
            if (candidates_1_1 && !candidates_1_1.done && (_a = candidates_1.return)) _a.call(candidates_1);
        }
        finally { if (e_1) throw e_1.error; }
    }
    return item.children[0];
}
/**
 * Applies parent-button display fields for submenu parents.
 *
 * When {@link AcExToolbarItem.childIcon} is `'selected'`, the parent icon is
 * taken from the active submenu child while the parent label is unchanged.
 *
 * @param item - Parent toolbar item (may include `children`).
 * @param activeChildId - Runtime-selected child id, if any.
 */
export function resolveParentToolbarDisplay(item, activeChildId) {
    var _a, _b;
    var effective = resolveEffectiveToolbarItem(item);
    if (effective.childIcon !== 'selected' || !((_a = effective.children) === null || _a === void 0 ? void 0 : _a.length)) {
        return effective;
    }
    var child = resolveSelectedChildItem(effective, activeChildId);
    if (!child)
        return effective;
    var resolvedChild = resolveEffectiveToolbarItem(child);
    return __assign(__assign({}, effective), { icon: (_b = resolvedChild.icon) !== null && _b !== void 0 ? _b : effective.icon });
}
/**
 * Determines whether a toolbar item needs an open document to be enabled.
 *
 * @param item - Toolbar item to inspect.
 * @returns `requiresDocument` when set, otherwise `true` when `command` is set.
 */
export function itemRequiresDocument(item) {
    if (isToolbarSeparatorItem(item))
        return false;
    if (item.requiresDocument != null)
        return item.requiresDocument;
    return Boolean(item.command || item.anchorAction);
}
/**
 * Evaluates the disabled state of a toolbar item.
 *
 * @param item - Toolbar item with optional static or dynamic `disabled`.
 */
export function isToolbarItemDisabled(item) {
    if (item.disabled == null)
        return false;
    return typeof item.disabled === 'function' ? item.disabled() : item.disabled;
}
/**
 * Filters toolbar items (and nested children) by open mode visibility.
 *
 * Parent items with only hidden children are removed unless they have their
 * own command, action, or toggle.
 *
 * @param items - Root toolbar items.
 * @param openMode - Current document open mode.
 */
export function filterVisibleToolbarItems(items, openMode) {
    return items
        .filter(function (item) {
        return isToolbarSeparatorItem(item) || isToolbarItemVisible(item, openMode);
    })
        .map(function (item) {
        var _a;
        if (isToolbarSeparatorItem(item) || !((_a = item.children) === null || _a === void 0 ? void 0 : _a.length))
            return item;
        var children = filterVisibleToolbarItems(item.children, openMode);
        return __assign(__assign({}, item), { children: children });
    })
        .filter(function (item) {
        if (isToolbarSeparatorItem(item))
            return true;
        return (!item.children ||
            item.children.length > 0 ||
            item.command ||
            item.action ||
            item.anchorAction ||
            item.toggle);
    });
}
//# sourceMappingURL=resolveToolbarItems.js.map