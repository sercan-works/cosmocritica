/** Inside the admin's preview iframe: apply token edits sent by the colour pickers. */
interface PreviewMessage {
  type: "cc-theme-preview";
  vars: Record<string, string>;
  bodyClass?: string;
}

const root = document.documentElement;

window.addEventListener("message", (event: MessageEvent<PreviewMessage>) => {
  if (event.origin !== window.location.origin || event.data?.type !== "cc-theme-preview") return;
  for (const [name, value] of Object.entries(event.data.vars)) {
    if (/^[a-z0-9_-]+$/.test(name)) root.style.setProperty(`--cc-${name}`, value);
  }
  if (event.data.bodyClass !== undefined) {
    for (const c of [...document.body.classList]) if (/^(fx|scheme)-/.test(c)) document.body.classList.remove(c);
    document.body.classList.add(...event.data.bodyClass.split(/\s+/).filter(Boolean));
  }
});
