import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { EditorState, TextSelection } from "prosemirror-state";
import {
  documentText,
  essaySchema,
  plainDocument,
  RichContent,
  alignEssay,
} from "./EssayEditor";
import { mergeAcknowledgement, sameWorkingState } from "./sync";
import type { Attempt, EssayDocument } from "./types";

const attempt = (extra: Partial<Attempt> = {}): Attempt => ({
  id: "a",
  delivery_id: "d",
  title: "Exam",
  first_name: "A",
  last_name: "B",
  status: "running",
  blocked: false,
  revision: 1,
  started_at: "",
  deadline: null,
  last_seen: "",
  submitted_at: null,
  answers: { essay: "Hello" },
  flags: [],
  questions: [],
  released: false,
  total: 1,
  server_time: "",
  ...extra,
});

describe("rich essays and durable working tools", () => {
  it("aligns the current paragraph at either edge of a collapsed selection", () => {
    for (const position of [1, 6]) {
      const doc = essaySchema.nodeFromJSON(plainDocument("Hello"));
      let state = EditorState.create({ schema: essaySchema, doc, selection: TextSelection.create(doc, position) });
      alignEssay("center")(state, transaction => { state = state.apply(transaction); });
      expect(state.doc.firstChild?.attrs.textAlign).toBe("center");
    }
  });
  it("renders alignment using classes allowed by the strict content security policy", () => {
    const document = plainDocument("Centered response");
    document.content![0].attrs = { textAlign: "center" };
    const html = renderToStaticMarkup(<RichContent document={document} />);
    expect(html).toContain('class="essay-align-center"');
    expect(html).not.toContain("style=");
  });
  it("preserves blank lines when importing a legacy plain essay", () => {
    const text = "Paragraph one\n\nParagraph three";
    const document = plainDocument(text);
    essaySchema.nodeFromJSON(document).check();
    expect(documentText(document)).toBe(text);
  });
  it("exports structured list content as plain text with readable boundaries", () => {
    const document: EssayDocument = {
      type: "doc",
      content: [
        {
          type: "ordered_list",
          attrs: { order: 1 },
          content: ["First", "Second"].map((text) => ({
            type: "list_item",
            content: [
              {
                type: "paragraph",
                content: [{ type: "text", text, marks: [{ type: "strong" }] }],
              },
            ],
          })),
        },
      ],
    };
    essaySchema.nodeFromJSON(document).check();
    expect(documentText(document)).toBe("First\nSecond");
    expect(renderToStaticMarkup(<RichContent document={document} />)).toContain(
      "<strong>First</strong>",
    );
  });
  it("never turns essay text or unrecognized document nodes into executable markup", () => {
    const html = renderToStaticMarkup(
      <RichContent
        document={{
          type: "script",
          content: [{ type: "text", text: "<img src=x onerror=alert(1)>" }],
        }}
      />,
    );
    expect(html).not.toContain("<script");
    expect(html).not.toContain("<img");
    expect(html).toContain("&lt;img");
  });
  it("keeps annotation-only changes made during an answer save", () => {
    const sent = attempt({ annotations: {} });
    const current = {
      ...sent,
      annotations: { essay: { note: "New working note" } },
    };
    const result = mergeAcknowledgement(current, sent, {
      ...sent,
      revision: 2,
    });
    expect(result.dirty).toBe(true);
    expect(result.attempt.annotations?.essay.note).toBe("New working note");
    expect(result.attempt.revision).toBe(2);
  });
  it("retains unacknowledged formatting when a teacher forces submission", () => {
    const sent = attempt();
    const current = {
      ...sent,
      essay_documents: { essay: plainDocument("New pending essay") },
    };
    const result = mergeAcknowledgement(current, sent, {
      ...sent,
      status: "submitted",
    });
    expect(result.pending?.essay_documents?.essay).toEqual(
      current.essay_documents.essay,
    );
  });
  it("recognizes PostgreSQL-reordered annotation keys as the same saved work", () => {
    const a = attempt({
      annotations: { essay: { note: "N", highlights: [], eliminated: [1] } },
    });
    const b = attempt({
      annotations: { essay: { eliminated: [1], note: "N", highlights: [] } },
    });
    expect(sameWorkingState(a, b)).toBe(true);
  });
});
