import type { AcExSimpleUiPluginOptions } from './types';
/** Resolved plugin options with explicit defaults for nested sections. */
export type AcExNormalizedPluginOptions = Required<Omit<AcExSimpleUiPluginOptions, 'host' | 'locale'>> & {
    host?: HTMLElement;
    shouldCreateDockPanel: boolean;
};
/**
 * Fills in default option values and derived flags for plugin initialization.
 *
 * @param options - Raw plugin options from the caller.
 */
export declare function normalizePluginOptions(options?: AcExSimpleUiPluginOptions): AcExNormalizedPluginOptions;
//# sourceMappingURL=normalizePluginOptions.d.ts.map