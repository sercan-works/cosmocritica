/**
 * Natal reading page: the interpretation cards are <details> that open on click without
 * script. This adds the rest: a link to a card (#p-sun, a house's planet chips, a
 * shared URL) opens it, one button opens or closes them all, and printing shows every text.
 */

/** Open the card ``id`` points into, and any folded group around it. */
function openTo(id: string): void {
  const target = id ? document.getElementById(id) : null;
  let details = target?.closest<HTMLDetailsElement>("details") ?? null;
  while (details) {
    details.open = true;
    details = details.parentElement?.closest<HTMLDetailsElement>("details") ?? null;
  }
}

function openFromHash(): void {
  openTo(decodeURIComponent(window.location.hash.slice(1)));
}

export function initReading(root: HTMLElement): void {
  // Cards and the groups that fold some of them away open and close together.
  const cards = Array.from(root.querySelectorAll<HTMLDetailsElement>("details[data-card], details[data-more]"));
  if (!cards.length) return;

  openFromHash();
  window.addEventListener("hashchange", openFromHash);

  // Open before the browser scrolls, also when the hash is already the same.
  root.addEventListener("click", (event) => {
    const link = (event.target as Element).closest<HTMLAnchorElement>('a[href^="#"]');
    if (!link) return;
    openTo(decodeURIComponent(link.hash.slice(1)));
  });

  const button = root.querySelector<HTMLButtonElement>("[data-expand-all]");
  if (button) {
    const sync = (): void => {
      const allOpen = cards.every((card) => card.open);
      button.setAttribute("aria-pressed", String(allOpen));
      const label = allOpen ? button.dataset.closeLabel : button.dataset.openLabel;
      if (label) button.textContent = label;
    };
    button.hidden = false;
    button.addEventListener("click", () => {
      const open = !cards.every((card) => card.open);
      cards.forEach((card) => {
        card.open = open;
      });
      sync();
    });
    // "toggle" does not bubble; listen in the capture phase.
    root.addEventListener("toggle", sync, true);
    sync();
  }

  window.addEventListener("beforeprint", () => {
    cards.forEach((card) => {
      card.open = true;
    });
  });
}
