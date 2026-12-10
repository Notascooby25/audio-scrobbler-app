import { useEffect, useRef } from "react";

const FOCUSABLE_SELECTOR = [
  "a[href]",
  "button:not([disabled])",
  'input:not([disabled]):not([type="hidden"])',
  "select:not([disabled])",
  "textarea:not([disabled])",
  '[tabindex]:not([tabindex="-1"])',
].join(", ");

/**
 * Adds WCAG-compliant keyboard handling to any modal dialog element:
 * - Moves focus into the dialog on open and restores it to the opener on close
 * - Traps Tab / Shift+Tab inside focusable controls within the dialog
 * - Dismisses on Escape unless disabled (e.g. while submitting)
 */
export function useDialogAccessibility(
  dialogRef,
  { isOpen = true, onClose, disabled = false } = {}
) {
  const onCloseRef = useRef(onClose);
  const disabledRef = useRef(disabled);
  onCloseRef.current = onClose;
  disabledRef.current = disabled;

  useEffect(() => {
    if (!isOpen) return undefined;

    const opener = document.activeElement;
    const node = dialogRef.current;

    if (node && !node.contains(document.activeElement)) {
      const firstFocusable = node.querySelector(FOCUSABLE_SELECTOR);
      if (firstFocusable instanceof HTMLElement) {
        firstFocusable.focus();
      } else {
        node.focus();
      }
    }

    return () => {
      if (opener instanceof HTMLElement && opener.isConnected) {
        opener.focus();
      }
    };
  }, [isOpen, dialogRef]);

  useEffect(() => {
    if (!isOpen) return undefined;

    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        if (disabledRef.current) return;
        event.preventDefault();
        onCloseRef.current?.();
        return;
      }

      if (event.key !== "Tab") return;
      const node = dialogRef.current;
      if (!node) return;

      const focusables = Array.from(node.querySelectorAll(FOCUSABLE_SELECTOR)).filter((el) => {
        if (!(el instanceof HTMLElement) || el.hidden || el.closest("[hidden]")) return false;
        const style = window.getComputedStyle(el);
        return style.display !== "none" && style.visibility !== "hidden";
      });

      if (focusables.length === 0) {
        event.preventDefault();
        node.focus();
        return;
      }

      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      const active = document.activeElement;

      if (event.shiftKey) {
        if (active === first || active === node || !node.contains(active)) {
          event.preventDefault();
          last.focus();
        }
      } else if (active === last || !node.contains(active)) {
        event.preventDefault();
        first.focus();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen, dialogRef]);
}

export default function ModalDialog({
  isOpen = true,
  onClose,
  disabled = false,
  role = "dialog",
  ariaLabel,
  ariaLabelledBy,
  ariaDescribedBy,
  backdropClassName = "modal-backdrop",
  dialogClassName = "modal-dialog",
  backdropTestId,
  children,
}) {
  const dialogRef = useRef(null);
  useDialogAccessibility(dialogRef, { isOpen, onClose, disabled });

  if (!isOpen) return null;

  return (
    <div
      className={backdropClassName}
      data-testid={backdropTestId}
      onClick={(e) => {
        if (e.target === e.currentTarget && !disabled) {
          onClose?.();
        }
      }}
    >
      <div
        ref={dialogRef}
        className={dialogClassName}
        role={role}
        aria-modal="true"
        aria-label={ariaLabel}
        aria-labelledby={ariaLabelledBy}
        aria-describedby={ariaDescribedBy}
        tabIndex={-1}
        onClick={(e) => e.stopPropagation()}
      >
        {children}
      </div>
    </div>
  );
}
