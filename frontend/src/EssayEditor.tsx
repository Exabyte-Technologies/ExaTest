import {
  createElement,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { Schema } from "prosemirror-model";
import { EditorState, Plugin, type Command } from "prosemirror-state";
import { EditorView } from "prosemirror-view";
import {
  baseKeymap,
  setBlockType,
  toggleMark,
  wrapIn,
} from "prosemirror-commands";
import { history, undo, redo } from "prosemirror-history";
import { keymap } from "prosemirror-keymap";
import {
  addListNodes,
  wrapInList,
  liftListItem,
  sinkListItem,
} from "prosemirror-schema-list";
import type { EssayDocument } from "./types";

const basic = new Schema({
  nodes: {
    doc: { content: "block+" },
    paragraph: {
      group: "block",
      content: "inline*",
      attrs: { textAlign: { default: "left" } },
      parseDOM: [{ tag: "p" }],
      toDOM: (n) => ["p", { class: "essay-align-" + n.attrs.textAlign }, 0],
    },
    heading: {
      group: "block",
      content: "inline*",
      attrs: { level: { default: 2 }, textAlign: { default: "left" } },
      parseDOM: [1, 2, 3].map((level) => ({
        tag: "h" + level,
        attrs: { level },
      })),
      toDOM: (n) => [
        "h" + n.attrs.level,
        { class: "essay-align-" + n.attrs.textAlign },
        0,
      ],
    },
    blockquote: {
      group: "block",
      content: "block+",
      parseDOM: [{ tag: "blockquote" }],
      toDOM: () => ["blockquote", 0],
    },
    text: { group: "inline" },
    hard_break: {
      inline: true,
      group: "inline",
      selectable: false,
      parseDOM: [{ tag: "br" }],
      toDOM: () => ["br"],
    },
  },
  marks: {
    strong: {
      parseDOM: [{ tag: "strong" }, { tag: "b" }],
      toDOM: () => ["strong", 0],
    },
    em: { parseDOM: [{ tag: "em" }, { tag: "i" }], toDOM: () => ["em", 0] },
    underline: {
      parseDOM: [{ tag: "u" }, { style: "text-decoration=underline" }],
      toDOM: () => ["u", 0],
    },
    strike: { parseDOM: [{ tag: "s" }, { tag: "del" }], toDOM: () => ["s", 0] },
  },
});
export const essaySchema = new Schema({
  nodes: addListNodes(basic.spec.nodes, "paragraph block*", "block"),
  marks: basic.spec.marks,
});
export function documentText(doc: EssayDocument): string {
  if (doc.type === "text") return doc.text || "";
  if (doc.type === "hard_break") return "\n";
  return (doc.content || [])
    .map(documentText)
    .join(["paragraph", "heading"].includes(doc.type) ? "" : "\n");
}
export function plainDocument(text: string): EssayDocument {
  return {
    type: "doc",
    content: text.split("\n").map((line) => ({
      type: "paragraph",
      ...(line ? { content: [{ type: "text", text: line }] } : {}),
    })),
  };
}
export const alignEssay =
  (textAlign: "left" | "center" | "right"): Command =>
  (state, dispatch) => {
    const transaction = state.tr;
    state.doc.nodesBetween(
      state.selection.from,
      state.selection.to,
      (node, pos) => {
        if (["paragraph", "heading"].includes(node.type.name))
          transaction.setNodeMarkup(pos, undefined, {
            ...node.attrs,
            textAlign,
          });
      },
    );
    if (dispatch) dispatch(transaction);
    return true;
  };
export function RichContent({
  document,
  plain = "",
  renderText,
}: {
  document?: EssayDocument;
  plain?: string;
  renderText?: (text: string, start: number) => ReactNode;
}) {
  let offset = 0;
  const render = (node: EssayDocument, key: number): ReactNode => {
    if (node.type === "text") {
      const start = offset;
      offset += Array.from(node.text || "").length;
      let value: ReactNode = renderText
        ? renderText(node.text || "", start)
        : node.text;
      for (const mark of node.marks || []) {
        const tag = (
          { strong: "strong", em: "em", underline: "u", strike: "s" } as Record<
            string,
            string
          >
        )[mark.type];
        if (tag) value = createElement(tag, { key: mark.type }, value);
      }
      return <span key={key}>{value}</span>;
    }
    if (node.type === "hard_break") offset++;
    const tag =
      (
        {
          doc: "div",
          paragraph: "p",
          heading: "h" + Math.max(1, Math.min(3, node.attrs?.level || 2)),
          bullet_list: "ul",
          ordered_list: "ol",
          list_item: "li",
          blockquote: "blockquote",
          hard_break: "br",
        } as Record<string, string>
      )[node.type] || "div";
    return createElement(
      tag,
      {
        key,
        ...(node.type === "ordered_list"
          ? { start: node.attrs?.order || 1 }
          : {}),
        className: ["left", "center", "right"].includes(
          node.attrs?.textAlign || "",
        )
          ? "essay-align-" + node.attrs?.textAlign
          : undefined,
      },
      tag === "br"
        ? undefined
        : node.content?.map((child, i) => {
            if (i && !["paragraph", "heading"].includes(node.type)) offset++;
            return render(child, i);
          }),
    );
  };
  return (
    <div className="rich-content">
      {document ? (
        render(document, 0)
      ) : (
        <p className="plain-response">{plain || "No response"}</p>
      )}
    </div>
  );
}
export function EssayEditor({
  document,
  plain,
  disabled,
  onChange,
  toolbarVisible = true,
  label = "Essay response",
  compact = false,
  fixedText = false,
  maxLength = 50000,
}: {
  document?: EssayDocument;
  plain: string;
  disabled?: boolean;
  toolbarVisible?: boolean;
  label?: string;
  compact?: boolean;
  fixedText?: boolean;
  maxLength?: number;
  onChange: (doc: EssayDocument, text: string) => void;
}) {
  const mount = useRef<HTMLDivElement>(null);
  const view = useRef<EditorView | null>(null);
  const changed = useRef(onChange);
  changed.current = onChange;
  const fixed = useRef({ enabled: fixedText, plain, maxLength });
  fixed.current = { enabled: fixedText, plain, maxLength };
  const [, redraw] = useState(0);
  useEffect(() => {
    if (!mount.current) return;
    const editor = new EditorView(mount.current, {
      state: EditorState.create({
        schema: essaySchema,
        doc: essaySchema.nodeFromJSON(document || plainDocument(plain)),
        plugins: [
          new Plugin({
            filterTransaction: (transaction) => {
              if (!transaction.docChanged) return true;
              const text = documentText(
                transaction.doc.toJSON() as EssayDocument,
              );
              return (
                text.length <= fixed.current.maxLength &&
                (!fixed.current.enabled || text === fixed.current.plain)
              );
            },
          }),
          history(),
          keymap({ "Mod-z": undo, "Mod-y": redo, "Shift-Mod-z": redo }),
          keymap(baseKeymap),
        ],
      }),
      attributes: {
        role: "textbox",
        "aria-label": label,
        "aria-multiline": "true",
      },
      dispatchTransaction(transaction) {
        editor.updateState(editor.state.apply(transaction));
        redraw((n) => n + 1);
        if (transaction.docChanged) {
          const next = editor.state.doc.toJSON() as EssayDocument;
          changed.current(next, documentText(next));
        }
      },
    });
    view.current = editor;
    return () => {
      editor.destroy();
      view.current = null;
    };
  }, []);
  useEffect(() => {
    view.current?.setProps({ editable: () => !disabled });
  }, [disabled]);
  useEffect(() => {
    const editor = view.current;
    const next = document || plainDocument(plain);
    if (
      editor &&
      JSON.stringify(editor.state.doc.toJSON()) !==
        JSON.stringify(essaySchema.nodeFromJSON(next).toJSON())
    )
      editor.updateState(
        EditorState.create({
          schema: essaySchema,
          doc: essaySchema.nodeFromJSON(next),
          plugins: editor.state.plugins,
        }),
      );
  }, [document, plain]);
  const run = (command: Command) => {
    const editor = view.current;
    if (editor && !disabled) {
      command(editor.state, editor.dispatch, editor);
      editor.focus();
    }
  };
  const list =
    (name: "bullet_list" | "ordered_list"): Command =>
    (state, dispatch) => {
      for (let depth = state.selection.$from.depth; depth > 0; depth--)
        if (state.selection.$from.node(depth).type === essaySchema.nodes[name])
          return liftListItem(essaySchema.nodes.list_item)(state, dispatch);
      return wrapInList(essaySchema.nodes[name])(state, dispatch);
    };
  const buttons: [string, Command][] = [
    ["Bold", toggleMark(essaySchema.marks.strong)],
    ["Italic", toggleMark(essaySchema.marks.em)],
    ["Underline", toggleMark(essaySchema.marks.underline)],
    ["Strike-through", toggleMark(essaySchema.marks.strike)],
    ["Bulleted list", list("bullet_list")],
    ["Numbered list", list("ordered_list")],
    ["Indent", sinkListItem(essaySchema.nodes.list_item)],
    ["Outdent", liftListItem(essaySchema.nodes.list_item)],
    ["Align left", alignEssay("left")],
    ["Align center", alignEssay("center")],
    ["Align right", alignEssay("right")],
    ["Quote", wrapIn(essaySchema.nodes.blockquote)],
    ["Undo", undo],
    ["Redo", redo],
  ];
  return (
    <div className={"essay-editor" + (compact ? " compact-rich-editor" : "")}>
      {toolbarVisible && (
        <div
          role="toolbar"
          aria-label="Essay formatting"
          className="editor-toolbar"
        >
          <select
            aria-label="Paragraph style"
            disabled={disabled}
            defaultValue="paragraph"
            onChange={(e) =>
              run(
                setBlockType(
                  e.target.value === "paragraph"
                    ? essaySchema.nodes.paragraph
                    : essaySchema.nodes.heading,
                  e.target.value === "paragraph"
                    ? {}
                    : { level: Number(e.target.value) },
                ),
              )
            }
          >
            <option value="paragraph">Paragraph</option>
            {[1, 2, 3].map((n) => (
              <option key={n} value={n}>
                Heading {n}
              </option>
            ))}
          </select>
          {buttons.map(([label, command]) => (
            <button
              type="button"
              key={label}
              disabled={disabled}
              title={label}
              aria-label={label}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => run(command)}
            >
              {(
                {
                  Bold: "B",
                  Italic: "I",
                  Underline: "U",
                  "Strike-through": "S̶",
                  "Bulleted list": "• List",
                  "Numbered list": "1. List",
                  Indent: "→",
                  Outdent: "←",
                } as Record<string, string>
              )[label] || label}
            </button>
          ))}
        </div>
      )}
      <div ref={mount} />
      {!compact && (
        <small>
          {plain.trim() ? plain.trim().split(/\s+/).length : 0} words ·{" "}
          {Array.from(plain).length.toLocaleString()} / 50,000 characters
        </small>
      )}
    </div>
  );
}
