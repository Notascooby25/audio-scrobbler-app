import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import ModalDialog from "./ModalDialog";

afterEach(() => cleanup());

describe("ModalDialog", () => {
  it("renders accessible dialog attributes and closes on Escape", () => {
    const onClose = vi.fn();
    render(
      <ModalDialog isOpen onClose={onClose} ariaLabelledBy="dlg-title">
        <h2 id="dlg-title">Confirm action</h2>
        <button type="button">Cancel</button>
        <button type="button">Confirm</button>
      </ModalDialog>
    );

    const dialog = screen.getByRole("dialog", { name: "Confirm action" });
    expect(dialog).toHaveAttribute("aria-modal", "true");

    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("does not close on Escape or backdrop click when disabled", () => {
    const onClose = vi.fn();
    render(
      <ModalDialog isOpen onClose={onClose} disabled ariaLabel="Busy dialog" backdropTestId="bd">
        <button type="button">Close</button>
      </ModalDialog>
    );

    fireEvent.keyDown(document, { key: "Escape" });
    fireEvent.click(screen.getByTestId("bd"));
    expect(onClose).not.toHaveBeenCalled();
  });

  it("traps Tab and Shift+Tab inside the dialog", () => {
    render(
      <ModalDialog isOpen onClose={vi.fn()} ariaLabel="Trap test">
        <button type="button">First</button>
        <button type="button">Last</button>
      </ModalDialog>
    );

    const first = screen.getByRole("button", { name: "First" });
    const last = screen.getByRole("button", { name: "Last" });

    // jsdom sets offsetParent to null; define it for visibility check in focus trap
    Object.defineProperty(first, "offsetParent", { value: document.body, configurable: true });
    Object.defineProperty(last, "offsetParent", { value: document.body, configurable: true });

    last.focus();
    fireEvent.keyDown(document, { key: "Tab" });
    expect(document.activeElement).toBe(first);

    fireEvent.keyDown(document, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(last);
  });
});
