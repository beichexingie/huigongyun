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
import { AcApDocManager, AcApI18n, AcEdCommandStack } from '@mlightcad/cad-simple-viewer';
import packageJson from '../package.json';
import { AcApLayerUiCmd, AcExLayerDockController, AcExLayerUiControllerHolder } from './command/AcApLayerUiCmd';
import { prependToolbarLayoutSwitcher } from './config/createToolbarLayoutSwitcher';
import { normalizePluginOptions } from './config/normalizePluginOptions';
import { resolveDockMountTarget } from './config/resolveDockMountTarget';
import { resolveToolbarItems } from './config/resolveToolbarItems';
import { resolveToolbarMountTarget } from './config/resolveToolbarMountTarget';
import { toolbarItemsIncludeItem } from './config/toolbarItemUtils';
import { SIMPLE_UI_PLUGIN_NAME } from './config/types';
import { AcExI18n, registerSimpleUiI18n } from './i18n';
import { AcExUiThemeSync } from './theme/AcExUiThemeSync';
import { AcExDockPanel } from './ui/AcExDockPanel';
import { AcExLayerListView } from './ui/AcExLayerListView';
import { AcExToolbar } from './ui/AcExToolbar';
import { removeUiStylesIfUnused } from './ui/styles';
var LAYERS_TAB_ID = 'layers';
/**
 * CAD viewer plugin that adds a framework-agnostic toolbar and layer manager.
 *
 * Registers the `layer` command when the toolbar includes a layer button, injects
 * shared UI styles, and keeps theme and locale in sync with {@link AcApI18n} and
 * the `COLORTHEME` system variable.
 */
