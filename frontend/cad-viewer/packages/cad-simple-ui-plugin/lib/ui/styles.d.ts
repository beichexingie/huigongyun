/**
 * Injects shared plugin UI styles into `document.head` once.
 *
 * Safe to call from multiple components; subsequent calls are no-ops.
 */
export declare function ensureUiStyles(): void;
/**
 * Removes injected UI styles when no toolbar or layer manager remains in the DOM.
 */
export declare function removeUiStylesIfUnused(): void;
//# sourceMappingURL=styles.d.ts.map