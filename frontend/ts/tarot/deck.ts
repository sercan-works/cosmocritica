/**
 * Reading form: the visitor picks face-down cards from a fan.
 *
 * Without script the form posts without picks and the server deals the top cards of its
 * shuffle. With script, the fan positions picked (in order) go into the hidden "picks"
 * field; the server shuffles the deck when the form arrives and maps those positions onto
 * it, so the choice is the visitor's and the randomness stays on the server.
 */
import { gsap } from "gsap";

const DECK_SIZE = 78;
const SVG_NS = "http://www.w3.org/2000/svg";

interface Labels {
  group: string;
  card: string;
  status: string;
  done: string;
  missing: string;
  reshuffle: string;
  random: string;
}

function labels(deck: HTMLElement): Labels {
  const d = deck.dataset;
  return {
    group: d.labelGroup ?? "",
    card: d.labelCard ?? "%(n)s",
    status: d.labelStatus ?? "%(n)s / %(total)s",
    done: d.labelDone ?? "",
    missing: d.labelMissing ?? "",
    reshuffle: d.labelReshuffle ?? "",
    random: d.labelRandom ?? "",
  };
}

function fill(template: string, values: Record<string, number>): string {
  return template.replace(/%\((\w+)\)s/g, (_m, name: string) => String(values[name] ?? ""));
}

function cardBack(): HTMLSpanElement {
  const back = document.createElement("span");
  back.className = "tarot-card__back";
  back.setAttribute("aria-hidden", "true");
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 120 200");
  svg.setAttribute("focusable", "false");
  const use = document.createElementNS(SVG_NS, "use");
  use.setAttribute("href", "#tarot-back");
  svg.append(use);
  back.append(svg);
  return back;
}

function button(text: string): HTMLButtonElement {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "btn btn-ghost !py-2";
  b.textContent = text;
  return b;
}

export function initDeck(form: HTMLFormElement): void {
  const deck = form.querySelector<HTMLElement>("[data-tarot-deck]");
  const input = form.querySelector<HTMLInputElement>('input[name="picks"]');
  const submit = form.querySelector<HTMLButtonElement>("[data-submit]");
  if (!deck || !input || !submit) return;
  const count = Number(deck.dataset.count) || 1;
  const text = labels(deck);
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const picks: number[] = [];

  const status = document.createElement("p");
  status.className = "tarot-deck__status";
  status.setAttribute("aria-live", "polite");
  const fan = document.createElement("div");
  fan.className = "tarot-fan";
  fan.setAttribute("role", "group");
  fan.setAttribute("aria-label", text.group);
  const cards: HTMLButtonElement[] = [];
  for (let i = 0; i < DECK_SIZE; i++) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "tarot-fan__card";
    card.setAttribute("aria-pressed", "false");
    card.setAttribute("aria-label", fill(text.card, { n: i + 1 }));
    card.dataset.index = String(i);
    card.append(cardBack());
    cards.push(card);
  }
  fan.append(...cards);
  const tools = document.createElement("div");
  tools.className = "flex flex-wrap gap-2";
  const reshuffle = button(text.reshuffle);
  const random = button(text.random);
  tools.append(reshuffle, random);
  deck.append(status, fan, tools);
  deck.hidden = false;

  /** Fan angle of card ``i``: a wider arc on wider screens. */
  function angle(i: number): number {
    const width = fan.clientWidth || 320;
    const arc = Math.min(120, Math.max(70, width / 6));
    return -arc / 2 + (arc * i) / (DECK_SIZE - 1);
  }

  function place(animate: boolean): void {
    cards.forEach((card, i) => {
      const lifted = card.getAttribute("aria-pressed") === "true";
      const vars = { rotation: angle(i), y: lifted ? -18 : 0 };
      if (animate && !reduce) gsap.to(card, { ...vars, duration: 0.25, overwrite: true });
      else gsap.set(card, vars);
    });
  }

  function shuffle(): void {
    picks.length = 0;
    cards.forEach((card) => card.setAttribute("aria-pressed", "false"));
    update();
    if (reduce) {
      place(false);
      return;
    }
    gsap.set(cards, { rotation: 0, y: 0, x: () => gsap.utils.random(-14, 14) });
    gsap.to(cards, {
      rotation: (i: number) => angle(i),
      x: 0,
      duration: 0.9,
      ease: "power3.out",
      stagger: { each: 0.006, from: "center" },
    });
  }

  function update(): void {
    input!.value = picks.join(",");
    const full = picks.length === count;
    cards.forEach((card) => {
      card.disabled = full && card.getAttribute("aria-pressed") !== "true";
    });
    submit!.disabled = !full;
    status.textContent = full ? text.done : fill(text.status, { n: picks.length, total: count });
  }

  function toggle(card: HTMLButtonElement): void {
    const index = Number(card.dataset.index);
    const at = picks.indexOf(index);
    if (at >= 0) picks.splice(at, 1);
    else if (picks.length < count) picks.push(index);
    else return;
    card.setAttribute("aria-pressed", String(at < 0));
    update();
    place(true);
  }

  fan.addEventListener("click", (event) => {
    const card = (event.target as Element).closest<HTMLButtonElement>(".tarot-fan__card");
    if (card && !card.disabled) toggle(card);
  });
  reshuffle.addEventListener("click", shuffle);
  random.addEventListener("click", () => {
    const free = cards.filter((c) => c.getAttribute("aria-pressed") !== "true");
    while (picks.length < count && free.length) {
      const [card] = free.splice(Math.floor(Math.random() * free.length), 1);
      if (card) {
        picks.push(Number(card.dataset.index));
        card.setAttribute("aria-pressed", "true");
      }
    }
    update();
    place(true);
  });
  form.addEventListener("submit", (event) => {
    if (picks.length !== count) {
      event.preventDefault();
      status.textContent = text.missing;
      return;
    }
    submit.disabled = true;
    if (submit.dataset.busy) submit.textContent = submit.dataset.busy;
  });
  new ResizeObserver(() => place(false)).observe(fan);
  shuffle();
}