var AcApSimpleUiPlugin = /** @class */ (function () {
    /**
     * @param options - Toolbar, layer manager, dock panel, and host configuration.
     */
    function AcApSimpleUiPlugin(options) {
        if (options === void 0) { options = {}; }
        var _this = this;
        this.options = options;
        /** {@link SIMPLE_UI_PLUGIN_NAME} */
        this.name = SIMPLE_UI_PLUGIN_NAME;
        /** Plugin semver string. */
        this.version = packageJson.version;
        /** Human-readable plugin summary. */
        this.description = 'Framework-agnostic toolbar and layer manager UI';
        /** Mutable delegate for the registered `layer` command. */
        this.layerUiControllerHolder = new AcExLayerUiControllerHolder();
        /** Resolved toolbar items before layer action wiring. */
        this.baseToolbarItems = [];
        /** Raw toolbar items configuration last applied via {@link setToolbarItems}. */
        this.toolbarItemsInput = 'default';
        /** Whether the toolbar includes a layer button. */
        this.hasLayerToolbarItem = false;
        /** Whether {@link dockPanel} was explicitly enabled in options. */
        this.dockPanelExplicitlyEnabled = false;
        /** Current toolbar edge placement (mutable via toolbar settings button). */
        this.toolbarPlacement = 'right';
        /** Whether the viewer toolbar supports collapse/expand. */
        this.toolbarCollapsible = false;
        /** Inset of the viewer toolbar from the canvas edge in px. */
        this.toolbarEdgeOffset = 8;
        /** Commands registered during {@link onLoad} for cleanup on unload. */
        this.registeredCommands = [];
        /** Refreshes toolbar and layer UI when the app locale changes. */
        this.handleLocaleChanged = function () {
            var _a, _b, _c;
            (_a = _this.layerListView) === null || _a === void 0 ? void 0 : _a.refreshLocale();
            (_b = _this.dockPanel) === null || _b === void 0 ? void 0 : _b.refreshLocale();
            (_c = _this.toolbar) === null || _c === void 0 ? void 0 : _c.refresh();
        };
        /** Re-resolves mount targets after the viewer view becomes available. */
        this.handleDocumentActivatedForDock = function () {
            var _a;
            if (_this.hasLayerToolbarItem) {
                _this.mountLayerDockUi();
            }
            _this.tryUpgradeDockMountTarget();
            (_a = _this.dockPanel) === null || _a === void 0 ? void 0 : _a.ensureMounted();
            _this.tryUpgradeToolbarMountTarget();
        };
    }
    /**
     * Adds a tab to the dock panel and opens it.
     * Creates the dock panel container when it does not exist yet.
     *
     * @param tab - Tab definition.
     * @returns Whether the tab was added.
     */
    AcApSimpleUiPlugin.prototype.addDockPanelTab = function (tab) {
        if (!tab.labelKey && !tab.label)
            return false;
        this.ensureDockReady();
        if (!this.dockPanel)
            return false;
        if (!this.dockPanel.addTab(tab))
            return false;
        this.dockPanel.open(tab.id);
        return true;
    };
    /** Whether the dock panel is open. */
    AcApSimpleUiPlugin.prototype.isDockPanelOpen = function () {
        var _a, _b;
        return (_b = (_a = this.dockPanel) === null || _a === void 0 ? void 0 : _a.isOpen) !== null && _b !== void 0 ? _b : false;
    };
    /** Whether a dock panel tab with the given id is registered. */
    AcApSimpleUiPlugin.prototype.hasDockPanelTab = function (tabId) {
        var _a, _b;
        return (_b = (_a = this.dockPanel) === null || _a === void 0 ? void 0 : _a.hasTab(tabId)) !== null && _b !== void 0 ? _b : false;
    };
    /**
     * Opens the dock panel and activates a tab, or closes the panel when that tab
     * is already active.
     *
     * @param tabId - Tab to toggle.
     * @returns `true` when applied; `false` when the tab or dock panel is unavailable.
     */
    AcApSimpleUiPlugin.prototype.toggleDockPanelTab = function (tabId) {
        var _a;
        if (!((_a = this.dockPanel) === null || _a === void 0 ? void 0 : _a.hasTab(tabId))) {
            return false;
        }
        this.ensureDockReady();
        if (!this.dockPanel) {
            return false;
        }
        this.dockPanel.toggle(tabId);
        return true;
    };
    /**
     * Opens or closes the dock panel.
     *
     * @param open - Target open state.
     * @returns `true` when applied; `false` when the dock panel is unavailable.
     */
    AcApSimpleUiPlugin.prototype.setDockPanelOpen = function (open) {
        if (open) {
            this.ensureDockReady();
            if (!this.dockPanel) {
                console.warn('[SimpleUiPlugin] setDockPanelOpen skipped: dock panel is unavailable.');
                return false;
            }
            this.dockPanel.open();
            return true;
        }
        if (!this.dockPanel) {
            return true;
        }
        this.dockPanel.close();
        return true;
    };
    /** Returns the dock panel side, if the dock panel exists. */
    AcApSimpleUiPlugin.prototype.getDockPanelSide = function () {
        var _a;
        return (_a = this.dockPanel) === null || _a === void 0 ? void 0 : _a.getSide();
    };
    /** Returns the dock panel size in px, if the dock panel exists. */
    AcApSimpleUiPlugin.prototype.getDockPanelSize = function () {
        var _a;
        return (_a = this.dockPanel) === null || _a === void 0 ? void 0 : _a.getSize();
    };
    /**
     * Sets the dock panel width or height in px.
     *
     * @param size - Target size in px.
     * @returns `true` when applied; `false` when the dock panel is unavailable.
     */
    AcApSimpleUiPlugin.prototype.setDockPanelSize = function (size) {
        this.ensureDockReady();
        if (!this.dockPanel) {
            console.warn('[SimpleUiPlugin] setDockPanelSize skipped: dock panel is unavailable.');
            return false;
        }
        this.dockPanel.setPanelSize(size);
        return true;
    };
    /** Returns the toolbar item configuration last passed to {@link setToolbarItems}. */
    AcApSimpleUiPlugin.prototype.getToolbarItems = function () {
        return this.toolbarItemsInput;
    };
    /**
     * Replaces the entire toolbar item list at runtime.
     *
     * Unlike `toolbar.appendItems`, this replaces the full `items` collection.
     * Preset references and `'default'` are resolved using the same rules as
     * initial plugin load.
     *
     * @param items - Full toolbar layout definition.
     * @param layoutSwitcher - Optional layout submenu button prepended before `items`.
     */
    AcApSimpleUiPlugin.prototype.setToolbarItems = function (items, layoutSwitcher) {
        if (!this.toolbar)
            return;
        this.toolbarItemsInput = items;
        var resolved = this.resolveBaseToolbarItems(items);
        this.baseToolbarItems = layoutSwitcher
            ? prependToolbarLayoutSwitcher(resolved, layoutSwitcher)
            : resolved;
        this.syncLayerToolbarItem();
        this.renderToolbarItems();
    };
    /** Returns the viewer toolbar edge placement. */
    AcApSimpleUiPlugin.prototype.getToolbarPlacement = function () {
        return this.toolbarPlacement;
    };
    /**
     * Moves the viewer toolbar to another host edge.
     *
     * @param placement - Target edge placement.
     * @returns `true` when applied; `false` when the toolbar is unavailable.
     */
    AcApSimpleUiPlugin.prototype.setToolbarPlacement = function (placement) {
        if (!this.toolbar) {
            console.warn('[SimpleUiPlugin] setToolbarPlacement skipped: toolbar is unavailable.');
            return false;
        }
        this.applyToolbarPlacement(placement);
        return true;
    };
    /** Whether the viewer toolbar is visible. */
    AcApSimpleUiPlugin.prototype.isToolbarVisible = function () {
        var _a, _b;
        return (_b = (_a = this.toolbar) === null || _a === void 0 ? void 0 : _a.isVisible) !== null && _b !== void 0 ? _b : false;
    };
    /**
     * Shows or hides the viewer toolbar.
     *
     * @param visible - Target visibility.
     * @returns `true` when applied; `false` when the toolbar is unavailable.
     */
    AcApSimpleUiPlugin.prototype.setToolbarVisible = function (visible) {
        var _a;
        if (!this.toolbar) {
            console.warn('[SimpleUiPlugin] setToolbarVisible skipped: toolbar is unavailable.');
            return false;
        }
        this.toolbar.setVisible(visible);
        if (!visible) {
            (_a = this.dockPanel) === null || _a === void 0 ? void 0 : _a.close();
        }
        return true;
    };
    /** Whether the viewer toolbar is collapsed to its toggle button. */
    AcApSimpleUiPlugin.prototype.isToolbarCollapsed = function () {
        var _a, _b;
        return (_b = (_a = this.toolbar) === null || _a === void 0 ? void 0 : _a.isCollapsed) !== null && _b !== void 0 ? _b : false;
    };
    /**
     * Collapses or expands the viewer toolbar when {@link toolbar.collapsible} is enabled.
     *
     * @param collapsed - Target collapsed state.
     * @returns `true` when applied; `false` when the toolbar is unavailable or not collapsible.
     */
    AcApSimpleUiPlugin.prototype.setToolbarCollapsed = function (collapsed) {
        if (!this.toolbar) {
            console.warn('[SimpleUiPlugin] setToolbarCollapsed skipped: toolbar is unavailable.');
            return false;
        }
        if (!this.toolbarCollapsible) {
            console.warn('[SimpleUiPlugin] setToolbarCollapsed skipped: toolbar is not collapsible.');
            return false;
        }
        this.toolbar.setCollapsed(collapsed);
        return true;
    };
    /** Returns the viewer toolbar inset from the canvas edge in px. */
    AcApSimpleUiPlugin.prototype.getToolbarEdgeOffset = function () {
        var _a, _b;
        return (_b = (_a = this.toolbar) === null || _a === void 0 ? void 0 : _a.getEdgeOffset()) !== null && _b !== void 0 ? _b : this.toolbarEdgeOffset;
    };
    /**
     * Sets the viewer toolbar inset from the canvas edge.
     *
     * @param offset - Distance in px (clamped to >= 0).
     * @returns `true` when applied; `false` when the toolbar is unavailable.
     */
    AcApSimpleUiPlugin.prototype.setToolbarEdgeOffset = function (offset) {
        if (!this.toolbar) {
            console.warn('[SimpleUiPlugin] setToolbarEdgeOffset skipped: toolbar is unavailable.');
            return false;
        }
        this.toolbarEdgeOffset = Math.max(0, offset);
        this.toolbar.setEdgeOffset(this.toolbarEdgeOffset);
        return true;
    };
    /**
     * Creates UI components, registers commands, and starts theme sync.
     *
     * @param _context - Application context (unused).
     * @param commandManager - Command stack used to register `layer`.
     */
    AcApSimpleUiPlugin.prototype.onLoad = function (_context, commandManager) {
        var _this = this;
        var _a, _b, _c, _d, _e, _f, _g, _h, _j, _k, _l, _m, _o, _p;
        registerSimpleUiI18n();
        this.commandManager = commandManager;
        var resolvedOptions = normalizePluginOptions(this.options);
        var host = (_c = (_a = resolvedOptions.host) !== null && _a !== void 0 ? _a : (_b = AcApDocManager.instance.curView) === null || _b === void 0 ? void 0 : _b.container) !== null && _c !== void 0 ? _c : document.body;
        this.hostEl = host;
        this.dockPanelMountTargetOption = (_d = this.options.dockPanel) === null || _d === void 0 ? void 0 : _d.mountTarget;
        this.toolbarMountTargetOption = (_e = this.options.toolbar) === null || _e === void 0 ? void 0 : _e.mountTarget;
        this.toolbarPlacement = (_f = resolvedOptions.toolbar.placement) !== null && _f !== void 0 ? _f : 'right';
        this.toolbarCollapsible = (_g = resolvedOptions.toolbar.collapsible) !== null && _g !== void 0 ? _g : false;
        this.toolbarEdgeOffset = (_h = resolvedOptions.toolbar.edgeOffset) !== null && _h !== void 0 ? _h : 8;
        this.dockPanelExplicitlyEnabled = resolvedOptions.dockPanel.enabled === true;
        this.dockPanelDefaults = {
            defaultOpen: (_j = resolvedOptions.dockPanel.defaultOpen) !== null && _j !== void 0 ? _j : false,
            defaultSide: (_k = resolvedOptions.dockPanel.defaultSide) !== null && _k !== void 0 ? _k : 'left',
            defaultHeight: (_l = resolvedOptions.dockPanel.defaultHeight) !== null && _l !== void 0 ? _l : 240,
            defaultWidth: (_m = resolvedOptions.dockPanel.defaultWidth) !== null && _m !== void 0 ? _m : 280
        };
        this.themeSync = new AcExUiThemeSync(host, function () { var _a; return (_a = _this.toolbar) === null || _a === void 0 ? void 0 : _a.refresh(); });
        this.themeSync.start();
        this.i18n = new AcExI18n();
        AcApI18n.events.localeChanged.addEventListener(this.handleLocaleChanged);
        AcApDocManager.instance.events.documentActivated.addEventListener(this.handleDocumentActivatedForDock);
        var toolbarEnabled = resolvedOptions.toolbar.enabled;
        this.toolbarItemsInput = (_o = resolvedOptions.toolbar.items) !== null && _o !== void 0 ? _o : 'default';
        this.baseToolbarItems = toolbarEnabled
            ? resolveToolbarItems(resolvedOptions.toolbar, this.getToolbarContext())
            : [];
        this.hasLayerToolbarItem = toolbarItemsIncludeItem(this.baseToolbarItems, 'layer');
        if (resolvedOptions.shouldCreateDockPanel) {
            this.ensureDockPanel();
        }
        if (this.hasLayerToolbarItem) {
            this.mountLayerDockUi();
            this.registerLayerCommand(commandManager);
        }
        if (toolbarEnabled) {
            var toolbarMountEl = (_p = this.getToolbarMountEl()) !== null && _p !== void 0 ? _p : host;
            this.toolbarMountEl = toolbarMountEl;
            this.toolbar = new AcExToolbar({
                host: toolbarMountEl,
                themeHost: host,
                placement: this.toolbarPlacement,
                edgeOffset: this.toolbarEdgeOffset,
                items: this.baseToolbarItems,
                i18n: this.i18n,
                collapsible: resolvedOptions.toolbar.collapsible,
                defaultCollapsed: resolvedOptions.toolbar.defaultCollapsed,
                onCollapse: function () {
                    var _a;
                    (_a = _this.dockPanel) === null || _a === void 0 ? void 0 : _a.close();
                },
                onCommand: function (command) {
                    AcApDocManager.instance.sendStringToExecute(command);
                }
            });
        }
    };
    /** Resolves the canvas element that receives the floating toolbar. */
    AcApSimpleUiPlugin.prototype.getToolbarMountEl = function () {
        if (!this.hostEl)
            return undefined;
        return resolveToolbarMountTarget(this.hostEl, this.toolbarMountTargetOption);
    };
    /**
     * Moves the toolbar from a host fallback to the canvas container once available.
     */
    AcApSimpleUiPlugin.prototype.tryUpgradeToolbarMountTarget = function () {
        if (this.toolbarMountTargetOption || !this.hostEl || !this.toolbar) {
            return;
        }
        var preferred = resolveToolbarMountTarget(this.hostEl);
        if (preferred === this.toolbarMountEl || preferred === this.hostEl) {
            return;
        }
        if (this.toolbarMountEl !== this.hostEl) {
            return;
        }
        this.toolbar.reparentTo(preferred);
        this.toolbarMountEl = preferred;
    };
    /** Context passed when resolving default toolbar presets. */
    AcApSimpleUiPlugin.prototype.getToolbarContext = function () {
        var _this = this;
        return {
            getTheme: function () { var _a, _b; return (_b = (_a = _this.themeSync) === null || _a === void 0 ? void 0 : _a.getTheme()) !== null && _b !== void 0 ? _b : 'dark'; },
            setTheme: function (theme) { var _a; return (_a = _this.themeSync) === null || _a === void 0 ? void 0 : _a.setTheme(theme); },
            getLocale: function () { return AcApI18n.currentLocale; },
            toggleLocale: function () { return _this.toggleLocale(); },
            getPlacement: function () { return _this.toolbarPlacement; },
            setPlacement: function (placement) {
                _this.applyToolbarPlacement(placement);
            }
        };
    };
    /** Resolves raw toolbar input into concrete toolbar items. */
    AcApSimpleUiPlugin.prototype.resolveBaseToolbarItems = function (items) {
        return resolveToolbarItems({ items: items, appendItems: undefined }, this.getToolbarContext());
    };
    /** Applies {@link baseToolbarItems} to the toolbar. */
    AcApSimpleUiPlugin.prototype.renderToolbarItems = function () {
        var _a;
        (_a = this.toolbar) === null || _a === void 0 ? void 0 : _a.updateItems(this.baseToolbarItems);
    };
    /** Mounts or tears down layer UI when the layer toolbar button is added or removed. */
    AcApSimpleUiPlugin.prototype.syncLayerToolbarItem = function () {
        var hadLayer = this.hasLayerToolbarItem;
        var hasLayer = toolbarItemsIncludeItem(this.baseToolbarItems, 'layer');
        this.hasLayerToolbarItem = hasLayer;
        if (hasLayer && !hadLayer) {
            this.ensureLayerCommandRegistered();
            this.mountLayerDockUi();
        }
        else if (!hasLayer && hadLayer) {
            this.teardownLayerUi();
            this.unregisterLayerCommand();
        }
    };
    /** Removes the `layer` command when the layer toolbar button is removed at runtime. */
    AcApSimpleUiPlugin.prototype.unregisterLayerCommand = function () {
        if (!this.commandManager)
            return;
        var group = AcEdCommandStack.SYSTEMT_COMMAND_GROUP_NAME;
        var index = this.registeredCommands.findIndex(function (cmd) { return cmd.name === 'layer'; });
        if (index === -1)
            return;
        this.commandManager.removeCmd(group, 'layer');
        this.registeredCommands.splice(index, 1);
    };
    /** Registers the `layer` command when a layer button appears at runtime. */
    AcApSimpleUiPlugin.prototype.ensureLayerCommandRegistered = function () {
        if (!this.commandManager)
            return;
        if (this.registeredCommands.some(function (cmd) { return cmd.name === 'layer'; }))
            return;
        this.registerLayerCommand(this.commandManager);
    };
    /** Registers the `layer` command with dock preparation wired in. */
    AcApSimpleUiPlugin.prototype.registerLayerCommand = function (commandManager) {
        var group = AcEdCommandStack.SYSTEMT_COMMAND_GROUP_NAME;
        commandManager.addCommand(group, 'layer', 'layer', this.createLayerCommand());
        this.registeredCommands.push({ group: group, name: 'layer' });
    };
    /** Creates the `layer` command that prepares the dock panel before opening layers. */
    AcApSimpleUiPlugin.prototype.createLayerCommand = function () {
        var _this = this;
        return new AcApLayerUiCmd({
            prepare: function () { return _this.prepareLayerDockForCommand(); },
            toggle: function () { return _this.layerUiControllerHolder.toggleFromCommand(); }
        });
    };
    /** Ensures the dock panel and layers tab exist for the `layer` command. */
    AcApSimpleUiPlugin.prototype.prepareLayerDockForCommand = function () {
        this.mountLayerDockUi();
        this.tryUpgradeDockMountTarget();
    };
    /** Ensures the dock panel exists, layers tab is mounted, and mount target is current. */
    AcApSimpleUiPlugin.prototype.ensureDockReady = function () {
        if (!this.dockPanel) {
            this.prepareDockPanel();
            return;
        }
        if (this.hasLayerToolbarItem && !this.dockPanel.hasTab(LAYERS_TAB_ID)) {
            this.mountLayerDockUi();
        }
        this.tryUpgradeDockMountTarget();
        this.dockPanel.ensureMounted();
    };
    /** Ensures the dock panel exists, is mounted on the current target, and has layer tabs when applicable. */
    AcApSimpleUiPlugin.prototype.prepareDockPanel = function () {
        if (this.hasLayerToolbarItem) {
            this.mountLayerDockUi();
        }
        else {
            this.ensureDockPanel();
        }
        this.tryUpgradeDockMountTarget();
    };
    /** Ensures the dock panel container exists. */
    AcApSimpleUiPlugin.prototype.ensureDockPanel = function () {
        var mountEl = this.getDockMountEl();
        if (!mountEl || !this.i18n || !this.dockPanelDefaults) {
            return;
        }
        if (this.dockPanel) {
            return;
        }
        this.dockPanel = new AcExDockPanel({
            host: mountEl,
            i18n: this.i18n,
            defaultSide: this.dockPanelDefaults.defaultSide,
            defaultOpen: this.dockPanelDefaults.defaultOpen,
            defaultHeight: this.dockPanelDefaults.defaultHeight,
            defaultWidth: this.dockPanelDefaults.defaultWidth
        });
    };
    /** Resolves the dock mount element (lazy; canvas parent may appear after load). */
    AcApSimpleUiPlugin.prototype.getDockMountEl = function () {
        if (!this.hostEl)
            return undefined;
        return resolveDockMountTarget(this.hostEl, this.dockPanelMountTargetOption);
    };
    /**
     * Moves the dock panel from a host fallback to the canvas parent once available.
     */
    AcApSimpleUiPlugin.prototype.tryUpgradeDockMountTarget = function () {
        if (this.dockPanelMountTargetOption || !this.hostEl || !this.dockPanel) {
            return;
        }
        var preferred = resolveDockMountTarget(this.hostEl);
        var current = this.dockPanel.getMountHost();
        if (current === preferred) {
            return;
        }
        // Only upgrade from the host fallback to the canvas parent.
        if (current !== this.hostEl || preferred === this.hostEl) {
            return;
        }
        this.dockPanel.reparentTo(preferred);
        this.refreshLayerDockController();
    };
    /** Rebinds the layer dock controller after the dock panel moves. */
    AcApSimpleUiPlugin.prototype.refreshLayerDockController = function () {
        var _a, _b;
        if (!((_a = this.dockPanel) === null || _a === void 0 ? void 0 : _a.hasTab(LAYERS_TAB_ID))) {
            return;
        }
        (_b = this.layerDockController) === null || _b === void 0 ? void 0 : _b.destroy();
        this.layerDockController = new AcExLayerDockController(this.dockPanel, LAYERS_TAB_ID);
        this.layerUiControllerHolder.current = this.layerDockController;
    };
    /** Mounts the layer list in the dock panel layers tab. */
    AcApSimpleUiPlugin.prototype.mountLayerDockUi = function () {
        if (!this.hostEl || !this.i18n)
            return;
        this.ensureDockPanel();
        if (!this.dockPanel)
            return;
        if (this.dockPanel.hasTab(LAYERS_TAB_ID)) {
            this.refreshLayerDockController();
            return;
        }
        this.layerListView = new AcExLayerListView({
            editor: AcApDocManager.instance,
            i18n: this.i18n,
            host: this.hostEl,
            showHeader: false
        });
        var added = this.dockPanel.addTab({
            id: LAYERS_TAB_ID,
            labelKey: 'dockPanel.tab.layers',
            content: this.layerListView.element
        });
        if (!added) {
            this.layerListView.destroy();
            this.layerListView = undefined;
            return;
        }
        this.layerDockController = new AcExLayerDockController(this.dockPanel, LAYERS_TAB_ID);
        this.layerUiControllerHolder.current = this.layerDockController;
    };
    /** Tears down active layer UI without removing the dock shell. */
    AcApSimpleUiPlugin.prototype.teardownLayerUi = function () {
        var _a, _b, _c, _d;
        (_a = this.dockPanel) === null || _a === void 0 ? void 0 : _a.close();
        (_b = this.dockPanel) === null || _b === void 0 ? void 0 : _b.removeTab(LAYERS_TAB_ID);
        (_c = this.layerListView) === null || _c === void 0 ? void 0 : _c.destroy();
        this.layerListView = undefined;
        (_d = this.layerDockController) === null || _d === void 0 ? void 0 : _d.destroy();
        this.layerDockController = undefined;
        this.layerUiControllerHolder.current = undefined;
        if (this.dockPanel &&
            !this.dockPanelExplicitlyEnabled &&
            !this.dockPanel.hasTabs) {
            this.dockPanel.destroy();
            this.dockPanel = undefined;
        }
    };
    /** Updates toolbar placement. */
    AcApSimpleUiPlugin.prototype.applyToolbarPlacement = function (placement) {
        var _a;
        this.toolbarPlacement = placement;
        (_a = this.toolbar) === null || _a === void 0 ? void 0 : _a.setPlacement(placement);
    };
    /**
     * Tears down UI, unregisters commands, and removes injected styles if unused.
     *
     * @param _context - Application context (unused).
     * @param commandManager - Command stack used to remove registered commands.
     */
    AcApSimpleUiPlugin.prototype.onUnload = function (_context, commandManager) {
        var e_1, _a;
        var _b, _c, _d;
        AcApI18n.events.localeChanged.removeEventListener(this.handleLocaleChanged);
        AcApDocManager.instance.events.documentActivated.removeEventListener(this.handleDocumentActivatedForDock);
        try {
            for (var _e = __values(this.registeredCommands), _f = _e.next(); !_f.done; _f = _e.next()) {
                var cmd = _f.value;
                commandManager.removeCmd(cmd.group, cmd.name);
            }
        }
        catch (e_1_1) { e_1 = { error: e_1_1 }; }
        finally {
            try {
                if (_f && !_f.done && (_a = _e.return)) _a.call(_e);
            }
            finally { if (e_1) throw e_1.error; }
        }
        this.registeredCommands = [];
        this.teardownLayerUi();
        (_b = this.toolbar) === null || _b === void 0 ? void 0 : _b.destroy();
        (_c = this.dockPanel) === null || _c === void 0 ? void 0 : _c.destroy();
        this.toolbar = undefined;
        this.toolbarMountEl = undefined;
        this.toolbarMountTargetOption = undefined;
        this.dockPanel = undefined;
        this.hostEl = undefined;
        this.dockPanelMountTargetOption = undefined;
        this.baseToolbarItems = [];
        this.toolbarItemsInput = 'default';
        this.hasLayerToolbarItem = false;
        this.commandManager = undefined;
        this.i18n = undefined;
        (_d = this.themeSync) === null || _d === void 0 ? void 0 : _d.stop();
        this.themeSync = undefined;
        removeUiStylesIfUnused();
    };
    /** Toggles {@link AcApI18n.currentLocale} between English and Chinese. */
    AcApSimpleUiPlugin.prototype.toggleLocale = function () {
        var next = AcApI18n.currentLocale === 'en' ? 'zh' : 'en';
        AcApI18n.setCurrentLocale(next);
    };
    return AcApSimpleUiPlugin;
}());
export { AcApSimpleUiPlugin };
/**
 * Factory for {@link AcApSimpleUiPlugin}.
 *
 * @param options - Plugin configuration.
 * @returns A new plugin instance ready for {@link AcApPluginManager.loadPlugin}.
 */
export function createSimpleUiPlugin(options) {
    if (options === void 0) { options = {}; }
    return new AcApSimpleUiPlugin(options);
}
//# sourceMappingURL=createSimpleUiPlugin.js.map