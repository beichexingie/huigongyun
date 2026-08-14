import { AcApDocManager, applyUiTheme, isLightColorTheme } from '@mlightcad/cad-simple-viewer';
import { AcDbSystemVariables, AcDbSysVarManager } from '@mlightcad/data-model';
/**
 * Reads the UI theme from a host element's `data-ml-ui-theme` attribute.
 *
 * @param host - Viewer host element.
 * @returns `'light'`, `'dark'`, or `undefined` when unset or invalid.
 */
export function readUiThemeFromHost(host) {
    var attr = host.getAttribute('data-ml-ui-theme');
    if (attr === 'light' || attr === 'dark')
        return attr;
    return undefined;
}
/**
 * Reads the UI theme from the drawing `COLORTHEME` system variable.
 *
 * @param database - Drawing database.
 */
export function readUiThemeFromDatabase(database) {
    var value = AcDbSysVarManager.instance().getVar(AcDbSystemVariables.COLORTHEME, database);
    return isLightColorTheme(value) ? 'light' : 'dark';
}
/**
 * Keeps `data-ml-ui-theme` on the host in sync with `COLORTHEME` and document activation.
 */
var AcExUiThemeSync = /** @class */ (function () {
    /**
     * @param host - Element receiving `applyUiTheme` and `data-ml-ui-theme`.
     * @param onThemeChanged - Optional callback after each theme application (e.g. toolbar refresh).
     */
    function AcExUiThemeSync(host, onThemeChanged) {
        var _this = this;
        this.host = host;
        this.onThemeChanged = onThemeChanged;
        /** Applies theme when `COLORTHEME` changes on the active database. */
        this.handleSysVarChanged = function (args) {
            var _a;
            var database = (_a = AcApDocManager.instance.curDocument) === null || _a === void 0 ? void 0 : _a.database;
            if (!database || args.database !== database)
                return;
            if (args.name.toLowerCase() !== AcDbSystemVariables.COLORTHEME.toLowerCase()) {
                return;
            }
            _this.applyTheme(isLightColorTheme(args.newVal) ? 'light' : 'dark');
        };
        /** Applies theme from a newly activated document's database. */
        this.handleDocumentActivated = function (args) {
            _this.applyTheme(readUiThemeFromDatabase(args.doc.database));
        };
    }
    /** Subscribes to sysvar and document events and performs an initial sync. */
    AcExUiThemeSync.prototype.start = function () {
        this.syncFromCurrentSource();
        AcDbSysVarManager.instance().events.sysVarChanged.addEventListener(this.handleSysVarChanged);
        AcApDocManager.instance.events.documentActivated.addEventListener(this.handleDocumentActivated);
    };
    /** Unsubscribes from sysvar and document events. */
    AcExUiThemeSync.prototype.stop = function () {
        AcDbSysVarManager.instance().events.sysVarChanged.removeEventListener(this.handleSysVarChanged);
        AcApDocManager.instance.events.documentActivated.removeEventListener(this.handleDocumentActivated);
    };
    /**
     * Returns the theme currently applied on the host.
     *
     * Defaults to `'dark'` when the attribute is missing.
     */
    AcExUiThemeSync.prototype.getTheme = function () {
        var _a;
        return (_a = readUiThemeFromHost(this.host)) !== null && _a !== void 0 ? _a : 'dark';
    };
    /**
     * Sets the UI theme via `COLORTHEME` when a document is open, otherwise on the host.
     *
     * @param theme - Target light or dark theme.
     */
    AcExUiThemeSync.prototype.setTheme = function (theme) {
        var _a;
        var database = (_a = AcApDocManager.instance.curDocument) === null || _a === void 0 ? void 0 : _a.database;
        if (database) {
            AcDbSysVarManager.instance().setVar(AcDbSystemVariables.COLORTHEME, theme === 'light' ? 1 : 0, database);
            return;
        }
        this.applyTheme(theme);
    };
    /**
     * Applies theme from the active document or existing host attribute on startup.
     */
    AcExUiThemeSync.prototype.syncFromCurrentSource = function () {
        var _a;
        var database = (_a = AcApDocManager.instance.curDocument) === null || _a === void 0 ? void 0 : _a.database;
        if (database) {
            this.applyTheme(readUiThemeFromDatabase(database));
            return;
        }
        var fromHost = readUiThemeFromHost(this.host);
        if (fromHost)
            return;
    };
    /**
     * Calls {@link applyUiTheme} and notifies {@link onThemeChanged}.
     *
     * @param theme - Theme to apply.
     */
    AcExUiThemeSync.prototype.applyTheme = function (theme) {
        var _a;
        applyUiTheme(theme, this.host);
        (_a = this.onThemeChanged) === null || _a === void 0 ? void 0 : _a.call(this);
    };
    return AcExUiThemeSync;
}());
export { AcExUiThemeSync };
//# sourceMappingURL=AcExUiThemeSync.js.map