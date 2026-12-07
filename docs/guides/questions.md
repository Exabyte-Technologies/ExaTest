# Question types and marking definitions

ExaTest currently supports the following seven question types. Every question needs a prompt and positive points. Correct definitions, tolerances and rubrics are hidden from students during an unreleased test.

| Type | Student response | Teacher definition | Marking |
| --- | --- | --- | --- |
| Multiple choice (`mcq`) | One option | Correct option | Automatic |
| Multiple select (`multiple_select`) | All chosen options | Correct set of options | Automatic exact-set comparison |
| True or false (`true_false`) | One of two options | Correct option | Automatic |
| Fill in the blank (`blank`) | Text | Accepted strings and optional case sensitivity | Automatic accepted-answer matching |
| Short answer (`short`) | Brief text | Points and optional rubric | Manual |
| Essay (`essay`) | Rich text | Points and optional rubric | Manual |
| Numerical (`numerical`) | A numerical value | Correct value and tolerance, expressed as decimal values | Automatic within tolerance |

## Define an answer clearly

For a choice question, write distinct options and select the correct option or complete correct set. For a blank, include the accepted alternatives you intend to award credit for. For numerical work, choose a tolerance that reflects rounding requirements rather than assuming every representation is identical. Preview each question after saving.

## Rich essays

The essay editor supports bold, italic, underline, strike-through, headings, lists, indentation, alignment, quotations, undo/redo, and word/character counts. Rich documents are saved alongside a compatible plain-text answer. Approved formatting appears in teacher review and released results. The validated limit is 50,000 text characters; arbitrary HTML, links, scripts and embedded content are not accepted.

## Rubrics and manual marks

Use a short-answer/essay rubric to tell other graders what earns points. Rubrics are teacher-only. Manually marked responses remain provisional until a teacher assigns a score. Scores must fit the question's point bounds. [Grading](review.md) explains feedback, private notes, teacher markings and concurrent editing.

## Images and student tools

Question images must be uploaded to the same test. Copying a test also copies its images. Images are served only to authorised teachers or students with access to their published snapshot.

Choice questions support the option eliminator. Selecting or crossing out an option is a student working tool; crossing out alone does not change the selected answer. Highlights, notes and flags are also separate from answers.

## Not implemented

Matching, drag-and-drop, ordering, dropdown questions, hotspot, categorization, file-upload answers and audio/video responses are roadmap items. A custom student-information dropdown is an entry field, not a dropdown question type.
