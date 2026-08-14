import type { AcExToolbarItem, AcExToolbarPlacement } from '../config/types';
import type { AcExI18n } from '../i18n';
/** Constructor options for {@link AcExToolbar}. */
export interface AcExToolbarOptions {
    /** Viewer canvas element that receives the toolbar root node. */
    host: HTMLElement;
    /** Theme host for dropdown menus; defaults to {@link host}. */
    themeHost?: HTMLElement;
    /** Edge placement of the toolbar. */
    placement: AcExToolbarPlacement;
    /** Toolbar item definitions to render. */
    items: AcExToolbarItem[];
    /** i18n helper for button labels and tooltips. */
    i18n: AcExI18n;
    /** Invoked when a leaf item with a `command` is activated. */
    onCommand: (command: string) => void;
    /** When true, append a collapse/expand toggle at the end of the toolbar. */
    collapsible?: boolean;
    /** Initial collapsed state when {@link collapsible} is true. */
    defaultCollapsed?: boolean;
    /** Invoked when the toolbar is collapsed (e.g. close the dock panel). */
    onCollapse?: () => void;
    /** Distance from the canvas edge in px. @default 8 */
    edgeOffset?: number;
}
/**
 * Plain-DOM floating toolbar with dropdown submenus and toggle buttons.
 *
 * Disables command buttons while a document is loading and filters items by
 * document open mode.
 */
export declare class AcExToolbar {
    private options;
    /** Canvas element receiving the toolbar root node. */
    private mountHost;
    /** Host element used for themed dropdown menus. */
    private themeHost;
    /** Root toolbar container appended to the mount host. */
    private root;
    /** Currently open submenu, if any. */
    private openDropdown?;
    /** Whether the toolbar is globally disabled during document open. */
    private isDisabled;
    /** Current document open mode used for item visibility. */
    private openMode;
    /** Whether an active document is loaded. */
    private hasDocument;
    /** Item list last passed to {@link updateItems} or the constructor. */
    private items;
    /** Runtime submenu selection for parents with {@link AcExToolbarItem.childIcon} `'selected'`. */
    private selectedChildByParent;
    /** Whether the toolbar is collapsed to show only the toggle button. */
    private collapsed;
    /** Whether the toolbar root is shown. */
    private visible;
    /** Inset from the canvas edge in px. */
    private edgeOffset;
    /** Keeps the toolbar inside the canvas when the host is resized. */
    private resizeObserver?;
    private layoutFrame?;
    /** Re-renders buttons when a document becomes active. */
    private handleDocumentActivated;
    /** Disables the toolbar while a document is opening. */
    private handleDocumentToBeOpened;
    /**
     * @param options - Host, placement, items, i18n, and command callback.
     */
    constructor(options: AcExToolbarOptions);
    /**
     * Replaces the toolbar item list and re-renders buttons.
     *
     * @param items - New toolbar items.
     */
    updateItems(items: AcExToolbarItem[]): void;
    /** Refreshes open mode and re-renders (e.g. after locale or theme change). */
    refresh(): void;
    /**
     * Moves the toolbar to another host edge and updates orientation classes.
     *
     * @param placement - Target edge placement.
     */
    setPlacement(placement: AcExToolbarPlacement): void;
    /** Current inset from the canvas edge in px. */
    getEdgeOffset(): number;
    /**
     * Sets the inset from the canvas edge and reclamps toolbar position.
     *
     * @param offset - Distance in px (clamped to >= 0).
     */
    setEdgeOffset(offset: number): void;
    /**
     * Moves the toolbar to another canvas mount element.
     *
     * @param newHost - New canvas container.
     */
    reparentTo(newHost: HTMLElement): void;
    /**
     * Sets the active submenu child for a parent button.
     *
     * @param parentId - Parent toolbar item id.
     * @param childId - Selected child item id.
     */
    setSelectedChild(parentId: string, childId: string): void;
    /** Current toolbar edge placement. */
    get placement(): AcExToolbarPlacement;
    /** Whether the toolbar is collapsed to the toggle button only. */
    get isCollapsed(): boolean;
    /** Whether the toolbar root is visible. */
    get isVisible(): boolean;
    /**
     * Shows or hides the entire toolbar.
     *
     * @param visible - Target visibility.
     */
    setVisible(visible: boolean): void;
    /**
     * Returns the layer toolbar button, expanding a collapsed toolbar first.
     */
    getLayerButtonAnchor(): HTMLElement | undefined;
    /**
     * Sets collapsed state without toggling.
     *
     * @param collapsed - Target collapsed state.
     */
    setCollapsed(collapsed: boolean): void;
    /** Removes listeners, closes dropdowns, and detaches the toolbar DOM. */
    destroy(): void;
    /**
     * Returns the CSS orientation class suffix for the current placement.
     *
     * @returns `'vertical'` for left/right, `'horizontal'` for top/bottom.
     */
    private getOrientationClass;
    /** Applies placement, collapsed, and disabled classes on the root element. */
    private syncRootClasses;
    /** Toggles collapsed state when {@link AcExToolbarOptions.collapsible} is enabled. */
    private toggleCollapsed;
    /**
     * Chevron for the collapse toggle: vertical placements use up/down;
     * horizontal placements (top/bottom) use left/right.
     */
    private getCollapseToggleIcon;
    /** Updates collapse toggle icon and labels after locale or state changes. */
    private syncCollapseToggleButton;
    /** Appends separator and collapse toggle when collapsible mode is enabled. */
    private appendCollapseToggle;
    /** Rebuilds all toolbar buttons from {@link items}. */
    private renderButtons;
    private ensureMountHostLayout;
    private setupResizeObserver;
    private scheduleSyncPosition;
    /** Positions the toolbar inside the canvas, clamped to the current host bounds. */
    private syncPosition;
    /** Seeds submenu selection from {@link AcExToolbarItem.selectedChildId}. */
    private seedSelectedChildren;
}
//# sourceMappingURL=AcExToolbar.d.ts.map