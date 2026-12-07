/** /dev/bodygraph/ — exercise applyState / transitions against sample states. */
import { applyState } from "../bodygraph/apply";
import { drawIn, transitionTo } from "../bodygraph/animate";
import { EMPTY_STATE, type BodygraphState } from "../bodygraph/state";
import { onReady, readJson } from "../lib/dom";

onReady(() => {
  const svg = document.querySelector("[data-bodygraph]");
  const states = readJson<Record<string, BodygraphState>>("bodygraph-states") ?? {};
  if (!svg) return;
  void drawIn(svg);
  for (const button of document.querySelectorAll<HTMLButtonElement>("[data-state-key]")) {
    button.addEventListener("click", () => {
      const key = button.dataset.stateKey ?? "";
      const target = key === "empty" ? EMPTY_STATE : states[key];
      if (!target) return;
      const animated = document.querySelector<HTMLInputElement>("#animate")?.checked ?? true;
      if (animated) void transitionTo(svg, target);
      else applyState(svg, target);
      document.querySelector("[data-current]")!.textContent = key;
    });
  }
});
