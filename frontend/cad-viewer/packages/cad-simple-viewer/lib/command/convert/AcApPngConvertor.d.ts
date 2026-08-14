import { AcGeBox2d } from '@mlightcad/data-model';
/**
 * Utility class for converting CAD drawings to PNG format.
 *
 * Offscreen export temporarily adjusts the camera only. It does not resize
 * the layout view or touch OrbitControls so the interactive view stays intact.
 */
export declare class AcApPngConvertor {
    /**
     * Converts the current CAD drawing to PNG format and initiates download.
     *
     * @param bounds - Optional world coordinate bounding box to export.
     * @param longSide - Optional maximum dimension (width or height) in pixels.
     */
    convert(bounds?: AcGeBox2d, longSide?: number): void;
    /**
     * Renders the current drawing or a world-coordinate region into a PNG data URL.
     *
     * @param bounds - Optional world coordinate bounding box to export.
     * @param longSide - Optional maximum dimension (width or height) in pixels.
     * @returns PNG data URL, or `undefined` when the active view is unavailable.
     */
    toDataURL(bounds?: AcGeBox2d, longSide?: number): string | undefined;
    private resolveOutputSize;
    /**
     * Computes render size using source aspect so final target can be center-cropped.
     */
    private resolveRenderSizeForCenterCrop;
    /**
     * Center-crops an RGBA pixel buffer from source to destination size.
     */
    private cropPixelsCentered;
    /**
     * Returns the world-space aspect ratio of bounds.
     */
    private getBoundsAspect;
    /**
     * Flips pixel data vertically to correct WebGL's upside-down rendering.
     *
     * WebGL renders images upside down (origin at bottom-left), so the pixel
     * data needs to be flipped to display correctly in standard image viewers.
     *
     * @param pixels - The raw pixel data from WebGL render target
     * @param width - Width of the image in pixels
     * @param height - Height of the image in pixels
     * @returns The vertically flipped pixel data
     * @private
     */
    private flipPixelsVertically;
    /**
     * Creates a canvas element from pixel data.
     *
     * @param pixels - The vertically flipped pixel data
     * @param width - Width of the image in pixels
     * @param height - Height of the image in pixels
     * @returns A canvas element containing the image
     * @private
     */
    private createCanvasFromPixels;
    /**
     * Triggers download of a PNG data URL.
     *
     * This method:
     * - Uses the drawing file name as the download file name
     * - Creates and triggers a download link
     *
     * @param dataURL - PNG data URL to download
     * @private
     */
    private createFileAndDownloadIt;
}
//# sourceMappingURL=AcApPngConvertor.d.ts.map