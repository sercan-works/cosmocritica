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

// Chart forms (Human Design create pages, later the hero): loaded only where present.
if (document.querySelector("[data-chart-form]")) {
  void import("../forms/index").then(({ initChartForms }) => initChartForms(document));
}
