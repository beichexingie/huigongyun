import { AcCmColor, AcCmColorMethod } from '@mlightcad/data-model';
import { ensureUiStyles } from './styles';
var SMALL_COLORS = Array.from({ length: 9 }, function (_, i) { return i + 1; });
var LARGE_COLORS = Array.from({ length: 240 }, function (_, i) { return i + 10; });
var GRAY_COLORS = Array.from({ length: 6 }, function (_, i) { return i + 250; });
/**
 * Modal ACI color picker dialog for layer color selection.
 *
 * Presents standard AutoCAD Color Index palettes plus numeric or hex input.
 */
var AcExColorPicker = /** @class */ (function () {
    /**
     * Builds the dialog DOM and appends it to the theme host.
     *
     * @param i18n - i18n helper for dialog labels.
     * @param themeHost - Viewer host so `--ml-ui-*` CSS variables are inherited.
     * @param initialColor - Optional initial selection.
     */
    function AcExColorPicker(i18n, themeHost, initialColor) {
        var _this = this;
        this.i18n = i18n;
        /** Currently selected ACI index, if any. */
        this.selectedIndex = null;
        ensureUiStyles();
        this.selectedIndex = this.toColorIndex(initialColor);
        this.backdrop = document.createElement('div');
        this.backdrop.className = 'ml-ex-ui-color-dialog-backdrop';
        this.backdrop.addEventListener('mousedown', function (event) {
            if (event.target === _this.backdrop)
                _this.finish(null);
        });
        var dialog = document.createElement('div');
        dialog.className = 'ml-ex-ui-color-dialog';
        dialog.addEventListener('mousedown', function (event) { return event.stopPropagation(); });
        var header = document.createElement('div');
        header.className = 'ml-ex-ui-color-dialog-header';
        var title = document.createElement('div');
        title.className = 'ml-ex-ui-color-dialog-title';
        title.textContent = this.i18n.t('colorPicker.title');
        var closeBtn = document.createElement('button');
        closeBtn.type = 'button';
        closeBtn.className = 'ml-ex-ui-color-dialog-close';
        closeBtn.setAttribute('aria-label', 'Close');
        closeBtn.textContent = '×';
        closeBtn.addEventListener('click', function () { return _this.finish(null); });
        header.appendChild(title);
        header.appendChild(closeBtn);
        dialog.appendChild(header);
        var picker = document.createElement('div');
        picker.className = 'ml-ex-ui-aci-picker';
        picker.appendChild(this.createPalette(LARGE_COLORS, 'ml-ex-ui-aci-palette-large'));
        var smallRow = document.createElement('div');
        smallRow.className = 'ml-ex-ui-aci-small-row';
        smallRow.appendChild(this.createPalette(SMALL_COLORS, 'ml-ex-ui-aci-palette-small'));
        var smallActions = document.createElement('div');
        smallActions.className = 'ml-ex-ui-aci-small-actions';
        var byLayerBtn = document.createElement('button');
        byLayerBtn.type = 'button';
        byLayerBtn.textContent = 'ByLayer';
        byLayerBtn.addEventListener('click', function () { return _this.selectIndex(256); });
        var byBlockBtn = document.createElement('button');
        byBlockBtn.type = 'button';
        byBlockBtn.textContent = 'ByBlock';
        byBlockBtn.addEventListener('click', function () { return _this.selectIndex(0); });
        smallActions.appendChild(byLayerBtn);
        smallActions.appendChild(byBlockBtn);
        smallRow.appendChild(smallActions);
        picker.appendChild(smallRow);
        picker.appendChild(this.createPalette(GRAY_COLORS, 'ml-ex-ui-aci-palette-gray'));
        var bottomRow = document.createElement('div');
        bottomRow.className = 'ml-ex-ui-aci-bottom-row';
        var bottomLeft = document.createElement('div');
        bottomLeft.className = 'ml-ex-ui-aci-bottom-left';
        var info = document.createElement('div');
        info.className = 'ml-ex-ui-aci-info-row';
        this.indexLabel = document.createElement('span');
        this.indexLabel.className = 'ml-ex-ui-aci-info-left';
        this.rgbLabel = document.createElement('span');
        this.rgbLabel.className = 'ml-ex-ui-aci-info-right';
        info.appendChild(this.indexLabel);
        info.appendChild(this.rgbLabel);
        bottomLeft.appendChild(info);
        var inputRow = document.createElement('div');
        inputRow.className = 'ml-ex-ui-aci-input-row';
        var inputLabel = document.createElement('span');
        inputLabel.textContent = this.i18n.t('colorPicker.input');
        this.input = document.createElement('input');
        this.input.placeholder = this.i18n.t('colorPicker.inputPlaceholder');
        if (this.selectedIndex != null) {
            this.input.value = String(this.selectedIndex);
        }
        this.input.addEventListener('blur', function () { return _this.applyInput(); });
        this.input.addEventListener('keydown', function (event) {
            if (event.key === 'Enter')
                _this.applyInput();
        });
        inputRow.appendChild(inputLabel);
        inputRow.appendChild(this.input);
        bottomLeft.appendChild(inputRow);
        this.previewBox = document.createElement('div');
        this.previewBox.className = 'ml-ex-ui-aci-preview-box';
        bottomRow.appendChild(bottomLeft);
        bottomRow.appendChild(this.previewBox);
        picker.appendChild(bottomRow);
        dialog.appendChild(picker);
        var actions = document.createElement('div');
        actions.className = 'ml-ex-ui-dialog-actions';
        var cancelBtn = document.createElement('button');
        cancelBtn.type = 'button';
        cancelBtn.className = 'ml-ex-ui-btn';
        cancelBtn.textContent = this.i18n.t('colorPicker.cancel');
        cancelBtn.addEventListener('click', function () { return _this.finish(null); });
        var okBtn = document.createElement('button');
        okBtn.type = 'button';
        okBtn.className = 'ml-ex-ui-btn ml-ex-ui-btn-primary';
        okBtn.textContent = this.i18n.t('colorPicker.ok');
        okBtn.addEventListener('click', function () { return _this.finish(_this.toSelectedColor()); });
        actions.appendChild(cancelBtn);
        actions.appendChild(okBtn);
        dialog.appendChild(actions);
        dialog.querySelectorAll('.ml-ex-ui-aci-cell').forEach(function (cell) {
            cell.addEventListener('click', function () {
                _this.selectIndex(Number(cell.dataset.index));
            });
        });
        this.updateInfo();
        this.backdrop.appendChild(dialog);
        themeHost.appendChild(this.backdrop);
    }
    /**
     * Returns a promise resolved when the user confirms or cancels the dialog.
     *
     * @returns Selected color, or `null` on cancel or backdrop click.
     */
    AcExColorPicker.prototype.open = function () {
        var _this = this;
        return new Promise(function (resolve) {
            _this.resolve = resolve;
        });
    };
    /**
     * Removes the dialog and resolves the {@link open} promise.
     *
     * @param color - Selected color, or `null` when dismissed.
     */
    AcExColorPicker.prototype.finish = function (color) {
        var _a;
        this.backdrop.remove();
        (_a = this.resolve) === null || _a === void 0 ? void 0 : _a.call(this, color);
        this.resolve = undefined;
    };
    /**
     * Selects an ACI index and refreshes the UI.
     *
     * @param index - ACI color index (0, 1–255, or 256).
     */
    AcExColorPicker.prototype.selectIndex = function (index) {
        this.selectedIndex = index;
        this.input.value = String(index);
        this.backdrop.querySelectorAll('.ml-ex-ui-aci-cell').forEach(function (cell) {
            cell.classList.toggle('selected', Number(cell.dataset.index) === index);
        });
        this.updateInfo();
    };
    /**
     * Applies manual color input from the text field.
     */
    AcExColorPicker.prototype.applyInput = function () {
        var parsed = this.parseInput(this.input.value);
        if (parsed == null) {
            this.input.value =
                this.selectedIndex != null ? String(this.selectedIndex) : '';
            return;
        }
        this.selectIndex(parsed);
    };
    /**
     * Updates index, RGB, and preview display for the current selection.
     */
    AcExColorPicker.prototype.updateInfo = function () {
        if (this.selectedIndex == null) {
            this.indexLabel.textContent = this.i18n.t('colorPicker.index');
            this.rgbLabel.textContent = this.i18n.t('colorPicker.rgb');
            this.previewBox.style.background = '#000';
            return;
        }
        this.indexLabel.textContent = "".concat(this.i18n.t('colorPicker.index')).concat(this.selectedIndex);
        if (this.selectedIndex === 0 || this.selectedIndex === 256) {
            this.rgbLabel.textContent = this.i18n.t('colorPicker.rgb');
            this.previewBox.style.background = '#000';
            return;
        }
        var color = new AcCmColor();
        color.colorIndex = this.selectedIndex;
        this.rgbLabel.textContent = "".concat(this.i18n.t('colorPicker.rgb')).concat(color.red, ", ").concat(color.green, ", ").concat(color.blue);
        this.previewBox.style.background = this.rgb(this.selectedIndex);
    };
    /**
     * Builds a grid of clickable ACI swatches.
     *
     * @param indices - ACI color indices to include.
     * @param className - CSS class for the palette container.
     */
    AcExColorPicker.prototype.createPalette = function (indices, className) {
        var _this = this;
        var palette = document.createElement('div');
        palette.className = className;
        indices.forEach(function (index) {
            var cell = document.createElement('button');
            cell.type = 'button';
            cell.className = 'ml-ex-ui-aci-cell';
            cell.dataset.index = String(index);
            cell.style.background = _this.rgb(index);
            if (_this.selectedIndex === index) {
                cell.classList.add('selected');
            }
            palette.appendChild(cell);
        });
        return palette;
    };
    /**
     * Returns the CSS color for an ACI index.
     *
     * @param index - ACI color index (1–255).
     */
    AcExColorPicker.prototype.rgb = function (index) {
        var color = new AcCmColor();
        color.colorIndex = index;
        return color.cssColor || '#FFFFFF';
    };
    /**
     * Extracts an ACI index from an initial color, when applicable.
     *
     * @param color - Optional initial color.
     */
    AcExColorPicker.prototype.toColorIndex = function (color) {
        if (!color)
            return null;
        if (color.isByLayer)
            return 256;
        if (color.isByBlock)
            return 0;
        if (color.isByACI && color.colorIndex != null)
            return color.colorIndex;
        return null;
    };
    /**
     * Parses manual color input as an ACI index or convertible color string.
     *
     * @param value - User input (0–256, BYLAYER, BYBLOCK, or a color string).
     */
    AcExColorPicker.prototype.parseInput = function (value) {
        var trimmed = value.trim().toUpperCase();
        if (trimmed === 'BYLAYER')
            return 256;
        if (trimmed === 'BYBLOCK')
            return 0;
        if (/^\d+$/.test(trimmed)) {
            var index = Number(trimmed);
            if (index >= 0 && index <= 256)
                return index;
            return null;
        }
        var color = AcCmColor.fromString(trimmed);
        if (!color || color.isByLayer)
            return 256;
        if (color.isByBlock)
            return 0;
        if (color.isByACI && color.colorIndex != null)
            return color.colorIndex;
        return null;
    };
    /**
     * Builds the confirmed {@link AcCmColor} from the current selection.
     */
    AcExColorPicker.prototype.toSelectedColor = function () {
        if (this.selectedIndex == null)
            return null;
        if (this.selectedIndex === 256) {
            var color = new AcCmColor();
            color.setByLayer();
            return color;
        }
        if (this.selectedIndex === 0) {
            var color = new AcCmColor();
            color.setByBlock();
            return color;
        }
        return new AcCmColor(AcCmColorMethod.ByACI, this.selectedIndex);
    };
    return AcExColorPicker;
}());
export { AcExColorPicker };
//# sourceMappingURL=AcExColorPicker.js.map