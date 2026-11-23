# Create static parts from a UI mockup

## Mockup and display bounds

Draw the mockup at its intended screen size. Identify fixed artwork such as panel borders, button backgrounds, and empty gauges. Overlay the titles, prices, quantities, icons, and fill levels that will change. Reserve space for the longest text and largest icon. For a mockup request, deliver this layout and its layer breakdown. For implementation assets, also extract the fixed artwork and each independently replaceable icon.

For each part, record the source file and version, **source crop**, and **output bounds**. Measure the source crop as `(x, y, width, height)` from the mockup’s top left. Record the output PNG dimensions or, for an atlas, the sheet name and part rectangle in the same coordinate system. Record the **in-game display size** separately. Include the artwork’s position within the output cell and its transparent margins so the next revision can use the same placement.

## Extraction and repair

- Mask icons and ornaments with fully visible outlines and extract them onto transparent backgrounds. Check semitransparent edge pixels and details close to the cell boundary, such as speech-bubble tails.
- Where cards or text obscure a border, reconnect the outline using the visible corners and line weight. Remove baked-in lettering, numbers, and pictures from the panel and rebuild the empty background with neighboring colors and texture. Align empty and filled gauge artwork so the layers can be superimposed.
- Use the **visible silhouette’s aspect ratio** when drawing frames and nameplates. Scale extracted art uniformly into the output bounds and preserve the transparent margins needed for alignment. When trimming excess space, update the placement offset by the amount removed. For variable-width panels, keep corners and end ornaments fixed and mark the stretchable interior.

## Reassembly review

Load the recorded output regions and place them at their in-game display sizes. Use the game font to try short and long names and values with different digit counts. Swap in real icons and overlay the empty and full gauges. Compare the mockup and reassembled screen side by side at 1:1. Check corner proportions, border continuity, traces of old text, icon clipping, text contrast, and padding. Confirm readability on a small supported screen, then store the transparent PNGs or atlas, the region table, and a layout capture in the production project.
