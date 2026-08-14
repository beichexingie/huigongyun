import { AcEdOpenMode } from '@mlightcad/cad-simple-viewer';
import type { AcExDefaultToolbarContext, AcExSimpleUiPluginOptions, AcExToolbarItem } from './types';
/**
 * Builds a lookup map of built-in toolbar items keyed by id (includes nested submenu entries).
 *
 * @param context - Context for theme/locale toggle presets.
 */
export declare function createDefaultToolbarPresetMap(context?: AcExDefaultToolbarContext): Map<string, AcExToolbarItem>;
/**
 * Inserts toolbar items at the configured position relative to a root item id.
 *
 * @param items - Base toolbar items.
 * @param toInsert - Items to insert from `appendItems`.
 * @param position - Optional anchor id (`after` or `before`); omitted means end.
 * @returns New item array with `toInsert` merged in.
 */
export declare function insertToolbarItemsAt(items: AcExToolbarItem[], toInsert: AcExToolbarItem[], position?: {
    after?: string;
    before?: string;
}): AcExToolbarItem[];
/**
 * Resolves the final toolbar item list from plugin options.
 *
 * Uses the default set when `items` is `'default'` or omitted, then merges
 * `appendItems` when present. Use `appendItemsAfter` or `appendItemsBefore` to
 * control insertion; otherwise items are appended at the end. When both anchor
 * options are set, `appendItemsBefore` takes precedence. Preset references
 * in custom lists are expanded from the built-in item map.
 *
 * @param options - Toolbar subsection of plugin options.
 * @param context - Context for default theme/locale toggle items.
 * @returns Resolved toolbar items ready for {@link AcExToolbar}.
 */
export declare function resolveToolbarItems(options: AcExSimpleUiPluginOptions['toolbar'], context?: AcExDefaultToolbarContext): AcExToolbarItem[];
/**
 * Returns whether a toolbar item should be shown for the given document open mode.
 *
 * @param item - Toolbar item to test.
 * @param openMode - Current document open mode.
 */
export declare function isToolbarItemVisible(item: AcExToolbarItem, openMode: AcEdOpenMode): boolean;
/**
 * Merges toggle branch fields into a toolbar item for rendering.
 *
 * @param item - Item that may define a `toggle` configuration.
 * @returns Item with effective label, icon, command, and action from the active branch.
 */
export declare function resolveEffectiveToolbarItem(item: AcExToolbarItem): AcExToolbarItem;
/**
 * Resolves the active submenu child for a parent toolbar item.
 *
 * @param item - Parent item with `children`.
 * @param activeChildId - Runtime-selected child id, if any.
 */
export declare function resolveSelectedChildItem(item: AcExToolbarItem, activeChildId?: string): AcExToolbarItem | undefined;
/**
 * Applies parent-button display fields for submenu parents.
 *
 * When {@link AcExToolbarItem.childIcon} is `'selected'`, the parent icon is
 * taken from the active submenu child while the parent label is unchanged.
 *
 * @param item - Parent toolbar item (may include `children`).
 * @param activeChildId - Runtime-selected child id, if any.
 */
export declare function resolveParentToolbarDisplay(item: AcExToolbarItem, activeChildId?: string): AcExToolbarItem;
/**
 * Determines whether a toolbar item needs an open document to be enabled.
 *
 * @param item - Toolbar item to inspect.
 * @returns `requiresDocument` when set, otherwise `true` when `command` is set.
 */
export declare function itemRequiresDocument(item: AcExToolbarItem): boolean;
/**
 * Evaluates the disabled state of a toolbar item.
 *
 * @param item - Toolbar item with optional static or dynamic `disabled`.
 */
export declare function isToolbarItemDisabled(item: AcExToolbarItem): boolean;
/**
 * Filters toolbar items (and nested children) by open mode visibility.
 *
 * Parent items with only hidden children are removed unless they have their
 * own command, action, or toggle.
 *
 * @param items - Root toolbar items.
 * @param openMode - Current document open mode.
 */
export declare function filterVisibleToolbarItems(items: AcExToolbarItem[], openMode: AcEdOpenMode): AcExToolbarItem[];
//# sourceMappingURL=resolveToolbarItems.d.ts.map