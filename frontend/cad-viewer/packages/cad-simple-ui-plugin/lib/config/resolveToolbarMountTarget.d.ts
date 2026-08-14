/**
 * Resolves the DOM element that receives the floating viewer toolbar.
 *
 * Prefers the active view canvas container when it lies inside `host`, so the
 * toolbar is positioned relative to the drawing area rather than outer chrome.
 *
 * @param host - Plugin host element (theme root and outer layout).
 * @param mountTarget - Optional explicit toolbar mount element.
 */
export declare function resolveToolbarMountTarget(host: HTMLElement, mountTarget?: HTMLElement): HTMLElement;
//# sourceMappingURL=resolveToolbarMountTarget.d.ts.map