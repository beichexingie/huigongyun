import type { AcApPluginManager } from '@mlightcad/cad-simple-viewer';
import type { AcExSimpleUiPluginOptions } from './config/types';
/**
 * Loads the simple UI plugin on the given plugin manager.
 *
 * Import from `@mlightcad/cad-simple-ui-plugin/register` so the main plugin
 * bundle is not pulled into the application entry chunk.
 *
 * @param pluginManager - Target plugin manager instance.
 * @param options - Passed through to {@link createSimpleUiPlugin}.
 */
export declare function registerSimpleUiPlugin(pluginManager: AcApPluginManager, options?: AcExSimpleUiPluginOptions): Promise<void>;
//# sourceMappingURL=register.d.ts.map