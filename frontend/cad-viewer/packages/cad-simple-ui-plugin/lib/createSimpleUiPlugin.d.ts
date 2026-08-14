import { AcApContext, AcApPlugin, AcEdCommandStack } from '@mlightcad/cad-simple-viewer';
import { AcExDockPanelSide, AcExSimpleUiPluginOptions, AcExToolbarItem, AcExToolbarItemsInput, AcExToolbarPlacement } from './config/types';
import { type AcExDockPanelTab } from './ui/AcExDockPanel';
/**
 * CAD viewer plugin that adds a framework-agnostic toolbar and layer manager.
 *
 * Registers the `layer` command when the toolbar includes a layer button, injects
 * shared UI styles, and keeps theme and locale in sync with {@link AcApI18n} and
 * the `COLORTHEME` system variable.
 */
export declare class AcApSimpleUiPlugin implements AcApPlugin {
    private readonly options;
    /** {@link SIMPLE_UI_PLUGIN_NAME} */
    name: string;
    /** Plugin semver string. */
    version: string;
    /** Human-readable plugin summary. */
    description: string;
    /** Layer list view mounted in the dock panel layers tab. */
    private layerListView?;
    /** Chrome DevTools-style dock panel container. */
    private dockPanel?;
    /** Dock-mode layer controller (for cleanup). */
    private layerDockController?;
    /** Mutable delegate for the registered `layer` command. */
    private readonly layerUiControllerHolder;
    /** Configurable toolbar instance. */
    private toolbar?;
    /** Scoped i18n helper for plugin strings. */
    private i18n?;
    /** Syncs UI theme with host attribute and database sysvar. */
    private themeSync?;
    /** Viewer host element receiving UI chrome. */
    private hostEl?;
    /** Explicit dock mount override from plugin options. */
    private dockPanelMountTargetOption?;
    /** Resolved toolbar items before layer action wiring. */
    private baseToolbarItems;
    /** Raw toolbar items configuration last applied via {@link setToolbarItems}. */
    private toolbarItemsInput;
    /** Command stack reference for dynamic layer command registration. */
    private commandManager?;
    /** Whether the toolbar includes a layer button. */
    private hasLayerToolbarItem;
    /** Whether {@link dockPanel} was explicitly enabled in options. */
    private dockPanelExplicitlyEnabled;
    /** Normalized dock panel defaults from plugin options. */
    private dockPanelDefaults?;
    /** Current toolbar edge placement (mutable via toolbar settings button). */
    private toolbarPlacement;
    /** Whether the viewer toolbar supports collapse/expand. */
    private toolbarCollapsible;
    /** Canvas element receiving the floating viewer toolbar. */
    private toolbarMountEl?;
    /** Explicit toolbar mount override from plugin options. */
    private toolbarMountTargetOption?;
    /** Inset of the viewer toolbar from the canvas edge in px. */
    private toolbarEdgeOffset;
    /** Commands registered during {@link onLoad} for cleanup on unload. */
    private registeredCommands;
    /** Refreshes toolbar and layer UI when the app locale changes. */
    private handleLocaleChanged;
    /** Re-resolves mount targets after the viewer view becomes available. */
    private handleDocumentActivatedForDock;
    /**
     * @param options - Toolbar, layer manager, dock panel, and host configuration.
     */
    constructor(options?: AcExSimpleUiPluginOptions);
    /**
     * Adds a tab to the dock panel and opens it.
     * Creates the dock panel container when it does not exist yet.
     *
     * @param tab - Tab definition.
     * @returns Whether the tab was added.
     */
    addDockPanelTab(tab: AcExDockPanelTab): boolean;
    /** Whether the dock panel is open. */
    isDockPanelOpen(): boolean;
    /** Whether a dock panel tab with the given id is registered. */
    hasDockPanelTab(tabId: string): boolean;
    /**
     * Opens the dock panel and activates a tab, or closes the panel when that tab
     * is already active.
     *
     * @param tabId - Tab to toggle.
     * @returns `true` when applied; `false` when the tab or dock panel is unavailable.
     */
    toggleDockPanelTab(tabId: string): boolean;
    /**
     * Opens or closes the dock panel.
     *
     * @param open - Target open state.
     * @returns `true` when applied; `false` when the dock panel is unavailable.
     */
    setDockPanelOpen(open: boolean): boolean;
    /** Returns the dock panel side, if the dock panel exists. */
    getDockPanelSide(): AcExDockPanelSide | undefined;
    /** Returns the dock panel size in px, if the dock panel exists. */
    getDockPanelSize(): number | undefined;
    /**
     * Sets the dock panel width or height in px.
     *
     * @param size - Target size in px.
     * @returns `true` when applied; `false` when the dock panel is unavailable.
     */
    setDockPanelSize(size: number): boolean;
    /** Returns the toolbar item configuration last passed to {@link setToolbarItems}. */
    getToolbarItems(): AcExToolbarItemsInput;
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
    setToolbarItems(items: AcExToolbarItemsInput, layoutSwitcher?: AcExToolbarItem): void;
    /** Returns the viewer toolbar edge placement. */
    getToolbarPlacement(): AcExToolbarPlacement;
    /**
     * Moves the viewer toolbar to another host edge.
     *
     * @param placement - Target edge placement.
     * @returns `true` when applied; `false` when the toolbar is unavailable.
     */
    setToolbarPlacement(placement: AcExToolbarPlacement): boolean;
    /** Whether the viewer toolbar is visible. */
    isToolbarVisible(): boolean;
    /**
     * Shows or hides the viewer toolbar.
     *
     * @param visible - Target visibility.
     * @returns `true` when applied; `false` when the toolbar is unavailable.
     */
    setToolbarVisible(visible: boolean): boolean;
    /** Whether the viewer toolbar is collapsed to its toggle button. */
    isToolbarCollapsed(): boolean;
    /**
     * Collapses or expands the viewer toolbar when {@link toolbar.collapsible} is enabled.
     *
     * @param collapsed - Target collapsed state.
     * @returns `true` when applied; `false` when the toolbar is unavailable or not collapsible.
     */
    setToolbarCollapsed(collapsed: boolean): boolean;
    /** Returns the viewer toolbar inset from the canvas edge in px. */
    getToolbarEdgeOffset(): number;
    /**
     * Sets the viewer toolbar inset from the canvas edge.
     *
     * @param offset - Distance in px (clamped to >= 0).
     * @returns `true` when applied; `false` when the toolbar is unavailable.
     */
    setToolbarEdgeOffset(offset: number): boolean;
    /**
     * Creates UI components, registers commands, and starts theme sync.
     *
     * @param _context - Application context (unused).
     * @param commandManager - Command stack used to register `layer`.
     */
    onLoad(_context: AcApContext, commandManager: AcEdCommandStack): void;
    /** Resolves the canvas element that receives the floating toolbar. */
    private getToolbarMountEl;
    /**
     * Moves the toolbar from a host fallback to the canvas container once available.
     */
    private tryUpgradeToolbarMountTarget;
    /** Context passed when resolving default toolbar presets. */
    private getToolbarContext;
    /** Resolves raw toolbar input into concrete toolbar items. */
    private resolveBaseToolbarItems;
    /** Applies {@link baseToolbarItems} to the toolbar. */
    private renderToolbarItems;
    /** Mounts or tears down layer UI when the layer toolbar button is added or removed. */
    private syncLayerToolbarItem;
    /** Removes the `layer` command when the layer toolbar button is removed at runtime. */
    private unregisterLayerCommand;
    /** Registers the `layer` command when a layer button appears at runtime. */
    private ensureLayerCommandRegistered;
    /** Registers the `layer` command with dock preparation wired in. */
    private registerLayerCommand;
    /** Creates the `layer` command that prepares the dock panel before opening layers. */
    private createLayerCommand;
    /** Ensures the dock panel and layers tab exist for the `layer` command. */
    private prepareLayerDockForCommand;
    /** Ensures the dock panel exists, layers tab is mounted, and mount target is current. */
    private ensureDockReady;
    /** Ensures the dock panel exists, is mounted on the current target, and has layer tabs when applicable. */
    private prepareDockPanel;
    /** Ensures the dock panel container exists. */
    private ensureDockPanel;
    /** Resolves the dock mount element (lazy; canvas parent may appear after load). */
    private getDockMountEl;
    /**
     * Moves the dock panel from a host fallback to the canvas parent once available.
     */
    private tryUpgradeDockMountTarget;
    /** Rebinds the layer dock controller after the dock panel moves. */
    private refreshLayerDockController;
    /** Mounts the layer list in the dock panel layers tab. */
    private mountLayerDockUi;
    /** Tears down active layer UI without removing the dock shell. */
    private teardownLayerUi;
    /** Updates toolbar placement. */
    private applyToolbarPlacement;
    /**
     * Tears down UI, unregisters commands, and removes injected styles if unused.
     *
     * @param _context - Application context (unused).
     * @param commandManager - Command stack used to remove registered commands.
     */
    onUnload(_context: AcApContext, commandManager: AcEdCommandStack): void;
    /** Toggles {@link AcApI18n.currentLocale} between English and Chinese. */
    private toggleLocale;
}
/**
 * Factory for {@link AcApSimpleUiPlugin}.
 *
 * @param options - Plugin configuration.
 * @returns A new plugin instance ready for {@link AcApPluginManager.loadPlugin}.
 */
export declare function createSimpleUiPlugin(options?: AcExSimpleUiPluginOptions): AcApSimpleUiPlugin;
//# sourceMappingURL=createSimpleUiPlugin.d.ts.map