import { Compartment, EditorState } from "@codemirror/state";
import {
  EditorView,
  drawSelection,
  highlightActiveLine,
  highlightActiveLineGutter,
  highlightSpecialChars,
  keymap,
  lineNumbers,
} from "@codemirror/view";
import {
  defaultKeymap,
  history,
  historyKeymap,
  indentWithTab,
} from "@codemirror/commands";
import {
  bracketMatching,
  defaultHighlightStyle,
  foldGutter,
  foldKeymap,
  indentOnInput,
  syntaxHighlighting,
} from "@codemirror/language";
import { languages } from "@codemirror/language-data";
import { search, searchKeymap } from "@codemirror/search";
import "./code-editor-frame.css";

// This same-origin frame permits CodeMirror's generated style sheets, without
// relaxing the exam application's script/style policy or executing source code.
const language = new Compartment(),
  locked = new Compartment();
let channel = "",
  view: EditorView | null = null,
  languageVersion = 0;
const send = (data: Record<string, unknown>) =>
  parent.postMessage({ channel, ...data }, location.origin);
window.addEventListener("message", async (event) => {
  if (event.source !== parent || event.origin !== location.origin) return;
  const data = event.data;
  if (
    !data ||
    typeof data !== "object" ||
    typeof data.channel !== "string" ||
    !/^[0-9a-f-]{36}$/.test(data.channel)
  )
    return;
  if (data.type === "configure") {
    if (
      typeof data.source !== "string" ||
      data.source.length > 100000 ||
      typeof data.language !== "string"
    )
      return;
    const newChannel = data.channel !== channel;
    channel = data.channel;
    if (newChannel || !view) {
      view?.destroy();
      view = new EditorView({
        parent: document.getElementById("code-editor")!,
        state: EditorState.create({
          doc: data.source,
          extensions: [
            lineNumbers(),
            highlightActiveLineGutter(),
            highlightSpecialChars(),
            history(),
            drawSelection(),
            highlightActiveLine(),
            indentOnInput(),
            bracketMatching(),
            foldGutter(),
            syntaxHighlighting(defaultHighlightStyle),
            search(),
            keymap.of([
              ...defaultKeymap,
              ...historyKeymap,
              ...foldKeymap,
              ...searchKeymap,
              indentWithTab,
            ]),
            language.of([]),
            locked.of([
              EditorState.readOnly.of(!!data.readOnly),
              EditorView.editable.of(!data.readOnly),
            ]),
            EditorView.contentAttributes.of({
              "aria-label": "Source code",
              spellcheck: "false",
              autocapitalize: "off",
            }),
            EditorView.updateListener.of((update) => {
              if (update.docChanged)
                send({ type: "change", source: update.state.doc.toString() });
            }),
          ],
        }),
      });
    } else {
      const current = view.state.doc.toString();
      if (current !== data.source)
        view.dispatch({
          changes: { from: 0, to: current.length, insert: data.source },
        });
      view.dispatch({
        effects: locked.reconfigure([
          EditorState.readOnly.of(!!data.readOnly),
          EditorView.editable.of(!data.readOnly),
        ]),
      });
    }
    const version = ++languageVersion;
    const name = data.language.toLowerCase().replace(/\s+/g, "");
    const description = languages.find((l) =>
      [l.name, ...l.alias].some(
        (alias) => alias.toLowerCase().replace(/\s+/g, "") === name,
      ),
    );
    try {
      const support = description ? await description.load() : [];
      if (version === languageVersion) {
        view.dispatch({ effects: language.reconfigure(support) });
        send({ type: "ready", highlighting: !!description });
      }
    } catch {
      send({ type: "ready", highlighting: false });
    }
  }
});
parent.postMessage({ type: "code-editor-loaded" }, location.origin);
