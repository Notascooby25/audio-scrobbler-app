import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

const SRC = path.resolve(__dirname);

// Inline, non-modal popovers that sit next to their trigger. They use
// role="dialog" for a label only and must not trap focus or block the page.
const NON_MODAL_POPOVERS = new Set([
  "components/CalendarPicker.jsx",
  "components/DateRangeSelector.jsx",
]);

// The Retro Jukebox is a protected component (see AGENTS.md) and is left as is.
const PROTECTED_DIRS = ["components/jukebox/"];

function walk(dir) {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return walk(full);
    return /\.jsx$/.test(entry.name) && !/\.test\.jsx$/.test(entry.name) ? [full] : [];
  });
}

describe("every modal dialog uses the shared accessible dialog", () => {
  const files = walk(SRC)
    .map((full) => path.relative(SRC, full).split(path.sep).join("/"))
    .filter((rel) => !PROTECTED_DIRS.some((dir) => rel.startsWith(dir)));

  it("finds dialogs to check", () => {
    const withDialogs = files.filter((rel) =>
      /role=["'](alert)?dialog["']|<ModalDialog\b/.test(
        fs.readFileSync(path.join(SRC, rel), "utf-8")
      )
    );
    expect(withDialogs.length).toBeGreaterThan(10);
  });

  it.each(files)("%s", (rel) => {
    if (rel === "components/ModalDialog.jsx" || NON_MODAL_POPOVERS.has(rel)) return;
    const source = fs.readFileSync(path.join(SRC, rel), "utf-8");
    if (!/role=["'](alert)?dialog["']/.test(source)) return;
    expect(source, `${rel} renders a dialog without ModalDialog/useDialogAccessibility`).toMatch(
      /\bModalDialog\b|\buseDialogAccessibility\b/
    );
  });

  it("non-modal popovers stay non-modal", () => {
    for (const rel of NON_MODAL_POPOVERS) {
      const source = fs.readFileSync(path.join(SRC, rel), "utf-8");
      expect(source, rel).not.toMatch(/aria-modal/);
    }
  });
});
