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
import { AcApI18n } from '@mlightcad/cad-simple-viewer';
import { commandEn } from './command-en';
import { commandZh } from './command-zh';
import { en } from './en';
import { zh } from './zh';
/** Message namespace prefix merged into {@link AcApI18n}. */
var MESSAGE_PREFIX = 'simpleUi';
/** Whether {@link registerSimpleUiI18n} has already run. */
var isRegistered = false;
/**
 * Converts flat dot-key messages into a nested object for {@link AcApI18n.mergeLocaleMessage}.
 *
 * @param flat - Map of keys like `toolbar.select` to translated strings.
 */
function flatToNested(flat) {
    var e_1, _a;
    var result = {};
    try {
        for (var _b = __values(Object.entries(flat)), _c = _b.next(); !_c.done; _c = _b.next()) {
            var _d = __read(_c.value, 2), key = _d[0], value = _d[1];
            var parts = key.split('.');
            var current = result;
            for (var i = 0; i < parts.length - 1; i++) {
                var part = parts[i];
                var existing = current[part];
                if (!existing || typeof existing === 'string') {
                    current[part] = {};
                }
                current = current[part];
            }
            current[parts[parts.length - 1]] = value;
        }
    }
    catch (e_1_1) { e_1 = { error: e_1_1 }; }
    finally {
        try {
            if (_c && !_c.done && (_a = _b.return)) _a.call(_b);
        }
        finally { if (e_1) throw e_1.error; }
    }
    return result;
}
/**
 * Registers plugin UI strings into {@link AcApI18n}.
 *
 * Safe to call multiple times; subsequent calls are no-ops.
 */
export function registerSimpleUiI18n() {
    var _a, _b;
    if (isRegistered)
        return;
    AcApI18n.mergeLocaleMessage('en', (_a = {
            command: commandEn
        },
        _a[MESSAGE_PREFIX] = flatToNested(en),
        _a));
    AcApI18n.mergeLocaleMessage('zh', (_b = {
            command: commandZh
        },
        _b[MESSAGE_PREFIX] = flatToNested(zh),
        _b));
    isRegistered = true;
}
/**
 * Scoped translation helper for plugin UI strings under the `simpleUi` namespace.
 */
var AcExI18n = /** @class */ (function () {
    function AcExI18n() {
    }
    /**
     * Translates a key relative to the `simpleUi` namespace.
     *
     * @param key - Message key without the `simpleUi.` prefix (for example `toolbar.select`).
     * @param params - Optional `{name}` placeholder replacements.
     * @returns Translated string, or the key when no translation exists.
     */
    AcExI18n.prototype.t = function (key, params) {
        var fullKey = "".concat(MESSAGE_PREFIX, ".").concat(key);
        var template = AcApI18n.t(fullKey, { fallback: key });
        if (!params)
            return template;
        return Object.keys(params).reduce(function (result, name) { return result.replace("{".concat(name, "}"), params[name]); }, template);
    };
    return AcExI18n;
}());
export { AcExI18n };
//# sourceMappingURL=index.js.map