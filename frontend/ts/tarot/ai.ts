/**
 * AI summary on the reading page. The form posts with fetch and the answer arrives as
 * server-sent events: `delta` pieces of text, then `done` (the whole text in paragraphs) or
 * `error` (a message; what was shown is dropped). Paragraphs are built with textContent, so
 * nothing the model writes becomes markup. Without script the form posts and the page reloads.
 */

type Payload = { ok?: boolean; text?: string; message?: string; paragraphs?: string[] };

function render(target: HTMLElement, paragraphs: string[]): void {
  target.replaceChildren(
    ...paragraphs.map((text) => {
      const p = document.createElement("p");
      p.textContent = text;
      return p;
    }),
  );
}

function split(text: string): string[] {
  return text
    .split(/\n{2,}/)
    .map((part) => part.trim())
    .filter(Boolean);
}

/** Parse one SSE block ("event: …\ndata: …"); null when it is not one of ours. */
function parseEvent(block: string): { kind: string; payload: Payload } | null {
  const kind = /^event: (.+)$/m.exec(block)?.[1];
  const data = /^data: (.+)$/m.exec(block)?.[1];
  if (!kind || !data) return null;
  try {
    return { kind, payload: JSON.parse(data) as Payload };
  } catch {
    return null;
  }
}

export function initAi(root: HTMLElement): void {
  const formEl = root.querySelector<HTMLFormElement>("[data-ai-form]");
  const outputEl = root.querySelector<HTMLElement>("[data-ai-output]");
  const errorEl = root.querySelector<HTMLElement>("[data-ai-error]");
  if (!formEl || !outputEl || !errorEl) return;
  const form: HTMLFormElement = formEl;
  const output: HTMLElement = outputEl;
  const error: HTMLElement = errorEl;
  const note = root.querySelector<HTMLElement>("[data-ai-note]");
  const button = form.querySelector<HTMLButtonElement>('button[type="submit"]');
  const label = button?.textContent ?? "";
  const failed = error.dataset.failed ?? "";

  function fail(message: string): void {
    output.hidden = true;
    output.classList.remove("is-streaming");
    output.replaceChildren();
    error.textContent = message || failed;
    error.hidden = false;
    form.hidden = false;
    if (button) {
      button.disabled = false;
      button.textContent = label;
    }
  }

  function finish(paragraphs: string[]): void {
    render(output, paragraphs);
    output.classList.remove("is-streaming");
    output.hidden = false;
    if (note) note.hidden = false;
    form.remove();
  }

  async function run(): Promise<void> {
    let response: Response;
    try {
      response = await fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        headers: { Accept: "text/event-stream, application/json" },
        credentials: "same-origin",
      });
    } catch {
      fail(failed);
      return;
    }
    const type = response.headers.get("Content-Type") ?? "";
    if (!type.startsWith("text/event-stream") || !response.body) {
      // Refused before any work (consent, limits, lock) or already written: a JSON answer.
      const data = (await response.json().catch(() => ({}))) as Payload;
      if (response.ok && data.paragraphs) finish(data.paragraphs);
      else fail(data.message ?? failed);
      return;
    }

    form.hidden = true;
    output.hidden = false;
    output.classList.add("is-streaming");
    let text = "";
    let buffer = "";
    let settled = false;
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    try {
      while (!settled) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += value;
        let end = buffer.indexOf("\n\n");
        while (end >= 0 && !settled) {
          const event = parseEvent(buffer.slice(0, end));
          buffer = buffer.slice(end + 2);
          end = buffer.indexOf("\n\n");
          if (!event) continue;
          if (event.kind === "delta") {
            text += event.payload.text ?? "";
            render(output, split(text));
          } else if (event.kind === "done") {
            finish(event.payload.paragraphs ?? split(text));
            settled = true;
          } else if (event.kind === "error") {
            fail(event.payload.text ?? failed);
            settled = true;
          }
        }
      }
    } catch {
      // The connection dropped; the server keeps a finished summary for the next visit.
    }
    if (!settled) fail(failed);
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!form.reportValidity()) return;
    error.hidden = true;
    if (button) {
      button.disabled = true;
      button.textContent = button.dataset.busy ?? label;
    }
    void run();
  });
}
