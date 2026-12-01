const NON_TEXT_INPUT_TYPES = new Set([
  "button",
  "checkbox",
  "color",
  "file",
  "hidden",
  "image",
  "radio",
  "range",
  "reset",
  "submit",
]);

/**
 * Returns true if the event target or active element is a text-editable form control.
 */
function isTextInputElement(el: EventTarget | null): boolean {
  if (!el || typeof el !== "object") return false;
  const element = el as Partial<HTMLElement & HTMLInputElement>;
  if (element.isContentEditable) return true;
  const tagName = element.tagName?.toUpperCase();
  if (!tagName) return false;
  if (tagName === "TEXTAREA" || tagName === "SELECT") return true;
  if (tagName === "INPUT") {
    const inputType = (element.type || "text").toLowerCase();
    return !NON_TEXT_INPUT_TYPES.has(inputType);
  }
  return false;
}

/**
 * Returns true when a KeyboardEvent originates from or while focused on a text input.
 */
export function isTextInputEvent(e: KeyboardEvent): boolean {
  return isTextInputElement(e.target) || isTextInputElement(document.activeElement);
}
