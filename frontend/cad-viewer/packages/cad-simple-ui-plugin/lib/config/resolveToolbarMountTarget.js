import { AcApDocManager } from '@mlightcad/cad-simple-viewer';
/**
 * Resolves the DOM element that receives the floating viewer toolbar.
 *
 * Prefers the active view canvas container when it lies inside `host`, so the
 * toolbar is positioned relative to the drawing area rather than outer chrome.
 *
 * @param host - Plugin host element (theme root and outer layout).
 * @param mountTarget - Optional explicit toolbar mount element.
 */
export function resolveToolbarMountTarget(host, mountTarget) {
    var _a;
    if (mountTarget) {
        return mountTarget;
    }
    var canvasContainer = (_a = AcApDocManager.instance.curView) === null || _a === void 0 ? void 0 : _a.container;
    if (canvasContainer &&
        (canvasContainer === host || host.contains(canvasContainer))) {
        return canvasContainer;
    }
    return host;
}
//# sourceMappingURL=resolveToolbarMountTarget.js.map