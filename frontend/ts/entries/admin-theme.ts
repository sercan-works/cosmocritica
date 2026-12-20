/** Admin theme form: stream every colour/font/radius change into the preview iframe. */
import { onReady, readJson } from "../lib/dom";

onReady(() => {
  const frame = document.getElementById("cc-theme-preview") as HTMLIFrameElement | null;
  if (!frame) return;
  const fonts = readJson<Record<string, string>>("cc-font-stacks") ?? {};
  const tracking = readJson<Record<string, string>>("cc-font-tracking") ?? {};
  const form = frame.closest("form") ?? document.querySelector("form");
  if (!form) return;
  const value = (name: string) => (form.querySelector(`[name="${name}"]`) as HTMLInputElement | null)?.value ?? "";

  const send = () => {
    const vars: Record<string, string> = {};
    for (const input of form.querySelectorAll<HTMLInputElement>("input[data-token]")) {
      vars[input.dataset.token!] = input.value;
    }
    const display = fonts[value("font_display")];
    const body = fonts[value("font_body")];
    if (display) vars["font-display"] = display;
    const displayTracking = tracking[value("font_display")];
    if (displayTracking) vars["display-tracking"] = displayTracking;
    if (body) vars["font-body"] = body;
    if (value("radius")) vars["radius"] = `${value("radius")}px`;
    if (value("glow_strength")) vars["glow-strength"] = value("glow_strength");
    const scheme = value("color_scheme") || "dark";
    frame.contentWindow?.postMessage(
      { type: "cc-theme-preview", vars, bodyClass: `scheme-${scheme} fx-${value("background_effect") || "none"}` },
      window.location.origin,
    );
  };

  form.addEventListener("input", send);
  form.addEventListener("change", send);
  frame.addEventListener("load", send);
});
