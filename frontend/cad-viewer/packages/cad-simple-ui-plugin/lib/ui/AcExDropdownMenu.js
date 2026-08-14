import { createIconElement } from '../assets/icons';
/**
 * Fixed-position dropdown menu for toolbar submenu items.
 *
 * Closes on outside click and positions itself near the anchor button.
 */
var AcExDropdownMenu = /** @class */ (function () {
    /**
     * @param i18n - i18n helper for item labels.
     * @param items - Submenu items to render.
     * @param anchor - Toolbar button used for positioning.
     * @param themeHost - Theme host so `--ml-ui-*` CSS variables are inherited.
     */
    function AcExDropdownMenu(i18n, items, anchor, themeHost) {
        var _this = this;
        this.i18n = i18n;
        this.themeHost = themeHost;
        /** Closes the menu when the user clicks outside. */
        this.handleDocumentClick = function (event) {
            if (!(event.target instanceof Node))
                return;
            if (_this.root.contains(event.target))
                return;
            _this.close();
        };
        this.root = document.createElement('div');
        this.root.className = 'ml-ex-ui-dropdown';
        this.root.setAttribute('role', 'menu');
        items.forEach(function (item) {
            var button = document.createElement('button');
            button.type = 'button';
            button.className = 'ml-ex-ui-dropdown-item';
            button.setAttribute('role', 'menuitem');
            if (item.icon) {
                button.appendChild(createIconElement(item.icon));
            }
            var label = document.createElement('span');
            label.textContent = item.label ? _this.i18n.t(item.label) : item.id;
            button.appendChild(label);
            button.addEventListener('click', function (event) {
                var _a;
                event.stopPropagation();
                (_a = _this.onSelect) === null || _a === void 0 ? void 0 : _a.call(_this, item);
                _this.close();
            });
            _this.root.appendChild(button);
        });
        this.themeHost.appendChild(this.root);
        this.positionNear(anchor);
        document.addEventListener('mousedown', this.handleDocumentClick, true);
    }
    /**
     * Sets the callback invoked when a menu item is selected.
     *
     * @param handler - Selection handler.
     */
    AcExDropdownMenu.prototype.setOnSelect = function (handler) {
        this.onSelect = handler;
    };
    /**
     * Sets the callback invoked when the menu closes.
     *
     * @param handler - Close handler.
     */
    AcExDropdownMenu.prototype.setOnClose = function (handler) {
        this.onClose = handler;
    };
    /** Detaches the menu and removes the document click listener. */
    AcExDropdownMenu.prototype.close = function () {
        var _a;
        document.removeEventListener('mousedown', this.handleDocumentClick, true);
        this.root.remove();
        (_a = this.onClose) === null || _a === void 0 ? void 0 : _a.call(this);
    };
    /**
     * Positions the menu below the anchor, flipping above when near the viewport edge.
     *
     * @param anchor - Reference button bounding box.
     */
    AcExDropdownMenu.prototype.positionNear = function (anchor) {
        var rect = anchor.getBoundingClientRect();
        var menuRect = this.root.getBoundingClientRect();
        var top = rect.bottom + 4;
        var left = rect.left;
        if (top + menuRect.height > window.innerHeight - 8) {
            top = rect.top - menuRect.height - 4;
        }
        if (left + menuRect.width > window.innerWidth - 8) {
            left = window.innerWidth - menuRect.width - 8;
        }
        this.root.style.top = "".concat(Math.max(8, top), "px");
        this.root.style.left = "".concat(Math.max(8, left), "px");
    };
    return AcExDropdownMenu;
}());
export { AcExDropdownMenu };
//# sourceMappingURL=AcExDropdownMenu.js.map