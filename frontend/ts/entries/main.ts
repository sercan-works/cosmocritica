/** Loaded on every page: htmx (CSP-safe config) and CSRF for fetch/htmx. */
import htmx from "htmx.org";
import { csrfToken } from "../lib/dom";

htmx.config.allowEval = false; // strict CSP: no eval / hx-on
htmx.config.includeIndicatorStyles = false; // no inline <style>
htmx.config.selfRequestsOnly = true;

document.body.addEventListener("htmx:configRequest", (event) => {
  (event as CustomEvent<{ headers: Record<string, string> }>).detail.headers["X-CSRFToken"] = csrfToken();
});

declare global {
  interface Window {
    htmx: typeof htmx;
  }
}
window.htmx = htmx;

// Page behaviours are split into chunks and loaded only where their markup is present.
const hero = document.querySelector<HTMLElement>("[data-hero]");
if (hero) {
  void import("../hero/index").then(({ initHero }) => initHero(hero));
} else if (document.querySelector("[data-chart-form]")) {
  void import("../forms/index").then(({ initChartForms }) => initChartForms(document));
}
const reading = document.querySelector<HTMLElement>("[data-reading]");
if (reading) {
  void import("../reading/index").then(({ initReading }) => initReading(reading));
}
const tarotForm = document.querySelector<HTMLFormElement>("[data-tarot-form]");
if (tarotForm) {
  void import("../tarot/deck").then(({ initDeck }) => initDeck(tarotForm));
}
const tarotReading = document.querySelector<HTMLElement>("[data-tarot-reading]");
if (tarotReading) {
  void import("../tarot/reveal").then(({ initReveal }) => initReveal(tarotReading));
}
const tarotAi = document.querySelector<HTMLElement>("[data-tarot-ai]");
if (tarotAi) {
  void import("../tarot/ai").then(({ initAi }) => initAi(tarotAi));
}
const assistant = document.querySelector<HTMLElement>("[data-assistant]");
if (assistant) {
  void import("../assistant/chat").then(({ initAssistant }) => initAssistant(assistant));
}
