/**
 * Apply a state to a server-rendered bodygraph SVG by toggling classes — the same
 * classes the server renders, so markup with or without JS is identical. Knows
 * nothing about geometry: it only uses the data-* hooks.
 */
import type { BodygraphState, Token } from "./state";

const TOKEN_CLASS = /^c[12]-/;
const CENTER_STATES = ["is-defined", "is-undefined", "is-open"] as const;

export interface ApplyResult {
  /** Elements (half-channels, gate badges) that became active or changed colour. */
  activated: Element[];
  /** Elements that were active and are now inactive. */
  deactivated: Element[];
  centersChanged: Element[];
}

function setTokens(el: Element, tokens: readonly Token[]): "on" | "off" | "changed" | null {
  const before = [...el.classList].filter((c) => TOKEN_CLASS.test(c)).join(" ");
  const wasActive = el.classList.contains("is-active");
  for (const c of [...el.classList]) if (TOKEN_CLASS.test(c)) el.classList.remove(c);
  tokens.slice(0, 2).forEach((t, i) => el.classList.add(`c${i + 1}-${t}`));
  el.classList.toggle("is-active", tokens.length > 0);
  const after = [...el.classList].filter((c) => TOKEN_CLASS.test(c)).join(" ");
  if (!wasActive && tokens.length) return "on";
  if (wasActive && !tokens.length) return "off";
  return before !== after ? "changed" : null;
}

export function applyState(svg: Element, state: BodygraphState): ApplyResult {
  const result: ApplyResult = { activated: [], deactivated: [], centersChanged: [] };
  const track = (el: Element, change: ReturnType<typeof setTokens>) => {
    if (change === "on" || change === "changed") result.activated.push(el);
    else if (change === "off") result.deactivated.push(el);
  };

  for (const el of svg.querySelectorAll("[data-half]")) {
    track(el, setTokens(el, state.gates[(el as HTMLElement).dataset.gate ?? ""] ?? []));
  }
  for (const el of svg.querySelectorAll(".bg-gate[data-gate]")) {
    track(el, setTokens(el, state.gates[(el as HTMLElement).dataset.gate ?? ""] ?? []));
  }
  const defined = new Set(state.channels);
  for (const el of svg.querySelectorAll("[data-channel]")) {
    el.classList.toggle("is-defined", defined.has((el as HTMLElement).dataset.channel ?? ""));
  }
  for (const el of svg.querySelectorAll("[data-center]")) {
    const next = `is-${state.centers[(el as HTMLElement).dataset.center ?? ""] ?? "open"}`;
    if (!el.classList.contains(next)) {
      el.classList.remove(...CENTER_STATES);
      el.classList.add(next);
      result.centersChanged.push(el);
    }
  }
  return result;
}

/** Highlight a gate or channel (e.g. while hovering its row in a list). */
export function highlight(svg: Element, selector: { gate?: number; channel?: string } | null): void {
  for (const el of svg.querySelectorAll(".is-highlight")) el.classList.remove("is-highlight");
  if (!selector) return;
  if (selector.gate !== undefined) {
    svg.querySelector(`.bg-gate[data-gate="${selector.gate}"]`)?.classList.add("is-highlight");
  }
  if (selector.channel) {
    svg.querySelector(`[data-channel="${selector.channel}"]`)?.classList.add("is-highlight");
  }
}
