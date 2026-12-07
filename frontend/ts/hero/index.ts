/**
 * Home-page hero: today's sky drawn with GSAP; submitting the form morphs it into the
 * visitor's own bodygraph without leaving the page. Without JavaScript the same form
 * posts normally and redirects to the chart page.
 */
import { gsap } from "gsap";
import { SplitText } from "gsap/SplitText";
import { drawIn, prefersReducedMotion, transitionTo } from "../bodygraph/animate";
import type { BodygraphState } from "../bodygraph/state";
import { initChartForms } from "../forms";
import { csrfToken, readJson } from "../lib/dom";

gsap.registerPlugin(SplitText);

interface TransitPayload {
  at_utc: string;
  valid_until: string;
  bodygraph: BodygraphState;
  activations: { body: string; gate: number; line: number }[];
  refresh_seconds: number;
}

interface Envelope {
  ok: boolean;
  code?: string;
  message?: string;
  chart?: { id: string; url: string; title: string; kind: string };
  bodygraph?: BodygraphState;
  html?: { summary?: string; form?: string };
}

const q = <T extends Element>(root: ParentNode, sel: string) => root.querySelector<T>(sel);

export function initHero(root: HTMLElement): void {
  const svg = q<SVGSVGElement>(root, "[data-bodygraph]");
  const panel = q<HTMLElement>(root, "[data-hero-panel]");
  const result = q<HTMLElement>(root, "[data-hero-result]");
  const error = q<HTMLElement>(root, "[data-hero-error]");
  const reset = q<HTMLButtonElement>(root, "[data-hero-reset]");
  const transitCaption = q<HTMLElement>(root, '[data-hero-caption="transit"]');
  const personalCaption = q<HTMLElement>(root, '[data-hero-caption="personal"]');
  if (!svg || !panel || !result || !error || !reset || !transitCaption || !personalCaption) return;

  let transit = readJson<TransitPayload>("hero-transit");
  let mode: "transit" | "personal" = "transit";
  let busy = false;
  const motion = !prefersReducedMotion();

  const restoreButton = (form: HTMLFormElement) => {
    const button = q<HTMLButtonElement>(form, "[data-submit]");
    if (!button) return;
    button.disabled = false;
    if (button.dataset.label) button.textContent = button.dataset.label;
  };

  const showError = (message: string) => {
    error.textContent = message || error.dataset.fallback || "";
    error.hidden = false;
  };

  const bindForm = (form: HTMLFormElement) => {
    initChartForms(panel);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      void submit(form);
    });
  };

  const swapForm = (html: string) => {
    const template = document.createElement("template");
    template.innerHTML = html.trim();
    const next = template.content.firstElementChild;
    if (!(next instanceof HTMLFormElement)) return;
    panel.replaceChildren(next);
    bindForm(next);
    q<HTMLElement>(next, ".has-error input, .has-error select, [data-fold] input")?.focus();
  };

  const showChart = async (data: Envelope) => {
    mode = "personal";
    root.dataset.mode = "personal";
    if (motion) await gsap.to(panel, { autoAlpha: 0, y: -14, duration: 0.35, ease: "power2.in" });
    panel.hidden = true;
    gsap.set(panel, { clearProps: "all" });
    transitCaption.hidden = true;
    personalCaption.hidden = false;
    result.innerHTML = data.html?.summary ?? "";
    result.hidden = false;
    reset.hidden = false;
    const morph = transitionTo(svg, data.bodygraph!, { duration: 0.9, stagger: 0.01 });
    if (motion) {
      const heading = q<HTMLElement>(result, "h2");
      const split = heading ? new SplitText(heading, { type: "words,chars" }) : null;
      const tl = gsap.timeline();
      if (split) {
        tl.from(split.chars, {
          opacity: 0,
          y: 16,
          duration: 0.5,
          ease: "power3.out",
          stagger: 0.03,
          onComplete: () => split.revert(),
        });
      }
      tl.from(result.querySelectorAll(".attr"), { opacity: 0, x: -10, duration: 0.4, stagger: 0.07 }, "-=0.2");
      tl.from(result.querySelectorAll("[data-full-chart], .notice"), { opacity: 0, y: 8, duration: 0.4 }, "-=0.1");
      tl.from(reset, { opacity: 0, duration: 0.3 }, "<");
    }
    result.focus({ preventScroll: true });
    await morph;
  };

  const backToTransit = async () => {
    mode = "transit";
    root.dataset.mode = "transit";
    result.hidden = true;
    result.replaceChildren();
    reset.hidden = true;
    error.hidden = true;
    personalCaption.hidden = true;
    transitCaption.hidden = false;
    panel.hidden = false;
    const form = q<HTMLFormElement>(panel, "form");
    if (form) restoreButton(form);
    if (motion) gsap.from(panel, { autoAlpha: 0, y: 14, duration: 0.45, ease: "power2.out" });
    q<HTMLInputElement>(panel, "input[name=name]")?.focus();
    if (transit) await transitionTo(svg, transit.bodygraph, { duration: 0.6 });
  };

  const submit = async (form: HTMLFormElement) => {
    if (busy) return;
    busy = true;
    error.hidden = true;
    let response: Response;
    let data: Envelope;
    try {
      response = await fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        headers: { Accept: "application/json", "X-CSRFToken": csrfToken() },
        credentials: "same-origin",
      });
      data = (await response.json()) as Envelope;
    } catch {
      busy = false;
      form.submit(); // network/parse trouble: fall back to the plain POST → redirect
      return;
    }
    busy = false;
    if (response.ok && data.ok && data.bodygraph) {
      await showChart(data);
    } else if (response.status === 422 && data.html?.form) {
      swapForm(data.html.form);
    } else {
      restoreButton(form);
      showError(data.message ?? "");
    }
  };

  const updateCaption = (next: TransitPayload) => {
    const time = q<HTMLTimeElement>(transitCaption, "[data-hero-time]");
    if (time) {
      time.dateTime = next.at_utc;
      const fmt = new Intl.DateTimeFormat(document.documentElement.lang || undefined, {
        day: "numeric",
        month: "long",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        timeZone: "UTC",
      });
      time.textContent = `${fmt.format(new Date(next.at_utc))} UTC`;
    }
    const list = q<HTMLElement>(transitCaption, "[data-transit-chips]");
    const urlTemplate = list?.dataset.gateUrl ?? "";
    list?.querySelectorAll<HTMLAnchorElement>("a[data-body-index]").forEach((link) => {
      const act = next.activations[Number(link.dataset.bodyIndex)];
      if (!act) return;
      const label = q<HTMLElement>(link, "[data-gate-line]");
      if (label) label.textContent = `${act.gate}.${act.line}`;
      if (urlTemplate) link.href = urlTemplate.replace("GATE", String(act.gate)).replace("LINE", String(act.line));
    });
  };

  const refreshTransit = async () => {
    const url = root.dataset.transitUrl;
    if (!url || document.hidden) return;
    try {
      const response = await fetch(url, { headers: { Accept: "application/json" } });
      if (!response.ok) return;
      const next = (await response.json()) as TransitPayload;
      if (transit && next.at_utc === transit.at_utc) return;
      transit = next;
      updateCaption(next);
      if (mode === "transit") await transitionTo(svg, next.bodygraph, { duration: 0.6 });
    } catch {
      /* offline: keep the current sky */
    }
  };

  // Intro: title words rise, the sky draws itself.
  if (motion) {
    const title = q<HTMLElement>(root, "[data-hero-title]");
    const split = title ? new SplitText(title, { type: "words" }) : null;
    const tl = gsap.timeline({ defaults: { ease: "power3.out" } });
    if (split) {
      tl.from(split.words, { opacity: 0, y: 22, duration: 0.8, stagger: 0.05, onComplete: () => split.revert() });
    }
    tl.from("[data-hero-lead]", { opacity: 0, y: 14, duration: 0.6 }, "-=0.5");
    tl.from(panel, { opacity: 0, y: 14, duration: 0.6, clearProps: "opacity,transform" }, "-=0.4");
    void drawIn(svg);
  }

  const form = q<HTMLFormElement>(panel, "form");
  if (form) bindForm(form);
  reset.addEventListener("click", () => void backToTransit());
  window.setInterval(() => void refreshTransit(), (transit?.refresh_seconds ?? 600) * 1000);
}
