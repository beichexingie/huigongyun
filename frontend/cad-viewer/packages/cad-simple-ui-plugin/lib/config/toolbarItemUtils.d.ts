import type { AcExToolbarItem, AcExToolbarItemConfig, AcExToolbarPresetRef, AcExToolbarSeparator } from './types';
/** Returns whether a toolbar config entry is a visual separator. */
export declare function isToolbarSeparatorItem(item: AcExToolbarItemConfig): item is AcExToolbarSeparator;
/** Returns whether a toolbar config entry references a built-in preset button. */
export declare function isToolbarPresetRef(item: AcExToolbarItemConfig): item is AcExToolbarPresetRef;
/**
 * Creates a toolbar separator entry.
 *
 * @param id - Optional stable id for debugging.
 */
export declare function createToolbarSeparator(id?: string): AcExToolbarSeparator;
/**
 * References a built-in toolbar button by id when composing a custom layout.
 *
 * @param preset - Preset id such as `'pan'` or `'measure'`.
 */
export declare function toolbarPreset(preset: string): AcExToolbarPresetRef;
/** Returns whether a resolved toolbar item list includes the given button id. */
export declare function toolbarItemsIncludeItem(items: AcExToolbarItem[], itemId: string): boolean;
/** Registers button items (and nested children) in a preset lookup map. */
export declare function indexToolbarItems(items: AcExToolbarItem[], map: Map<string, AcExToolbarItem>): void;
/**
 * Resolves preset references and nested children in a toolbar config list.
 *
 * @param items - Raw toolbar configuration entries.
 * @param presets - Built-in items keyed by id.
 */
export declare function expandToolbarItemConfigs(items: AcExToolbarItemConfig[], presets: Map<string, AcExToolbarItem>): AcExToolbarItem[];
//# sourceMappingURL=toolbarItemUtils.d.ts.map