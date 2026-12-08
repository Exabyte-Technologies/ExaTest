// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { blobBuffer } from "./compatibility";
import { ReadOnlyResponse } from "./TeacherReview";
import { CodeQuestion } from "./CodeQuestion";
import { CodeExecution } from "./CodeExecution";
import * as apiModule from "./api";
import { AdvancedResponse, RichDropdown } from "./AdvancedResponse";
import { AdvancedQuestionEditor } from "./AdvancedQuestionEditor";
import { RichOptionEditor } from "./RichOption";
import { strokeHit } from "./StudentCanvas";
import { newQuestion } from "./types";
import type { Answer, Question, Attempt } from "./types";
import {
  responseCompletion,
  responseSummary,
  shuffled,
} from "./question-system";

const first = "11111111-1111-4111-8111-111111111111",
  second = "22222222-2222-4222-8222-222222222222";
const options = [
  { id: first, text: "Mercury" },
  { id: second, text: "Venus" },
];
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
function Response({ q, initial }: { q: Question; initial?: Answer }) {
  const [value, setValue] = useState<Answer | undefined>(initial);
  return (
    <>
      <AdvancedResponse q={q} value={value} onChange={setValue} seed="test" />
      <output data-testid="value">{JSON.stringify(value)}</output>
    </>
  );
}
describe("interactive structured answers", () => {
  it("supports keyboard selection, maximum count and removal in rich dropdowns", async () => {
    const user = userEvent.setup();
    function Dropdown() {
      const [selected, change] = useState<string[]>([]);
      return (
        <RichDropdown
          options={options}
          selected={selected}
          change={change}
          multiple
          maximum={1}
        />
      );
    }
    render(<Dropdown />);
    await user.click(screen.getByRole("button", { name: "Choose an answer" }));
    await user.keyboard("{End}{Enter}");
    expect(
      screen
        .getByRole("option", { name: /Venus/ })
        .getAttribute("aria-selected"),
    ).toBe("true");
    await user.keyboard("{Home}{Enter}");
    expect(
      screen
        .getByRole("option", { name: /Mercury/ })
        .getAttribute("aria-selected"),
    ).toBe("false");
    await user.keyboard("{Escape}");
    await user.click(screen.getByRole("button", { name: "Remove Venus" }));
    expect(screen.queryByRole("button", { name: "Remove Venus" })).toBeNull();
  });
  it("saves stable IDs when ordering with the non-drag controls", async () => {
    const q = {
      ...newQuestion("ordering"),
      config: { items: options, shuffle: false },
    };
    render(<Response q={q} />);
    expect(screen.getByTestId("value").textContent).toBe("");
    await userEvent.click(
      screen.getByRole("button", { name: "Move Venus up" }),
    );
    expect(JSON.parse(screen.getByTestId("value").textContent!)).toEqual({
      kind: "ordering",
      order: [second, first],
    });
  });
  it("supports keyboard hotspot placement and normalized movement", async () => {
    const q = {
      ...newQuestion("hotspot"),
      image: "/image.jpg",
      config: { alt: "Heart diagram", max_selections: 2 },
    };
    render(<Response q={q} />);
    const board = screen.getByRole("group", { name: "Heart diagram" });
    fireEvent.keyDown(board, { key: "ArrowRight" });
    fireEvent.keyDown(board, { key: "Enter" });
    const value = JSON.parse(screen.getByTestId("value").textContent!);
    expect(value.kind).toBe("hotspot");
    expect(value.points[0][0]).toBeGreaterThan(0.5);
    await userEvent.click(
      screen.getByRole("button", { name: "Clear markers" }),
    );
    expect(JSON.parse(screen.getByTestId("value").textContent!).points).toEqual(
      [],
    );
  });
  it("does not mistake an untouched slider for a real zero response", () => {
    const q = {
      ...newQuestion("slider"),
      config: { min: 0, max: 10, step: 1 },
    };
    render(<Response q={q} />);
    expect(responseCompletion(q, undefined)).toBe("empty");
    fireEvent.change(screen.getByRole("slider"), { target: { value: "0" } });
    expect(JSON.parse(screen.getByTestId("value").textContent!)).toEqual({
      kind: "slider",
      value: 0,
    });
    expect(responseCompletion(q, { kind: "slider", value: 0 })).toBe(
      "complete",
    );
  });
  it("fills and clears a word-bank blank without dragging", async () => {
    const q = {
      ...newQuestion("cloze"),
      config: {
        passage: "Planet {{planet}}",
        mode: "wordbank" as const,
        bank: options,
        blanks: [{ id: first, label: "planet" }],
        reuse: false,
      },
    };
    render(<Response q={q} />);
    await userEvent.click(screen.getByRole("button", { name: "Mercury" }));
    await userEvent.click(
      screen.getByRole("button", { name: "Fill blank planet" }),
    );
    expect(
      JSON.parse(screen.getByTestId("value").textContent!).values[first],
    ).toBe(first);
    expect(
      (
        screen.getByRole("button", {
          name: "Mercury",
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(true);
    await userEvent.click(
      screen.getByRole("button", { name: "Clear blank planet" }),
    );
    expect(
      JSON.parse(screen.getByTestId("value").textContent!).values[first],
    ).toBe("");
  });
  it("shows formatting only on request and opens an image chooser only from its icon", async () => {
    const { container } = render(
      <RichOptionEditor
        value={options[0]}
        label="Option 1"
        testId="1"
        change={vi.fn()}
      />,
    );
    expect(container.querySelector(".editor-toolbar")).toBeNull();
    const chooser = container.querySelector(
      "input[type=file]",
    ) as HTMLInputElement;
    const clicked = vi
      .spyOn(chooser, "click")
      .mockImplementation(() => undefined);
    await userEvent.click(screen.getByTitle("Format option"));
    expect(container.querySelector(".editor-toolbar")).not.toBeNull();
    expect(clicked).not.toHaveBeenCalled();
    await userEvent.click(screen.getByTitle("Upload option image"));
    expect(clicked).toHaveBeenCalledOnce();
  });
  it("discards late code output when exam controls change", async () => {
    let resolveRun: (value: unknown) => void = () => undefined;
    vi.spyOn(apiModule, "api").mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveRun = resolve;
        }),
    );
    const q = newQuestion("coding");
    q.config = { language: { id: 71, name: "Python", version: "3.8.1" } };
    const props = {
      q,
      source: "print(42)",
      change: vi.fn(),
      disabled: false,
      testId: 1,
    };
    const { rerender } = render(
      <CodeQuestion {...props} controlRevision={0} />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Run code" }));
    rerender(<CodeQuestion {...props} controlRevision={1} />);
    await act(async () => {
      resolveRun({
        id: first,
        state: "finished",
        stdout: "42",
        status: "Accepted",
      });
    });
    await waitFor(() =>
      expect(screen.queryByLabelText("Run output")).toBeNull(),
    );
  });
  it("keeps source editing available while execution is disabled", async () => {
    const api = vi.spyOn(apiModule, "api");
    const q = newQuestion("coding"),
      change = vi.fn();
    q.config = { language: { id: 71, name: "Python", version: "3.8.1" } };
    render(
      <CodeExecution.Provider value={false}>
        <CodeQuestion
          q={q}
          source=""
          change={change}
          disabled={false}
          testId={1}
        />
      </CodeExecution.Provider>,
    );
    expect(screen.queryByRole("button", { name: "Run code" })).toBeNull();
    expect(screen.queryByLabelText("Standard input")).toBeNull();
    expect(screen.getByText(/Code execution is disabled/)).toBeTruthy();
    vi.useFakeTimers();
    // Re-render creates the compatible-editor timeout under the fake clock.
    cleanup();
    render(
      <CodeExecution.Provider value={false}>
        <CodeQuestion
          q={q}
          source=""
          change={change}
          disabled={false}
          testId={1}
        />
      </CodeExecution.Provider>,
    );
    act(() => {
      vi.advanceTimersByTime(10001);
    });
    vi.useRealTimers();
    fireEvent.change(screen.getByLabelText("Source code (compatible editor)"), {
      target: { value: "print(42)" },
    });
    expect(change).toHaveBeenCalledWith("print(42)");
    expect(api).not.toHaveBeenCalled();
    expect(
      screen.getByRole("button", { name: "Reset starter code" }),
    ).toBeTruthy();
  });
  it("aborts pending execution and discards output when execution is switched off", async () => {
    let finish: (value: unknown) => void = () => undefined;
    vi.spyOn(apiModule, "api").mockImplementation(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        }),
    );
    const q = newQuestion("coding");
    q.config = { language: { id: 71, name: "Python", version: "3.8.1" } };
    const props = {
      q,
      source: "print(42)",
      change: vi.fn(),
      disabled: false,
      testId: 1,
    };
    const { rerender } = render(
      <CodeExecution.Provider value={true}>
        <CodeQuestion {...props} />
      </CodeExecution.Provider>,
    );
    await userEvent.click(screen.getByRole("button", { name: "Run code" }));
    rerender(
      <CodeExecution.Provider value={false}>
        <CodeQuestion {...props} />
      </CodeExecution.Provider>,
    );
    await act(async () =>
      finish({ id: first, state: "finished", stdout: "42" }),
    );
    expect(screen.queryByLabelText("Run output")).toBeNull();
    expect(screen.queryByRole("button", { name: "Run code" })).toBeNull();
  });
  it("reads binary uploads through FileReader on older WebViews", async () => {
    const blob = new Blob(["upload bytes"]);
    Object.defineProperty(blob, "arrayBuffer", { value: undefined });
    const bytes = await blobBuffer(blob);
    expect(new TextDecoder().decode(bytes)).toBe("upload bytes");
  });
  it("enforces matching cardinality through non-drag controls", () => {
    const q = {
      ...newQuestion("matching"),
      config: {
        left: options,
        right: [{ id: "right", text: "Category" }],
        mode: "many_to_one" as const,
        shuffle: false,
      },
    };
    render(<Response q={q} />);
    fireEvent.click(screen.getByRole("button", { name: "Mercury" }));
    fireEvent.click(screen.getByRole("button", { name: "Category" }));
    fireEvent.click(screen.getByRole("button", { name: "Venus" }));
    fireEvent.click(screen.getByRole("button", { name: "Category" }));
    expect(
      JSON.parse(screen.getByTestId("value").textContent!).links,
    ).toHaveLength(2);
  });
  it("keeps dropdown controls in teacher student-layout review and all choices in the answer sheet", () => {
    const q = {
      ...newQuestion("dropdown"),
      config: { options },
      key: { selected: [first] },
    };
    const attempt = {
      id: "attempt",
      answers: { [q.id]: { kind: "dropdown", selected: [second] } },
      annotations: {},
    } as unknown as Attempt;
    const { rerender } = render(
      <ReadOnlyResponse attempt={attempt} question={q} studentLayout />,
    );
    expect(
      (
        screen.getByRole("button", {
          name: "Choose an answer",
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(true);
    expect(screen.queryByText("Correct answer")).toBeNull();
    rerender(<ReadOnlyResponse attempt={attempt} question={q} correct />);
    expect(screen.getByText("Correct answer")).toBeTruthy();
    expect(screen.getByText("Student selected")).toBeTruthy();
  });
  it("locks selection and hides editing tools in readonly responses", () => {
    render(
      <AdvancedResponse
        q={{ ...newQuestion("ordering"), config: { items: options } }}
        value={{ kind: "ordering", order: [second, first] }}
        onChange={vi.fn()}
        disabled
      />,
    );
    expect(screen.queryByRole("button", { name: /Move/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "Use this order" })).toBeNull();
  });
});
describe("drawing geometry and author changes", () => {
  it("erases the middle of long lines and shape edges without hitting their interiors", () => {
    const stroke = {
      id: first,
      tool: "line" as const,
      color: "black" as const,
      width: 3,
      points: [
        [0.1, 0.1],
        [0.9, 0.9],
      ] as [number, number][],
    };
    expect(strokeHit(stroke, [0.5, 0.5])).toBe(true);
    expect(strokeHit({ ...stroke, tool: "rectangle" }, [0.5, 0.1])).toBe(true);
    expect(strokeHit({ ...stroke, tool: "rectangle" }, [0.5, 0.5])).toBe(false);
    expect(strokeHit({ ...stroke, tool: "ellipse" }, [0.5, 0.1])).toBe(true);
  });
  it("draws and cancels strokes with a keyboard", async () => {
    render(<Response q={newQuestion("drawing")} />);
    const canvas = screen.getByRole("group", {
      name: "Student drawing canvas",
    });
    fireEvent.keyDown(canvas, { key: "Enter" });
    fireEvent.keyDown(canvas, { key: "ArrowRight" });
    fireEvent.keyDown(canvas, { key: "Enter" });
    expect(
      JSON.parse(screen.getByTestId("value").textContent!).strokes[0].points,
    ).toEqual([
      [0.5, 0.5],
      [0.51, 0.5],
    ]);
    fireEvent.keyDown(canvas, { key: "Enter" });
    fireEvent.keyDown(canvas, { key: "Escape" });
    expect(
      JSON.parse(screen.getByTestId("value").textContent!).strokes,
    ).toHaveLength(1);
  });
  it("removes stale table keys when a cell kind changes", async () => {
    const q = newQuestion("table"),
      cell = q.config!.cells![0];
    q.key = { values: { [cell.id]: { accepted: ["old"] } } };
    const change = vi.fn();
    render(<AdvancedQuestionEditor q={q} testId="1" change={change} />);
    await userEvent.selectOptions(
      screen.getAllByLabelText("Cell type")[0],
      "number",
    );
    expect(change.mock.lastCall?.[0].key.values[cell.id]).toBeUndefined();
  });
  it("keeps seeded order stable regardless of private author order", () => {
    expect(shuffled(options, "attempt")).toEqual(
      shuffled([...options].reverse(), "attempt"),
    );
    expect(
      responseSummary(
        { ...newQuestion("dropdown"), config: { options } },
        { kind: "dropdown", selected: [second] },
      ),
    ).toContain("Venus");
  });
});
