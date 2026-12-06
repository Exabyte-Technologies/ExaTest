import { afterEach, describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { parseRecoveryQR } from "./RecoveryTools";
import { ReadOnlyResponse, responseText } from "./TeacherReview";
import { DrawingLayer, strokeHit } from "./MarkingSurface";
import { decodeRecoveryBitmap } from "./QrDecoder";
import {
  BinaryBitmap,
  HybridBinarizer,
  RGBLuminanceSource,
} from "@zxing/library";
import fixture from "./fixtures/recovery-qr.json";
import type { Attempt, DrawingStroke, Question } from "./types";
const id = "12345678-1234-1234-1234-123456789012";
const question: Question = {
  id: "q",
  type: "mcq",
  prompt: "Choose",
  points: 2,
  options: ["Mercury", "Venus"],
  correct: [0],
};
const attempt = {
  id: "a",
  answers: { q: [1] },
  annotations: {},
} as unknown as Attempt;
afterEach(() => vi.unstubAllGlobals());
describe("QR recovery and locked teacher response views", () => {
  it("decodes an actual generated recovery QR, including its white border", () => {
    const width = fixture.matrix.length * fixture.scale;
    const pixels = new Uint8ClampedArray(width * width);
    for (let y = 0; y < width; y++)
      for (let x = 0; x < width; x++)
        pixels[y * width + x] =
          fixture.matrix[Math.floor(y / fixture.scale)][
            Math.floor(x / fixture.scale)
          ] === "1"
            ? 0
            : 255;
    const bitmap = new BinaryBitmap(
      new HybridBinarizer(new RGBLuminanceSource(pixels, width, width)),
    );
    expect(decodeRecoveryBitmap(bitmap).getText()).toBe(
      fixture.example_payload,
    );
  });
  it("accepts the server-declared public origin without trusting arbitrary origins", () => {
    vi.stubGlobal("location", { origin: "https://student.exam.example.com" });
    expect(
      parseRecoveryQR(
        `https://exam.example.com/join/${id}#recovery_ticket=abc`,
        id,
        "https://exam.example.com",
      ).value,
    ).toBe("abc");
    expect(() =>
      parseRecoveryQR(
        `https://evil.example.com/join/${id}#recovery_ticket=abc`,
        id,
        "https://exam.example.com",
      ),
    ).toThrow();
  });
  it("can erase the middle of a shape edge or a long pen segment", () => {
    const stroke: DrawingStroke = {
      id: "s",
      tool: "rectangle",
      color: "red",
      width: 0.003,
      points: [
        [0.1, 0.1],
        [0.9, 0.9],
      ],
    };
    expect(strokeHit(stroke, [0.5, 0.1])).toBe(true);
    expect(strokeHit(stroke, [0.5, 0.5])).toBe(false);
    expect(strokeHit({ ...stroke, tool: "pen" }, [0.5, 0.5])).toBe(true);
  });
  it("accepts only this installation's recovery QR for the current delivery", () => {
    vi.stubGlobal("location", { origin: "https://exam.example.com" });
    expect(
      parseRecoveryQR(
        `https://exam.example.com/join/${id}#recovery_ticket=abc`,
        id,
      ),
    ).toEqual({ kind: "ticket", value: "abc" });
    expect(() =>
      parseRecoveryQR(
        `https://other.example.com/join/${id}#recovery_ticket=abc`,
        id,
      ),
    ).toThrow("another exam");
    expect(() =>
      parseRecoveryQR(
        "https://exam.example.com/join/other#recovery_ticket=abc",
        id,
      ),
    ).toThrow("another exam");
    expect(() =>
      parseRecoveryQR(`https://exam.example.com/join/${id}`, id),
    ).toThrow("does not contain");
    expect(() => parseRecoveryQR("javascript:alert(1)", id)).toThrow();
  });
  it("keeps leading zeros and supports long codes without navigation", () => {
    expect(parseRecoveryQR("001234", id)).toEqual({
      kind: "code",
      value: "001234",
    });
    const code = id + "." + "a".repeat(64);
    expect(parseRecoveryQR(code, id)).toEqual({ kind: "code", value: code });
  });
  it("shows every option and distinct selection/correct markers without editable inputs", () => {
    const html = renderToStaticMarkup(
      <ReadOnlyResponse attempt={attempt} question={question} correct />,
    );
    expect(html).toContain("Mercury");
    expect(html).toContain("Venus");
    expect(html).toContain("Student selected");
    expect(html).toContain("Correct answer");
    expect(html).not.toContain("<input");
    expect(html).not.toContain("<textarea");
    expect(html).not.toContain("contenteditable");
    expect(responseText(attempt, question)).toBe("Venus");
  });
  it("can hide answer keys while preserving the student's selected answer and highlights", () => {
    const annotated = {
      ...attempt,
      annotations: {
        q: {
          highlights: [
            {
              id: "h",
              target: "option:1",
              start: 0,
              end: 1,
              color: "pink" as const,
              note: "Student thought",
            },
          ],
        },
      },
    };
    const html = renderToStaticMarkup(
      <ReadOnlyResponse attempt={annotated} question={question} />,
    );
    expect(html).not.toContain("Correct answer");
    expect(html).toContain("student-highlight pink");
    expect(html).toContain("Student thought");
  });
  it("renders teacher drawings as inert SVG geometry", () => {
    const tools = [
      "pen",
      "highlighter",
      "rectangle",
      "ellipse",
      "arrow",
    ] as const;
    const strokes: DrawingStroke[] = tools.map((tool) => ({
      id: tool,
      tool,
      color: "red",
      width: 0.003,
      points: [
        [0.1, 0.2],
        [0.3, 0.4],
      ],
    }));
    const html = renderToStaticMarkup(<DrawingLayer strokes={strokes} />);
    expect(html).toContain("<rect");
    expect(html).toContain("<ellipse");
    expect(html).toContain("<path");
    expect(html).toContain('viewBox="0 0 1000 1000"');
    expect(html).not.toContain("<script");
  });
});
