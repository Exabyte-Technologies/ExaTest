import { createContext, useContext, useRef, useState } from "react";
import { ImagePlus, Type, X } from "lucide-react";
import { EssayEditor, RichContent } from "./EssayEditor";
import { api } from "./api";
import type { RichOption } from "./question-system";
import type { Highlight } from "./types";
import { AnnotatedText, useQuestionTools } from "./QuestionTools";
export const AuthoringDisabled = createContext(false);

export function OptionContent({
  value,
  target,
  highlights,
}: {
  value: RichOption | undefined;
  target?: string;
  highlights?: Highlight[];
}) {
  const tools = useQuestionTools(),
    host = useRef<HTMLDivElement>(null);
  if (!value) return <span>Unavailable option</span>;
  const name = target || "item:" + value.id;
  const marks =
    highlights ||
    tools?.annotation.highlights?.filter((h) => h.target === name) ||
    [];
  const capture = () => {
    const selection = window.getSelection();
    if (
      !tools ||
      !selection?.rangeCount ||
      selection.isCollapsed ||
      !host.current
    )
      return;
    const range = selection.getRangeAt(0);
    if (
      !host.current.contains(range.startContainer) ||
      !host.current.contains(range.endContainer)
    )
      return;
    const resolve = (node: Node, index: number): number | null => {
      let element = (
        node.nodeType === Node.TEXT_NODE
          ? node.parentElement
          : (node as Element)
      )?.closest<HTMLElement>("[data-annotation-offset]");
      if (element && host.current!.contains(element)) {
        const before = document.createRange();
        before.selectNodeContents(element);
        before.setEnd(node, index);
        return (
          Number(element.dataset.annotationOffset) +
          Array.from(before.toString()).length
        );
      }
      const child = node.childNodes[index] || node.childNodes[index - 1];
      if (!child) return null;
      const parent =
        child.nodeType === Node.TEXT_NODE
          ? child.parentElement
          : (child as Element);
      const leaves = parent?.matches("[data-annotation-offset]")
        ? [parent as HTMLElement]
        : Array.from(
            parent?.querySelectorAll<HTMLElement>("[data-annotation-offset]") ||
              [],
          );
      element =
        (node.childNodes[index] ? leaves[0] : leaves[leaves.length - 1]) ||
        null;
      return element
        ? Number(element.dataset.annotationOffset) +
            (node.childNodes[index]
              ? 0
              : Array.from(element.textContent || "").length)
        : null;
    };
    const start = resolve(range.startContainer, range.startOffset),
      end = resolve(range.endContainer, range.endOffset);
    if (start !== null && end !== null && start < end)
      tools.select({ target: name, start, end });
  };
  return (
    <div
      ref={host}
      className="option-content"
      onMouseUp={capture}
      onTouchEnd={capture}
      onKeyUp={capture}
    >
      {value.document ? (
        <RichContent
          document={value.document}
          renderText={(text, start) => {
            const chars = Array.from(text),
              boundaries = [
                ...new Set([
                  0,
                  chars.length,
                  ...marks.flatMap((h) => [
                    Math.max(0, Math.min(chars.length, h.start - start)),
                    Math.max(0, Math.min(chars.length, h.end - start)),
                  ]),
                ]),
              ].sort((a, b) => a - b);
            return (
              <span data-annotation-offset={start}>
                {boundaries.slice(0, -1).map((from, i) => {
                  const to = boundaries[i + 1],
                    mark = marks.find(
                      (h) => h.start <= from + start && h.end >= to + start,
                    ),
                    chunk = chars.slice(from, to).join("");
                  return mark ? (
                    <mark
                      key={from}
                      className={"highlight-" + mark.color}
                      title={mark.note}
                    >
                      {chunk}
                    </mark>
                  ) : (
                    <span key={from}>{chunk}</span>
                  );
                })}
              </span>
            );
          }}
        />
      ) : tools ? (
        <AnnotatedText text={value.text} target={name} />
      ) : (
        <RichContent plain={value.text} />
      )}
      {value.image && (
        <img
          className="option-image"
          src={value.image}
          alt={value.alt || "Answer option illustration"}
        />
      )}
    </div>
  );
}

/** The image picker opens only from its right-hand icon; formatting is opt-in. */
export function RichOptionEditor({
  value,
  change,
  testId,
  label,
  disabled: suppliedDisabled = false,
  fixedText = false,
}: {
  value: RichOption;
  change: (value: RichOption) => void;
  testId: string | number;
  label: string;
  disabled?: boolean;
  fixedText?: boolean;
}) {
  const disabled = useContext(AuthoringDisabled) || suppliedDisabled;
  const [format, setFormat] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const current = useRef(value);
  current.current = value;
  return (
    <div className="rich-option-editor" aria-busy={uploading}>
      <div className="rich-option-input-row">
        <EssayEditor
          document={value.document}
          plain={value.text}
          label={label}
          compact
          maxLength={10000}
          fixedText={fixedText}
          disabled={disabled || uploading}
          toolbarVisible={format}
          onChange={(document, text) =>
            change({ ...current.current, text, document })
          }
        />
        <div className="rich-option-actions">
          <button
            type="button"
            className="icon"
            title="Format option"
            aria-label={"Format " + label}
            aria-pressed={format}
            disabled={disabled}
            onClick={() => setFormat(!format)}
          >
            <Type size={18} />
          </button>
          <button
            type="button"
            className="icon"
            title="Upload option image"
            aria-label={"Upload image for " + label}
            disabled={disabled || uploading}
            onClick={() => input.current?.click()}
          >
            <ImagePlus size={18} />
          </button>
        </div>
        <input
          ref={input}
          type="file"
          hidden
          accept="image/png,image/jpeg,image/webp"
          onChange={async (e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (!file) return;
            const data = new FormData();
            data.append("file", file);
            setUploading(true);
            setError("");
            try {
              const result = await api<{ url: string }>(
                `/tests/${testId}/media`,
                data,
              );
              change({
                ...current.current,
                image: result.url,
                alt: current.current.alt || "",
              });
            } catch (error) {
              setError(
                error instanceof Error
                  ? error.message
                  : "Image upload failed. Try again.",
              );
            } finally {
              setUploading(false);
            }
          }}
        />
      </div>
      {uploading && <small role="status">Uploading image…</small>}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {value.image && (
        <div className="rich-option-image-settings">
          <img src={value.image} alt={value.alt || "Option preview"} />
          <label>
            Image description
            <input
              value={value.alt || ""}
              maxLength={500}
              disabled={disabled}
              onChange={(e) => change({ ...value, alt: e.target.value })}
              placeholder="Describe the image for students"
            />
          </label>
          <button
            type="button"
            className="icon"
            aria-label={"Remove image from " + label}
            disabled={disabled}
            onClick={() =>
              change({ ...value, image: undefined, alt: undefined })
            }
          >
            <X size={18} />
          </button>
        </div>
      )}
    </div>
  );
}
