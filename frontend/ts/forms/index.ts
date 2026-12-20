import { initAnchorForms } from "./anchor-form";
import { initCityAutocomplete } from "./city-autocomplete";
import { initMembers } from "./members";
import { initPersonBlocks } from "./person-block";

/** Bind every chart-form behaviour under ``root`` (safe to call again after a swap). */
export function initChartForms(root: ParentNode = document): void {
  initPersonBlocks(root);
  initCityAutocomplete(root);
  initMembers(root);
  initAnchorForms(root);
  root.querySelectorAll<HTMLFormElement>("form[data-chart-form]").forEach((form) => {
    if (form.dataset.submitBound) return;
    form.dataset.submitBound = "1";
    form.addEventListener("submit", () => {
      const button = form.querySelector<HTMLButtonElement>("[data-submit]");
      if (!button) return;
      button.disabled = true;
      button.dataset.label = button.textContent ?? "";
      if (button.dataset.busy) button.textContent = button.dataset.busy;
      // bfcache / back navigation: re-enable.
      window.addEventListener("pageshow", () => {
        button.disabled = false;
        button.textContent = button.dataset.label ?? "";
      }, { once: true });
    });
  });
}
