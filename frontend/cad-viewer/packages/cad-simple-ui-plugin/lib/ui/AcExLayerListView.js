var __awaiter = (this && this.__awaiter) || function (thisArg, _arguments, P, generator) {
    function adopt(value) { return value instanceof P ? value : new P(function (resolve) { resolve(value); }); }
    return new (P || (P = Promise))(function (resolve, reject) {
        function fulfilled(value) { try { step(generator.next(value)); } catch (e) { reject(e); } }
        function rejected(value) { try { step(generator["throw"](value)); } catch (e) { reject(e); } }
        function step(result) { result.done ? resolve(result.value) : adopt(result.value).then(fulfilled, rejected); }
        step((generator = generator.apply(thisArg, _arguments || [])).next());
    });
};
var __generator = (this && this.__generator) || function (thisArg, body) {
    var _ = { label: 0, sent: function() { if (t[0] & 1) throw t[1]; return t[1]; }, trys: [], ops: [] }, f, y, t, g = Object.create((typeof Iterator === "function" ? Iterator : Object).prototype);
    return g.next = verb(0), g["throw"] = verb(1), g["return"] = verb(2), typeof Symbol === "function" && (g[Symbol.iterator] = function() { return this; }), g;
    function verb(n) { return function (v) { return step([n, v]); }; }
    function step(op) {
        if (f) throw new TypeError("Generator is already executing.");
        while (g && (g = 0, op[0] && (_ = 0)), _) try {
            if (f = 1, y && (t = op[0] & 2 ? y["return"] : op[0] ? y["throw"] || ((t = y["return"]) && t.call(y), 0) : y.next) && !(t = t.call(y, op[1])).done) return t;
            if (y = 0, t) op = [op[0] & 2, t.value];
            switch (op[0]) {
                case 0: case 1: t = op; break;
                case 4: _.label++; return { value: op[1], done: false };
                case 5: _.label++; y = op[1]; op = [0]; continue;
                case 7: op = _.ops.pop(); _.trys.pop(); continue;
                default:
                    if (!(t = _.trys, t = t.length > 0 && t[t.length - 1]) && (op[0] === 6 || op[0] === 2)) { _ = 0; continue; }
                    if (op[0] === 3 && (!t || (op[1] > t[0] && op[1] < t[3]))) { _.label = op[1]; break; }
                    if (op[0] === 6 && _.label < t[1]) { _.label = t[1]; t = op; break; }
                    if (t && _.label < t[2]) { _.label = t[2]; _.ops.push(op); break; }
                    if (t[2]) _.ops.pop();
                    _.trys.pop(); continue;
            }
            op = body.call(thisArg, _);
        } catch (e) { op = [6, e]; y = 0; } finally { f = t = 0; }
        if (op[0] & 5) throw op[1]; return { value: op[0] ? op[1] : void 0, done: true };
    }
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
import { AcApDocManager } from '@mlightcad/cad-simple-viewer';
import { AcCmColor } from '@mlightcad/data-model';
import { AcExColorPicker } from './AcExColorPicker';
import { ensureUiStyles } from './styles';
/**
 * Reusable layer table view (name, visibility, color).
 *
 * Used in dock panel tabs (for example the layers tab).
 */
var AcExLayerListView = /** @class */ (function () {
    /**
     * @param options - Editor, i18n, host, and display options.
     */
    function AcExLayerListView(options) {
        var _this = this;
        var _a;
        /** Current sort direction for the name column. */
        this.nameSortOrder = 'none';
        this.handleDocumentActivated = function () {
            _this.bindToActiveDocument();
            _this.renderRows();
        };
        /** Rebuilds table body rows when {@link AcApLayerStore} data changes. */
        this.handleLayersChanged = function () {
            _this.renderRows();
        };
        this.editor = options.editor;
        this.i18n = options.i18n;
        this.host = options.host;
        this.showHeader = (_a = options.showHeader) !== null && _a !== void 0 ? _a : false;
        ensureUiStyles();
        this.element = document.createElement('div');
        this.element.className = 'ml-ex-ui-layer-list';
        if (this.showHeader) {
            var header = document.createElement('div');
            header.className = 'ml-ex-ui-layer-manager-header';
            var title = document.createElement('span');
            this.titleEl = title;
            title.textContent = options.i18n.t('layerManager.title');
            header.appendChild(title);
            this.element.appendChild(header);
        }
        var tableWrap = document.createElement('div');
        tableWrap.className = 'ml-ex-ui-layer-table-wrap';
        var table = document.createElement('table');
        table.className = 'ml-ex-ui-layer-table';
        var thead = document.createElement('thead');
        var headRow = document.createElement('tr');
        var nameTh = document.createElement('th');
        this.nameHeaderEl = nameTh;
        nameTh.className = 'ml-ex-ui-layer-name-header is-sortable';
        nameTh.setAttribute('role', 'columnheader');
        nameTh.setAttribute('aria-sort', 'none');
        var nameHeaderContent = document.createElement('button');
        nameHeaderContent.type = 'button';
        nameHeaderContent.className = 'ml-ex-ui-layer-name-sort';
        var nameLabel = document.createElement('span');
        this.nameHeaderLabelEl = nameLabel;
        nameLabel.textContent = options.i18n.t('layerManager.name');
        var sortIndicator = document.createElement('span');
        this.nameSortIndicatorEl = sortIndicator;
        sortIndicator.className = 'ml-ex-ui-layer-sort-indicator';
        sortIndicator.setAttribute('aria-hidden', 'true');
        nameHeaderContent.appendChild(nameLabel);
        nameHeaderContent.appendChild(sortIndicator);
        nameHeaderContent.addEventListener('click', function () {
            _this.cycleNameSortOrder();
        });
        nameTh.appendChild(nameHeaderContent);
        this.updateNameSortHeader();
        var onTh = document.createElement('th');
        onTh.className = 'center';
        var onHeader = document.createElement('div');
        onHeader.className = 'ml-ex-ui-layer-header-on';
        var onLabel = document.createElement('span');
        this.onLabelEl = onLabel;
        onLabel.textContent = options.i18n.t('layerManager.on');
        this.masterCheckbox = document.createElement('input');
        this.masterCheckbox.type = 'checkbox';
        this.masterCheckbox.addEventListener('change', function () {
            var store = _this.activeLayerStore;
            if (!store)
                return;
            if (_this.masterCheckbox.checked) {
                store.setAllLayersOn();
            }
            else {
                store.setAllLayersOffExceptCurrent();
            }
        });
        onHeader.appendChild(onLabel);
        onHeader.appendChild(this.masterCheckbox);
        onTh.appendChild(onHeader);
        var colorTh = document.createElement('th');
        colorTh.className = 'center';
        this.colorHeaderEl = colorTh;
        colorTh.textContent = options.i18n.t('layerManager.color');
        headRow.appendChild(nameTh);
        headRow.appendChild(onTh);
        headRow.appendChild(colorTh);
        thead.appendChild(headRow);
        this.tbody = document.createElement('tbody');
        table.appendChild(thead);
        table.appendChild(this.tbody);
        tableWrap.appendChild(table);
        this.element.appendChild(tableWrap);
        this.editor.events.documentActivated.addEventListener(this.handleDocumentActivated);
        this.bindToActiveDocument();
        this.renderRows();
    }
    Object.defineProperty(AcExLayerListView.prototype, "activeLayerStore", {
        /** Layer store for the active document, when one is open. */
        get: function () {
            var _a;
            return (_a = this.editor.curDocument) === null || _a === void 0 ? void 0 : _a.layerStore;
        },
        enumerable: false,
        configurable: true
    });
    /** Subscribes to the active document's layer store after document switches. */
    AcExLayerListView.prototype.bindToActiveDocument = function () {
        if (this.subscribedLayerStore) {
            this.subscribedLayerStore.events.changed.removeEventListener(this.handleLayersChanged);
        }
        this.subscribedLayerStore = this.activeLayerStore;
        if (this.subscribedLayerStore) {
            this.subscribedLayerStore.events.changed.addEventListener(this.handleLayersChanged);
        }
    };
    /** Updates header labels after a locale change. */
    AcExLayerListView.prototype.refreshLocale = function () {
        if (this.titleEl) {
            this.titleEl.textContent = this.i18n.t('layerManager.title');
        }
        this.nameHeaderLabelEl.textContent = this.i18n.t('layerManager.name');
        this.onLabelEl.textContent = this.i18n.t('layerManager.on');
        this.colorHeaderEl.textContent = this.i18n.t('layerManager.color');
        this.updateNameSortHeader();
    };
    /** Cycles name-column sort: none → ascending → descending → none. */
    AcExLayerListView.prototype.cycleNameSortOrder = function () {
        if (this.nameSortOrder === 'none') {
            this.nameSortOrder = 'asc';
        }
        else if (this.nameSortOrder === 'asc') {
            this.nameSortOrder = 'desc';
        }
        else {
            this.nameSortOrder = 'none';
        }
        this.updateNameSortHeader();
        this.renderRows();
    };
    /** Syncs name-header aria/title/indicator with {@link nameSortOrder}. */
    AcExLayerListView.prototype.updateNameSortHeader = function () {
        var _a;
        var sortTitleKey = this.nameSortOrder === 'asc'
            ? 'layerManager.sortByNameDesc'
            : this.nameSortOrder === 'desc'
                ? 'layerManager.sortByNameNone'
                : 'layerManager.sortByNameAsc';
        var title = this.i18n.t(sortTitleKey);
        this.nameHeaderEl.title = title;
        (_a = this.nameHeaderEl
            .querySelector('button')) === null || _a === void 0 ? void 0 : _a.setAttribute('aria-label', title);
        this.nameHeaderEl.setAttribute('aria-sort', this.nameSortOrder === 'asc'
            ? 'ascending'
            : this.nameSortOrder === 'desc'
                ? 'descending'
                : 'none');
        this.nameHeaderEl.classList.toggle('is-sorted-asc', this.nameSortOrder === 'asc');
        this.nameHeaderEl.classList.toggle('is-sorted-desc', this.nameSortOrder === 'desc');
        this.nameSortIndicatorEl.textContent =
            this.nameSortOrder === 'asc'
                ? '▲'
                : this.nameSortOrder === 'desc'
                    ? '▼'
                    : '';
    };
    /**
     * Returns layers ordered by the current name sort setting.
     *
     * @param layers - Layer snapshots from the store.
     */
    AcExLayerListView.prototype.getSortedLayers = function (layers) {
        if (this.nameSortOrder === 'none') {
            return layers;
        }
        var direction = this.nameSortOrder === 'asc' ? 1 : -1;
        return __spreadArray([], __read(layers), false).sort(function (a, b) {
            return direction *
                a.name.localeCompare(b.name, undefined, {
                    numeric: true,
                    sensitivity: 'base'
                });
        });
    };
    /** Removes event listeners. Does not remove DOM (caller owns mount point). */
    AcExLayerListView.prototype.destroy = function () {
        this.editor.events.documentActivated.removeEventListener(this.handleDocumentActivated);
        if (this.subscribedLayerStore) {
            this.subscribedLayerStore.events.changed.removeEventListener(this.handleLayersChanged);
        }
    };
    /** Rebuilds table body rows from {@link AcApLayerStore} data. */
    AcExLayerListView.prototype.renderRows = function () {
        var _this = this;
        var store = this.activeLayerStore;
        this.tbody.replaceChildren();
        if (!store) {
            this.masterCheckbox.checked = false;
            this.masterCheckbox.indeterminate = false;
            return;
        }
        var layers = this.getSortedLayers(store.getLayers());
        var currentLayer = store.getCurrentLayerName();
        layers.forEach(function (layer) {
            _this.tbody.appendChild(_this.createRow(layer, currentLayer));
        });
        var allOn = layers.length > 0 && layers.every(function (layer) { return layer.isOn; });
        var someOn = layers.some(function (layer) { return layer.isOn; });
        this.masterCheckbox.checked = allOn;
        this.masterCheckbox.indeterminate = someOn && !allOn;
    };
    /**
     * Creates a table row for one layer.
     *
     * @param layer - Layer snapshot to display.
     * @param currentLayer - Name of the current drawing layer (`CLAYER`).
     */
    AcExLayerListView.prototype.createRow = function (layer, currentLayer) {
        var _this = this;
        var row = document.createElement('tr');
        row.addEventListener('dblclick', function () {
            var _a;
            var success = (_a = AcApDocManager.instance.curView) === null || _a === void 0 ? void 0 : _a.zoomToFitLayer(layer.name);
            if (success) {
                _this.showToast(_this.i18n.t('layerManager.zoomToLayer', { layer: layer.name }));
            }
        });
        var nameCell = document.createElement('td');
        var nameEl = document.createElement('span');
        nameEl.className = 'ml-ex-ui-layer-name';
        nameEl.textContent = layer.name;
        if (layer.name === currentLayer) {
            var marker = document.createElement('span');
            marker.className = 'ml-ex-ui-layer-current-marker';
            marker.textContent = '*';
            marker.title = this.i18n.t('layerManager.currentLayer');
            marker.setAttribute('aria-hidden', 'true');
            nameEl.appendChild(marker);
        }
        nameCell.appendChild(nameEl);
        var onCell = document.createElement('td');
        onCell.className = 'center';
        var checkbox = document.createElement('input');
        checkbox.type = 'checkbox';
        checkbox.checked = layer.isOn;
        checkbox.addEventListener('change', function () {
            var _a;
            (_a = _this.activeLayerStore) === null || _a === void 0 ? void 0 : _a.setLayerOn(layer.name, checkbox.checked);
        });
        onCell.appendChild(checkbox);
        var colorCell = document.createElement('td');
        colorCell.className = 'center';
        var swatch = document.createElement('span');
        swatch.className = 'ml-ex-ui-layer-color';
        swatch.style.background = layer.cssColor;
        swatch.addEventListener('click', function () { return __awaiter(_this, void 0, void 0, function () {
            var initial, picker, selected;
            var _a;
            return __generator(this, function (_b) {
                switch (_b.label) {
                    case 0:
                        initial = AcCmColor.fromString(layer.color);
                        picker = new AcExColorPicker(this.i18n, this.host, initial !== null && initial !== void 0 ? initial : undefined);
                        return [4 /*yield*/, picker.open()];
                    case 1:
                        selected = _b.sent();
                        if (selected) {
                            (_a = this.activeLayerStore) === null || _a === void 0 ? void 0 : _a.setLayerColor(layer.name, selected);
                        }
                        return [2 /*return*/];
                }
            });
        }); });
        colorCell.appendChild(swatch);
        row.appendChild(nameCell);
        row.appendChild(onCell);
        row.appendChild(colorCell);
        return row;
    };
    /**
     * Shows a short-lived toast message at the top of the viewport.
     *
     * @param message - Text to display.
     */
    AcExLayerListView.prototype.showToast = function (message) {
        var toast = document.createElement('div');
        toast.className = 'ml-ex-ui-toast';
        toast.textContent = message;
        document.body.appendChild(toast);
        window.setTimeout(function () { return toast.remove(); }, 1500);
    };
    return AcExLayerListView;
}());
export { AcExLayerListView };
//# sourceMappingURL=AcExLayerListView.js.map