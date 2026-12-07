# Essays with a reference PDF

Enable a reference PDF on an essay and upload an unencrypted PDF, up to 25 MB and 100 pages. The PDF belongs to the test; copying the test remaps it along with images. Published deliveries retain access to their original snapshot.

![Essay reference layout](../assets/essay-reference.svg)

Students see the reference beside their essay. Drag the divider or focus it and use arrow keys to adjust the ratio. Page and zoom controls affect only the reference; the essay remains editable and autosaves normally. Narrow screens stack the panels. Page, zoom and divider position persist in the browser session when storage is available.

The primary viewer renders PDF pages into a canvas with local PDF.js assets. It does not expose PDF JavaScript, forms, annotations, embedded files or external navigation. Text extraction is available for reading support. If the embedded renderer cannot run on an older WebView, the media worker generates authenticated JPEG pages and extracted text. Preview generation may take time; keep `process_media --loop` running.

Only authorized teachers or the bound student session can fetch a reference. Paused or expired attempts cannot fetch new reference pages. Teacher review uses the same split reference; reports include a first-page preview when generated plus a protected link. A reference PDF is instructional material, not a student file-upload response.
