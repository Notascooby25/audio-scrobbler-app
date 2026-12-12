import { useId, useRef } from "react";
import PropTypes from "prop-types";
import { useDialogAccessibility } from "../ModalDialog";

export default function ReportViewAllModal({ isOpen, title, items, onClose }) {
  const titleId = useId();
  const dialogRef = useRef(null);

  // Shared dialog behaviour: focus moves in on open and back to the opener
  // (the View all button) on close, Tab stays inside, Escape closes.
  useDialogAccessibility(dialogRef, { isOpen: Boolean(isOpen), onClose });

  if (!isOpen) return null;

  const handleBackdropClick = (event) => {
    if (event.target === event.currentTarget) {
      onClose?.();
    }
  };

  return (
    <div
      className="modal-backdrop"
      data-testid="report-viewall-backdrop"
      onClick={handleBackdropClick}
    >
      <div
        ref={dialogRef}
        className="modal-dialog report-viewall-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
      >
        <div className="report-viewall-header">
          <h3 id={titleId} className="report-viewall-title">
            {title}
          </h3>
          <button
            type="button"
            className="report-viewall-close"
            aria-label="Close dialog"
            onClick={onClose}
          >
            ✕
          </button>
        </div>
        <ul className="report-viewall-list" tabIndex={0} aria-labelledby={titleId}>
          {items.map((item, index) => (
            <li key={`${index}-${item}`} className="report-viewall-item">
              {item}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

ReportViewAllModal.propTypes = {
  isOpen: PropTypes.bool,
  title: PropTypes.string.isRequired,
  items: PropTypes.arrayOf(PropTypes.string).isRequired,
  onClose: PropTypes.func,
};
