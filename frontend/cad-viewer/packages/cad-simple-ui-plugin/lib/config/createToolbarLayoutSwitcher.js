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
import { ICON_TOOLBAR_PLACEMENT } from '../assets/icons';
/**
 * Creates a submenu button that switches between fully custom toolbar layouts.
 *
 * Pair with {@link AcApSimpleUiPlugin.setToolbarItems} so each preset replaces the
 * entire toolbar `items` list rather than using `appendItems`.
 *
 * @param options - Presets, current selection, and selection handler.
 */
export function createToolbarLayoutSwitcher(options) {
    var _a, _b, _c;
    var id = (_a = options.id) !== null && _a !== void 0 ? _a : 'toolbar-layout-switcher';
    var selectedChildId = "layout-".concat(options.currentId);
    return {
        id: id,
        label: (_b = options.label) !== null && _b !== void 0 ? _b : 'Toolbar Layout',
        icon: (_c = options.icon) !== null && _c !== void 0 ? _c : ICON_TOOLBAR_PLACEMENT,
        requiresDocument: false,
        childIcon: 'selected',
        selectedChildId: selectedChildId,
        children: options.presets.map(function (preset) { return ({
            id: "layout-".concat(preset.id),
            label: preset.label,
            action: function () { return options.onSelect(preset.id); }
        }); })
    };
}
/**
 * Prepends a layout switcher and separator before a fully custom toolbar item list.
 *
 * @param items - Toolbar items for the active preset (not including the switcher).
 * @param switcher - Layout switcher button from {@link createToolbarLayoutSwitcher}.
 */
export function prependToolbarLayoutSwitcher(items, switcher) {
    return __spreadArray([
        switcher,
        { type: 'separator', id: 'toolbar-layout-switcher-separator' }
    ], __read(items), false);
}
//# sourceMappingURL=createToolbarLayoutSwitcher.js.map