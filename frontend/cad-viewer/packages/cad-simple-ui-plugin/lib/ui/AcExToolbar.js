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
import { AcApDocManager, AcEdOpenMode } from '@mlightcad/cad-simple-viewer';
import { createIconElement, ICON_CHEVRON_DOWN, ICON_CHEVRON_LEFT, ICON_CHEVRON_RIGHT, ICON_CHEVRON_UP } from '../assets/icons';
import { filterVisibleToolbarItems, isToolbarItemDisabled, itemRequiresDocument, resolveParentToolbarDisplay } from '../config/resolveToolbarItems';
import { isToolbarSeparatorItem } from '../config/toolbarItemUtils';
import { AcExDropdownMenu } from './AcExDropdownMenu';
import { ensureUiStyles } from './styles';
/**
 * Plain-DOM floating toolbar with dropdown submenus and toggle buttons.
 *
 * Disables command buttons while a document is loading and filters items by
 * document open mode.
 */
var AcExToolbar = /** @class */ (function () {
    /**
     * @param options - Host, placement, items, i18n, and command callback.
     */
    function AcExToolbar(options) {
        var _this = this;
        var _a, _b;
        this.options = options;
        /** Whether the toolbar is globally disabled during document open. */
        this.isDisabled = false;
        /** Current document open mode used for item visibility. */
        this.openMode = AcEdOpenMode.Read;
        /** Whether an active document is loaded. */
        this.hasDocument = false;
        /** Runtime submenu selection for parents with {@link AcExToolbarItem.childIcon} `'selected'`. */
        this.selectedChildByParent = new Map();
        /** Whether the toolbar root is shown. */
        this.visible = true;
        /** Re-renders buttons when a document becomes active. */
        this.handleDocumentActivated = function () {
            var _a, _b;
            _this.hasDocument = Boolean(AcApDocManager.instance.curDocument);
            _this.isDisabled = false;
            _this.syncRootClasses();
            _this.openMode =
                (_b = (_a = AcApDocManager.instance.curDocument) === null || _a === void 0 ? void 0 : _a.openMode) !== null && _b !== void 0 ? _b : AcEdOpenMode.Read;
            _this.renderButtons();
        };
        /** Disables the toolbar while a document is opening. */
        this.handleDocumentToBeOpened = function () {
            _this.isDisabled = true;
            _this.syncRootClasses();
        };
        ensureUiStyles();
        this.mountHost = options.host;
        this.themeHost = (_a = options.themeHost) !== null && _a !== void 0 ? _a : options.host;
        this.edgeOffset = (_b = options.edgeOffset) !== null && _b !== void 0 ? _b : 8;
        this.items = options.items;
        this.collapsed =
            Boolean(options.collapsible) && Boolean(options.defaultCollapsed);
        this.seedSelectedChildren(options.items);
        this.ensureMountHostLayout();
        this.root = document.createElement('div');
        this.syncRootClasses();
        this.root.setAttribute('role', 'toolbar');
        this.mountHost.appendChild(this.root);
        this.setupResizeObserver();
        AcApDocManager.instance.events.documentActivated.addEventListener(this.handleDocumentActivated);
        AcApDocManager.instance.events.documentToBeOpened.addEventListener(this.handleDocumentToBeOpened);
        this.handleDocumentActivated();
    }
    /**
     * Replaces the toolbar item list and re-renders buttons.
     *
     * @param items - New toolbar items.
     */
    AcExToolbar.prototype.updateItems = function (items) {
        this.items = items;
        this.seedSelectedChildren(items);
        this.renderButtons();
    };
    /** Refreshes open mode and re-renders (e.g. after locale or theme change). */
    AcExToolbar.prototype.refresh = function () {
        var _a, _b;
        this.openMode =
            (_b = (_a = AcApDocManager.instance.curDocument) === null || _a === void 0 ? void 0 : _a.openMode) !== null && _b !== void 0 ? _b : AcEdOpenMode.Read;
        this.renderButtons();
    };
    /**
     * Moves the toolbar to another host edge and updates orientation classes.
     *
     * @param placement - Target edge placement.
     */
    AcExToolbar.prototype.setPlacement = function (placement) {
        if (this.options.placement === placement)
            return;
        this.options.placement = placement;
        this.selectedChildByParent.set('toolbar-placement', "placement-".concat(placement));
        this.syncRootClasses();
        this.renderButtons();
    };
    /** Current inset from the canvas edge in px. */
    AcExToolbar.prototype.getEdgeOffset = function () {
        return this.edgeOffset;
    };
    /**
     * Sets the inset from the canvas edge and reclamps toolbar position.
     *
     * @param offset - Distance in px (clamped to >= 0).
     */
    AcExToolbar.prototype.setEdgeOffset = function (offset) {
        this.edgeOffset = Math.max(0, offset);
        this.scheduleSyncPosition();
    };
    /**
     * Moves the toolbar to another canvas mount element.
     *
     * @param newHost - New canvas container.
     */
    AcExToolbar.prototype.reparentTo = function (newHost) {
        var _a;
        if (this.mountHost === newHost)
            return;
        (_a = this.resizeObserver) === null || _a === void 0 ? void 0 : _a.disconnect();
        this.root.remove();
        this.mountHost = newHost;
        this.ensureMountHostLayout();
        this.mountHost.appendChild(this.root);
        this.setupResizeObserver();
        this.scheduleSyncPosition();
    };
    /**
     * Sets the active submenu child for a parent button.
     *
     * @param parentId - Parent toolbar item id.
     * @param childId - Selected child item id.
     */
    AcExToolbar.prototype.setSelectedChild = function (parentId, childId) {
        this.selectedChildByParent.set(parentId, childId);
    };
    Object.defineProperty(AcExToolbar.prototype, "placement", {
        /** Current toolbar edge placement. */
        get: function () {
            return this.options.placement;
        },
        enumerable: false,
        configurable: true
    });
    Object.defineProperty(AcExToolbar.prototype, "isCollapsed", {
        /** Whether the toolbar is collapsed to the toggle button only. */
        get: function () {
            return this.collapsed;
        },
        enumerable: false,
        configurable: true
    });
    Object.defineProperty(AcExToolbar.prototype, "isVisible", {
        /** Whether the toolbar root is visible. */
        get: function () {
            return this.visible;
        },
        enumerable: false,
        configurable: true
    });
    /**
     * Shows or hides the entire toolbar.
     *
     * @param visible - Target visibility.
     */
    AcExToolbar.prototype.setVisible = function (visible) {
        var _a, _b, _c;
        if (this.visible === visible)
            return;
        this.visible = visible;
        this.root.hidden = !visible;
        if (!visible) {
            (_a = this.openDropdown) === null || _a === void 0 ? void 0 : _a.close();
            this.openDropdown = undefined;
            (_c = (_b = this.options).onCollapse) === null || _c === void 0 ? void 0 : _c.call(_b);
        }
    };
    /**
     * Returns the layer toolbar button, expanding a collapsed toolbar first.
     */
    AcExToolbar.prototype.getLayerButtonAnchor = function () {
        var _a;
        if (this.options.collapsible && this.collapsed) {
            this.setCollapsed(false);
        }
        return ((_a = this.root.querySelector('[data-toolbar-item-id="layer"]')) !== null && _a !== void 0 ? _a : undefined);
    };
    /**
     * Sets collapsed state without toggling.
     *
     * @param collapsed - Target collapsed state.
     */
    AcExToolbar.prototype.setCollapsed = function (collapsed) {
        var _a, _b, _c;
        if (!this.options.collapsible || this.collapsed === collapsed)
            return;
        this.collapsed = collapsed;
        if (collapsed) {
            (_a = this.openDropdown) === null || _a === void 0 ? void 0 : _a.close();
            this.openDropdown = undefined;
            (_c = (_b = this.options).onCollapse) === null || _c === void 0 ? void 0 : _c.call(_b);
        }
        this.syncRootClasses();
        this.syncCollapseToggleButton();
        this.scheduleSyncPosition();
    };
    /** Removes listeners, closes dropdowns, and detaches the toolbar DOM. */
    AcExToolbar.prototype.destroy = function () {
        var _a, _b;
        if (this.layoutFrame !== undefined) {
            cancelAnimationFrame(this.layoutFrame);
            this.layoutFrame = undefined;
        }
        (_a = this.resizeObserver) === null || _a === void 0 ? void 0 : _a.disconnect();
        this.resizeObserver = undefined;
        (_b = this.openDropdown) === null || _b === void 0 ? void 0 : _b.close();
        AcApDocManager.instance.events.documentActivated.removeEventListener(this.handleDocumentActivated);
        AcApDocManager.instance.events.documentToBeOpened.removeEventListener(this.handleDocumentToBeOpened);
        this.root.remove();
    };
    /**
     * Returns the CSS orientation class suffix for the current placement.
     *
     * @returns `'vertical'` for left/right, `'horizontal'` for top/bottom.
     */
    AcExToolbar.prototype.getOrientationClass = function () {
        return this.options.placement === 'left' ||
            this.options.placement === 'right'
            ? 'vertical'
            : 'horizontal';
    };
    /** Applies placement, collapsed, and disabled classes on the root element. */
    AcExToolbar.prototype.syncRootClasses = function () {
        var classes = [
            'ml-ex-ui-toolbar',
            "is-".concat(this.getOrientationClass()),
            "is-".concat(this.options.placement)
        ];
        if (this.collapsed)
            classes.push('is-collapsed');
        if (this.isDisabled)
            classes.push('is-disabled');
        this.root.className = classes.join(' ');
    };
    /** Toggles collapsed state when {@link AcExToolbarOptions.collapsible} is enabled. */
    AcExToolbar.prototype.toggleCollapsed = function () {
        this.setCollapsed(!this.collapsed);
    };
    /**
     * Chevron for the collapse toggle: vertical placements use up/down;
     * horizontal placements (top/bottom) use left/right.
     */
    AcExToolbar.prototype.getCollapseToggleIcon = function () {
        var horizontal = this.options.placement === 'top' || this.options.placement === 'bottom';
        if (horizontal) {
            return this.collapsed ? ICON_CHEVRON_RIGHT : ICON_CHEVRON_LEFT;
        }
        return this.collapsed ? ICON_CHEVRON_DOWN : ICON_CHEVRON_UP;
    };
    /** Updates collapse toggle icon and labels after locale or state changes. */
    AcExToolbar.prototype.syncCollapseToggleButton = function (button) {
        var target = button !== null && button !== void 0 ? button : this.root.querySelector('[data-toolbar-item-id="toolbar-collapse"]');
        if (!target)
            return;
        var labelKey = this.collapsed ? 'toolbar.expand' : 'toolbar.collapse';
        target.replaceChildren(createIconElement(this.getCollapseToggleIcon()));
        target.title = this.options.i18n.t(labelKey);
        target.setAttribute('aria-label', target.title);
        target.setAttribute('aria-expanded', String(!this.collapsed));
    };
    /** Appends separator and collapse toggle when collapsible mode is enabled. */
    AcExToolbar.prototype.appendCollapseToggle = function () {
        var _this = this;
        if (!this.options.collapsible)
            return;
        var separator = document.createElement('div');
        separator.className = 'ml-ex-ui-toolbar-separator';
        separator.setAttribute('role', 'separator');
        this.root.appendChild(separator);
        var button = document.createElement('button');
        button.type = 'button';
        button.className = 'ml-ex-ui-toolbar-btn ml-ex-ui-toolbar-collapse-btn';
        button.dataset.toolbarItemId = 'toolbar-collapse';
        this.syncCollapseToggleButton(button);
        button.addEventListener('click', function (event) {
            event.stopPropagation();
            _this.toggleCollapsed();
        });
        this.root.appendChild(button);
    };
    /** Rebuilds all toolbar buttons from {@link items}. */
    AcExToolbar.prototype.renderButtons = function () {
        var _this = this;
        var _a;
        (_a = this.openDropdown) === null || _a === void 0 ? void 0 : _a.close();
        this.openDropdown = undefined;
        this.root.replaceChildren();
        var visibleItems = filterVisibleToolbarItems(this.items, this.openMode);
        visibleItems.forEach(function (item) {
            var _a;
            if (isToolbarSeparatorItem(item)) {
                var separator = document.createElement('div');
                separator.className = 'ml-ex-ui-toolbar-separator';
                separator.setAttribute('role', 'separator');
                if (item.id) {
                    separator.dataset.toolbarItemId = item.id;
                }
                _this.root.appendChild(separator);
                return;
            }
            var effective = resolveParentToolbarDisplay(item, _this.selectedChildByParent.get(item.id));
            var button = document.createElement('button');
            button.type = 'button';
            button.className = 'ml-ex-ui-toolbar-btn';
            button.title = effective.label
                ? _this.options.i18n.t(effective.label)
                : effective.id;
            button.setAttribute('aria-label', button.title);
            button.dataset.toolbarItemId = effective.id;
            if ((_a = effective.children) === null || _a === void 0 ? void 0 : _a.length) {
                button.classList.add('has-children');
            }
            if (effective.icon) {
                button.appendChild(createIconElement(effective.icon));
            }
            else if (effective.label) {
                var text = document.createElement('span');
                text.textContent = _this.options.i18n.t(effective.label);
                text.style.fontSize = '11px';
                text.style.padding = '0 4px';
                button.appendChild(text);
            }
            var disabled = (itemRequiresDocument(effective) &&
                (_this.isDisabled || !_this.hasDocument)) ||
                isToolbarItemDisabled(effective);
            button.disabled = disabled;
            button.addEventListener('click', function (event) {
                var _a, _b;
                event.stopPropagation();
                if (button.disabled)
                    return;
                if ((_a = effective.children) === null || _a === void 0 ? void 0 : _a.length) {
                    var visibleChildren = filterVisibleToolbarItems(effective.children, _this.openMode);
                    if (visibleChildren.length === 0)
                        return;
                    (_b = _this.openDropdown) === null || _b === void 0 ? void 0 : _b.close();
                    var dropdown_1 = new AcExDropdownMenu(_this.options.i18n, visibleChildren, button, _this.themeHost);
                    dropdown_1.setOnSelect(function (child) {
                        if (item.childIcon === 'selected') {
                            _this.selectedChildByParent.set(item.id, child.id);
                        }
                        if (child.action) {
                            child.action();
                        }
                        else if (child.command) {
                            _this.options.onCommand(child.command);
                        }
                        if (item.childIcon === 'selected' || item.toggle) {
                            _this.renderButtons();
                        }
                    });
                    dropdown_1.setOnClose(function () {
                        if (_this.openDropdown === dropdown_1) {
                            _this.openDropdown = undefined;
                        }
                    });
                    _this.openDropdown = dropdown_1;
                    return;
                }
                if (effective.anchorAction) {
                    effective.anchorAction(button);
                }
                else if (effective.action) {
                    effective.action();
                }
                else if (effective.command) {
                    _this.options.onCommand(effective.command);
                }
                if (item.toggle) {
                    window.setTimeout(function () { return _this.renderButtons(); }, 0);
                }
            });
            _this.root.appendChild(button);
        });
        this.appendCollapseToggle();
        this.scheduleSyncPosition();
    };
    AcExToolbar.prototype.ensureMountHostLayout = function () {
        if (getComputedStyle(this.mountHost).position === 'static') {
            this.mountHost.style.position = 'relative';
        }
        this.mountHost.classList.add('ml-ex-ui-toolbar-host');
    };
    AcExToolbar.prototype.setupResizeObserver = function () {
        var _this = this;
        var _a;
        (_a = this.resizeObserver) === null || _a === void 0 ? void 0 : _a.disconnect();
        this.resizeObserver = new ResizeObserver(function () {
            _this.scheduleSyncPosition();
        });
        this.resizeObserver.observe(this.mountHost);
    };
    AcExToolbar.prototype.scheduleSyncPosition = function () {
        var _this = this;
        if (this.layoutFrame !== undefined)
            return;
        this.layoutFrame = requestAnimationFrame(function () {
            _this.layoutFrame = undefined;
            _this.syncPosition();
        });
    };
    /** Positions the toolbar inside the canvas, clamped to the current host bounds. */
    AcExToolbar.prototype.syncPosition = function () {
        if (!this.root.isConnected || this.root.hidden)
            return;
        var offset = this.edgeOffset;
        var hostWidth = this.mountHost.clientWidth;
        var hostHeight = this.mountHost.clientHeight;
        if (hostWidth <= 0 || hostHeight <= 0)
            return;
        this.root.style.top = '';
        this.root.style.bottom = '';
        this.root.style.left = '';
        this.root.style.right = '';
        this.root.style.transform = '';
        this.root.style.maxWidth = '';
        this.root.style.maxHeight = '';
        var toolbarWidth = this.root.offsetWidth;
        var toolbarHeight = this.root.offsetHeight;
        var placement = this.options.placement;
        if (placement === 'top' || placement === 'bottom') {
            var maxLeft = Math.max(offset, hostWidth - toolbarWidth - offset);
            var idealLeft = (hostWidth - toolbarWidth) / 2;
            var left = Math.min(maxLeft, Math.max(offset, idealLeft));
            this.root.style.left = "".concat(left, "px");
            this.root.style.maxWidth = "".concat(Math.max(0, hostWidth - offset * 2), "px");
            if (placement === 'top') {
                this.root.style.top = "".concat(offset, "px");
            }
            else {
                this.root.style.bottom = "".concat(offset, "px");
            }
            return;
        }
        var maxTop = Math.max(offset, hostHeight - toolbarHeight - offset);
        var idealTop = (hostHeight - toolbarHeight) / 2;
        var top = Math.min(maxTop, Math.max(offset, idealTop));
        this.root.style.top = "".concat(top, "px");
        this.root.style.maxHeight = "".concat(Math.max(0, hostHeight - offset * 2), "px");
        if (placement === 'left') {
            this.root.style.left = "".concat(offset, "px");
        }
        else {
            this.root.style.right = "".concat(offset, "px");
        }
    };
    /** Seeds submenu selection from {@link AcExToolbarItem.selectedChildId}. */
    AcExToolbar.prototype.seedSelectedChildren = function (items) {
        var e_1, _a;
        try {
            for (var items_1 = __values(items), items_1_1 = items_1.next(); !items_1_1.done; items_1_1 = items_1.next()) {
                var item = items_1_1.value;
                if (isToolbarSeparatorItem(item))
                    continue;
                if (item.childIcon === 'selected' && item.selectedChildId) {
                    this.selectedChildByParent.set(item.id, item.selectedChildId);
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
    };
    return AcExToolbar;
}());
export { AcExToolbar };
//# sourceMappingURL=AcExToolbar.js.map