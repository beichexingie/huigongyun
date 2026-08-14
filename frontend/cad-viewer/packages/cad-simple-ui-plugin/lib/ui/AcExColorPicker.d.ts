import { AcCmColor } from '@mlightcad/data-model';
import type { AcExI18n } from '../i18n';
/**
 * Modal ACI color picker dialog for layer color selection.
 *
 * Presents standard AutoCAD Color Index palettes plus numeric or hex input.
 */
export declare class AcExColorPicker {
    private i18n;
    /** Full-screen backdrop containing the dialog. */
    private backdrop;
    /** Currently selected ACI index, if any. */
    private selectedIndex;
    /** Promise resolver set by {@link open}. */
    private resolve?;
    /** Preview swatch element. */
    private previewBox;
    /** Color index label element. */
    private indexLabel;
    /** RGB label element. */
    private rgbLabel;
    /** Manual color index input. */
    private input;
    /**
     * Builds the dialog DOM and appends it to the theme host.
     *
     * @param i18n - i18n helper for dialog labels.
     * @param themeHost - Viewer host so `--ml-ui-*` CSS variables are inherited.
     * @param initialColor - Optional initial selection.
     */
    constructor(i18n: AcExI18n, themeHost: HTMLElement, initialColor?: AcCmColor);
    /**
     * Returns a promise resolved when the user confirms or cancels the dialog.
     *
     * @returns Selected color, or `null` on cancel or backdrop click.
     */
    open(): Promise<AcCmColor | null>;
    /**
     * Removes the dialog and resolves the {@link open} promise.
     *
     * @param color - Selected color, or `null` when dismissed.
     */
    private finish;
    /**
     * Selects an ACI index and refreshes the UI.
     *
     * @param index - ACI color index (0, 1–255, or 256).
     */
    private selectIndex;
    /**
     * Applies manual color input from the text field.
     */
    private applyInput;
    /**
     * Updates index, RGB, and preview display for the current selection.
     */
    private updateInfo;
    /**
     * Builds a grid of clickable ACI swatches.
     *
     * @param indices - ACI color indices to include.
     * @param className - CSS class for the palette container.
     */
    private createPalette;
    /**
     * Returns the CSS color for an ACI index.
     *
     * @param index - ACI color index (1–255).
     */
    private rgb;
    /**
     * Extracts an ACI index from an initial color, when applicable.
     *
     * @param color - Optional initial color.
     */
    private toColorIndex;
    /**
     * Parses manual color input as an ACI index or convertible color string.
     *
     * @param value - User input (0–256, BYLAYER, BYBLOCK, or a color string).
     */
    private parseInput;
    /**
     * Builds the confirmed {@link AcCmColor} from the current selection.
     */
    private toSelectedColor;
}
//# sourceMappingURL=AcExColorPicker.d.ts.map