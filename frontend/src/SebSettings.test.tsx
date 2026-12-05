import { describe, it, expect } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import {
  configurationPayload,
  emptySebDraft,
  draftFromDelivery,
  SebDeliverySettings,
  SebConfigurationFields,
} from "./SebSettings";
import type { Delivery } from "./types";
const delivery = {
  id: "exam",
  title: "Example",
  seb_verification_mode: "config",
  seb_options: {
    settings: {},
    advanced: { enableZoomPage: false },
    allowed_urls: [],
    blocked_urls: [],
  },
  seb_config_revision: 3,
  seb_effective_settings: { startURL: "https://example.com/take/exam" },
  browser_keys: [],
  seb_required: true,
  ready: true,
  seb_locked: false,
  config_url: "/config",
} as unknown as Delivery;
describe("website SEB configuration", () => {
  it("defaults new teachers to Automatic without any key entry", () => {
    const draft = emptySebDraft();
    expect(configurationPayload(draft).seb_verification_mode).toBe("config");
    const html = renderToStaticMarkup(
      <SebConfigurationFields value={draft} onChange={() => {}} />,
    );
    expect(html).toContain("Automatic, no manual keys");
    expect(html).toContain("Advanced SEB settings");
    expect(html).toContain("Additional allowed website URLs");
  });
  it("hydrates saved advanced JSON and revision-backed delivery settings", () => {
    const draft = draftFromDelivery(delivery);
    expect(JSON.parse(draft.advancedText)).toEqual({ enableZoomPage: false });
    expect(draft.mode).toBe("config");
  });
  it("parses advanced overrides without flattening guided settings", () => {
    const draft = emptySebDraft();
    draft.options.settings.allowSpellCheck = false;
    draft.advancedText = '{"allowSpellCheck":true}';
    const payload = configurationPayload(draft);
    expect(payload.seb_options.settings.allowSpellCheck).toBe(false);
    expect(payload.seb_options.advanced).toEqual({ allowSpellCheck: true });
  });
  it("rejects malformed or non-object advanced JSON before submitting", () => {
    for (const advancedText of ["{", "[]", "null", "42", '"value"'])
      expect(() =>
        configurationPayload({ ...emptySebDraft(), advancedText }),
      ).toThrow();
  });
  it("normalizes website text lines only on submit", () => {
    const draft = emptySebDraft();
    draft.options.allowed_urls = [" https://reference.example/* ", ""];
    expect(configurationPayload(draft).seb_options.allowed_urls).toEqual([
      "https://reference.example/*",
    ]);
  });
  it("does not show a manual Browser Exam Key editor in Automatic mode", () => {
    const html = renderToStaticMarkup(
      <SebDeliverySettings
        delivery={delivery}
        onSaved={async () => {}}
        onPassword={() => {}}
      />,
    );
    expect(html).not.toContain("Browser Exam Keys, one per line");
    expect(html).toContain("Effective saved configuration");
    expect(html).toContain("Download saved .seb configuration");
  });
  it("shows the optional native key step only for Strict mode", () => {
    const html = renderToStaticMarkup(
      <SebDeliverySettings
        delivery={{ ...delivery, seb_verification_mode: "strict" }}
        onSaved={async () => {}}
        onPassword={() => {}}
      />,
    );
    expect(html).toContain("Browser Exam Keys, one per line");
    expect(html).toContain("Save approved keys");
  });
  it("locks the editor and password reset after a student starts", () => {
    const html = renderToStaticMarkup(
      <SebDeliverySettings
        delivery={{ ...delivery, seb_locked: true }}
        onSaved={async () => {}}
        onPassword={() => {}}
      />,
    );
    expect(html).toContain("Settings are locked");
    expect(html).toContain("fieldset disabled");
    expect(html).not.toContain(">Save SEB settings<");
  });
});
