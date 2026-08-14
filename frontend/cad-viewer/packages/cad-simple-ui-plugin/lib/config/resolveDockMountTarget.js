import { AcApDocManager } from '@mlightcad/cad-simple-viewer';
/**
 * Resolves the DOM element that receives the dock panel and flex shrink layout.
 *
 * Prefers an explicit `mountTarget`, otherwise the viewer canvas container's parent
 * when it lies inside `host`. This keeps sibling UI (such as a demo header toolbar)
 * outside the dock flex layout.
 *
 * @param host - Plugin host element (toolbar and theme root).
 * @param mountTarget - Optional explicit dock mount element.
 */
export function resolveDockMountTarget(host, mountTarget) {
    var _a;
    if (mountTarget) {
        return mountTarget;
    }
    var canvasContainer = (_a = AcApDocManager.instance.curView) === null || _a === void 0 ? void 0 : _a.container;
    var canvasParent = canvasContainer === null || canvasContainer === void 0 ? void 0 : canvasContainer.parentElement;
    if (canvasParent && (canvasParent === host || host.contains(canvasParent))) {
        return canvasParent;
    }
    return host;
}
//# sourceMappingURL=resolveDockMountTarget.js.map