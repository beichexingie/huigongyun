import type { AcExToolbarItem } from '../config/types';
import type { AcExI18n } from '../i18n';
/**
 * Fixed-position dropdown menu for toolbar submenu items.
 *
 * Closes on outside click and positions itself near the anchor button.
 */
export declare class AcExDropdownMenu {
    private i18n;
    private themeHost;
    /** Menu root element appended to the theme host. */
    private root;
    /** Handler invoked when a menu item is chosen. */
    private onSelect?;
    /** Handler invoked when the menu is closed. */
    private onClose?;
    /** Closes the menu when the user clicks outside. */
    private handleDocumentClick;
    /**
     * @param i18n - i18n helper for item labels.
     * @param items - Submenu items to render.
     * @param anchor - Toolbar button used for positioning.
     * @param themeHost - Theme host so `--ml-ui-*` CSS variables are inherited.
     */
    constructor(i18n: AcExI18n, items: AcExToolbarItem[], anchor: HTMLElement, themeHost: HTMLElement);
    /**
     * Sets the callback invoked when a menu item is selected.
     *
     * @param handler - Selection handler.
     */
    setOnSelect(handler: (item: AcExToolbarItem) => void): void;
    /**
     * Sets the callback invoked when the menu closes.
     *
     * @param handler - Close handler.
     */
    setOnClose(handler: () => void): void;
    /** Detaches the menu and removes the document click listener. */
    close(): void;
    /**
     * Positions the menu below the anchor, flipping above when near the viewport edge.
     *
     * @param anchor - Reference button bounding box.
     */
    private positionNear;
}
//# sourceMappingURL=AcExDropdownMenu.d.ts.map