/**
 * Reading page: on the owner's first look the cards lie face down and turn over one by one.
 * A click turns a card at once. With reduced motion they are simply shown. The flip itself
 * is a CSS transition (tarot.css); without script the cards are never face down.
 */

const FIRST_DELAY = 600;
const STEP = 450;

export function initReveal(root: HTMLElement): void {
  const cards = Array.from(root.querySelectorAll<HTMLElement>(".tarot-card.is-face-down"));
  if (!cards.length) return;
  const show = (card: HTMLElement) => card.classList.remove("is-face-down");
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    cards.forEach(show);
    return;
  }
  cards.forEach((card, i) => {
    window.setTimeout(() => show(card), FIRST_DELAY + i * STEP);
    card.addEventListener("click", (event) => {
      if (card.classList.contains("is-face-down")) {
        event.preventDefault();
        show(card);
      }
    });
  });
}
