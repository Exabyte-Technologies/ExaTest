# Question types and marking definitions

ExaTest has **22 question types**. Published deliveries keep an immutable snapshot: editing a draft does not change an exam already delivered. Correct keys, hotspot regions and private rubrics are withheld from students until results are released.

![Choose a question format](../assets/question-formats.svg)

| Type | Student response | Teacher configuration | Default marking |
| --- | --- | --- | --- |
| Multiple choice (`mcq`) | Choose one option | Options and one correct answer | Automatic |
| Multiple select (`multiple_select`) | Choose several options | Complete correct set | Automatic exact set |
| True or false (`true_false`) | Choose one of two options | Correct value; labels stay fixed | Automatic |
| Text answers (`blank`) | Type a word or phrase | Accepted variants and case sensitivity | Automatic |
| Short answer (`short`) | Brief plain text | Points and private rubric | Teacher marked |
| Essay (`essay`) | Rich text | Rubric and optional PDF reference | Teacher marked |
| Numerical (`numerical`) | Enter a number | Decimal answer and tolerance | Automatic |
| Paragraph blanks (`cloze`) | Complete `{{blank1}}` placeholders | Typed text, dropdowns or word bank | Automatic |
| Dropdown (`dropdown`) | Choose from a rich dropdown | Single or multiple; minimum/maximum selections | Automatic |
| Ordered list (`ordering`) | Arrange items | Correct order; optional starting shuffle | Automatic |
| Hotspot (`hotspot`) | Place markers on an image | Private rectangles, ellipses or polygons; marker limit | Automatic |
| Matching (`matching`) | Connect two columns | One-to-one, many-to-one or many-to-many | Automatic |
| File upload (`file_upload`) | Attach files | Allowed extensions, count and size | Teacher marked |
| Likert table (`likert`) | Choose a scale value for each statement | Rich statements/scale labels; optional N/A | Ungraded |
| Fill-in table (`table`) | Complete editable cells | Fixed, text, number and dropdown cells | Automatic |
| Classification (`classification`) | Place items in categories | Single or multiple categories per item | Automatic |
| Hot text (`hot_text`) | Select words or phrases | Stable selectable spans and correct set | Automatic |
| Canvas drawing (`drawing`) | Draw over a canvas | Background, grid and canvas dimensions | Teacher marked |
| Coding IDE (`coding`) | Edit and run source | Installed language/version, starter code and stdin | Teacher marked |
| Audio recording (`audio`) | Record and review audio | Duration/size; optional existing-file fallback | Teacher marked |
| Video recording (`video`) | Record and review video | Duration/size; optional existing-file fallback | Teacher marked |
| Slider (`slider`) | Move a marker on a range | Bounds, step/continuous, rich labels | Ungraded |

The former **Fill in the blank** type is now named **Text answers**. Its internal `blank` identifier and existing saved answers stay compatible. Use **Paragraph blanks** for blanks inside a passage. Student-information dropdowns on an entry form are separate from question dropdowns.

## Build, preview and publish

1. Add a question and choose its type. The picker groups text, choice, arrangement, media and scale questions.
2. Write the prompt, choose marking mode and points, and fill in the type-specific definition.
3. Set every required answer key when automatic marking is selected. Preview keyboard and touch alternatives as well as the pointer interaction.
4. Save the draft, then publish a delivery. Publishing validates stable IDs, keys, owned images/PDFs and pinned coding runtimes. A missing runtime prevents publishing a coding question.

Deleting options or changing a table cell's kind clears affected keys. Recheck keys after structural edits. Reordering uses stable IDs, so labels and answers do not depend on display positions. Ordering/matching starting shuffles are repeatable within an attempt.

## Rich text and pictures in options

Option-bearing content supports rich text and pictures: choices, matching columns, categories, table headers/cells, scale labels, bank entries and slider labels. Press the **formatting** icon to reveal the toolbar. Press the **image** icon to the right of that option to select a picture; add a useful description. Typing or formatting does not open an image picker. Images are sanitized by the existing image-upload service and access-checked against the test or published snapshot.

Essays support bold, italic, underline, strike-through, headings, lists, indentation, alignment, quotations, undo/redo and word/character counts. Rich documents save alongside plain text. The essay limit is 50,000 text characters; arbitrary HTML, scripts, links and embeds are not accepted.

## Marking modes and partial credit

**Automatic** compares the typed response with the private key. Exact marking is the default. **Teacher marked** leaves work provisional until a grader awards points. **Ungraded / survey** sets points to zero and excludes the item from mark totals and percentages while retaining completion and responses. Likert and slider default to ungraded; choose another mode deliberately for a scored item.

Optional component partial credit is available on new objective types. Correct selections, blank/cell values, positions, pairs, category assignments or regions contribute credit. Extra incorrect selections/pairs/category assignments subtract credit; scores are clamped between zero and the question's points. An overlapping hotspot marker can satisfy only one region, and each region can earn credit once. Sliders use an accepted interval or value/tolerance; numerical table cells use decimal values and tolerances. Preview and try representative incorrect answers before delivery.

Highlights, notes, flags and eliminated choices are working tools, separate from submitted answers. Rich option text is available as an annotation target. See [grading and review](review.md) for read-only student layouts, all-choice views, feedback and teacher markings.

## Detailed guides

- [Passages, tables and interactive answers](interactive-questions.md)
- [Essays with a reference PDF](essay-reference.md)
- [Files, audio, video and recovery](media-questions.md)
- [Coding questions and isolated execution](coding-questions.md)
