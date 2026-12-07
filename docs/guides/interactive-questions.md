# Passages, tables and interactive answers

## Paragraph blanks

Insert a blank in the passage to create a unique placeholder such as `{{blank1}}`. Each configured label must occur exactly once. Choose one response mode for the question:

- **Text:** define accepted variants for each blank and optional case sensitivity. Whitespace is normalized by marking.
- **Dropdown:** define rich choices and a correct choice for each blank.
- **Word bank:** define shared entries, including distractors, then a correct entry for each blank. Allow reuse only when an entry may fill several blanks.

Students can drag a bank entry into a blank or select an entry then select its destination. They can clear a blank to return an entry to the bank. Unfilled blanks count as partial work.

![Configure paragraph blanks](../assets/screens/cloze.webp)

## Dropdown and ordered list

Dropdowns may collect one or several selections. Set minimum and maximum counts consistently with the correct set. Use arrows/Home/End to navigate the open list, Enter/Space to select and Escape to close. Pictures and formatted labels remain visible.

For ordering, author the intended order, choose whether to shuffle the starting view, then use **Use the displayed order as correct** after edits. Students can drag a handle or use move-up/down buttons. Merely seeing a starting order does not count as an answer until the student uses it or changes it.

![Matching connections in the student view](../assets/screens/matching.webp)

## Matching and classification

Matching draws straight connectors that snap to options. **One to one** permits one partner on either side. **Many to one** permits several left items to share a right item. **Many to many** permits several connections from each item. Author every required left-side match. Students can drag between endpoints or click/keyboard-select two endpoints; the pair list also allows removal.

Classification supports one category or multiple categories per item. Students can drag an item, or select it and choose a category. The unassigned area and clear/reset controls make incomplete work apparent. Define every item's correct category set for automatic marking.

## Hotspot and hot text

Upload a hotspot image and describe it. Draw private accepted regions or use **Define a region with coordinates**: percentage x,y pairs describe opposite corners or polygon vertices. Set enough markers for every required region. Students place markers, use keyboard arrows/Enter on the image, and undo or clear. Coordinates remain normalized when the image is resized. Private correct regions never appear in the live student definition.

For hot text, enter a passage, then generate individual word choices or select a phrase in the passage editor and group it into one choice. Select the correct spans and a maximum selection count. Editing passage text resets its spans and answer key. Working-tool highlights do not count as hot-text answers.

## Likert and fill-in tables

Likert tables have rich statement rows and scale columns. N/A is optional. They default to ungraded; automatic mode requires a key for every row. Removing a scale label or disabling N/A clears affected keys.

Fill-in tables support fixed rich content and editable text, decimal-number or dropdown cells. Set accepted variants/tolerances/choices per editable cell. Changing a cell's kind clears its previous key. Removing rows/columns removes their cells and keys. Tables are bounded to 500 cells; large tables scroll horizontally on narrow screens.

## Drawing and slider

Drawing questions support a fixed image background, lined/square grids, configurable aspect ratio, pen/highlighter/line/rectangle/ellipse, colors and widths, eraser, undo/redo and zoom. Erasing removes a touched stroke. Keyboard users can focus the canvas, move with arrows (Shift for larger steps), press Enter to start/finish a stroke, and Escape to cancel. Clear asks for confirmation. Drawings are teacher marked; describe the expected work in the private rubric. Responses are bounded to 1,000 strokes and 50,000 points.

A slider may use continuous movement (`any`) or a positive fixed step. Add rich labels at values and choose whether to show the numerical value. An untouched slider is unanswered, even if its initial thumb is visible. Opinion items default to ungraded. Automatic mode accepts an interval or a value with tolerance; a real zero is a valid answer.
