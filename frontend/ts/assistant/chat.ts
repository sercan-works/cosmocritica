/**
 * The assistant's chat. The form posts with fetch and the answer arrives as server-sent events:
 * `conversation` (the URLs of a conversation just started), `delta` (a piece of text), `tool`
 * (a tool started or finished), `reset` (the round is asked again: drop its text), then `done`
 * (the whole turn, rendered by the server) or `error`. Streaming text is shown with textContent;
 * the only markup inserted is the server's own rendered (sanitised) turn. Without script the
 * form posts and the page reloads with the answer.
 */

type Payload = {
  ok?: boolean;
  text?: string;
  message?: string;
  html?: string;
  url?: string;
  send_url?: string;
  id?: string;
  label?: string;
  state?: string;
};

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

function make<K extends keyof HTMLElementTagNameMap>(tag: K, className: string, text?: string): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

export function initAssistant(root: HTMLElement): void {
  const formEl = root.querySelector<HTMLFormElement>("[data-assistant-form]");
  const logEl = root.querySelector<HTMLElement>("[data-assistant-log]");
  const inputEl = root.querySelector<HTMLTextAreaElement>("[data-assistant-input]");
  const errorEl = root.querySelector<HTMLElement>("[data-assistant-error]");
  if (!formEl || !logEl || !inputEl || !errorEl) return;
  const form: HTMLFormElement = formEl;
  const log: HTMLElement = logEl;
  const input: HTMLTextAreaElement = inputEl;
  const error: HTMLElement = errorEl;
  const button = form.querySelector<HTMLButtonElement>('button[type="submit"]');
  const label = button?.textContent ?? "";
  const failed = error.dataset.failed ?? "";
  let busy = false;

  const scrollDown = (): void => {
    log.lastElementChild?.scrollIntoView({ block: "end", behavior: "smooth" });
  };
  if (log.querySelector("[data-turn]")) {
    log.lastElementChild?.scrollIntoView({ block: "end" });
  }

  function setBusy(on: boolean): void {
    busy = on;
    if (button) {
      button.disabled = on;
      button.textContent = on ? (button.dataset.busy ?? label) : label;
    }
  }

  function showError(message: string): void {
    error.textContent = message || failed;
    error.hidden = false;
  }

  function started(payload: Payload, prompt: string): void {
    if (payload.url) history.replaceState(null, "", payload.url);
    if (payload.send_url) form.action = payload.send_url;
    // Model, depth and the chart are chosen once: the follow-ups go without them.
    const meta = root.querySelector<HTMLElement>("[data-assistant-meta]");
    const picked = [...form.querySelectorAll<HTMLSelectElement>("[data-assistant-new] select")];
    if (meta && picked.length) {
      meta.textContent = picked.map((s) => s.selectedOptions[0]?.text ?? "").filter(Boolean).join(" · ");
      meta.hidden = false;
    }
    form.querySelectorAll("[data-assistant-new]").forEach((el) => el.remove());
    const title = root.querySelector<HTMLElement>("[data-assistant-title]");
    const short = prompt.length > 80 ? `${prompt.slice(0, 79)}…` : prompt;
    if (title) title.textContent = short;
    const list = document.querySelector<HTMLElement>(".assistant-list");
    if (list && payload.url) {
      list.querySelector("li:not(:has(a))")?.remove();
      const item = make("li", "");
      const link = make("a", "", short);
      link.href = payload.url;
      link.setAttribute("aria-current", "page");
      item.append(link);
      list.prepend(item);
    }
  }

  async function send(prompt: string): Promise<void> {
    const body = new FormData(form);
    let response: Response;
    try {
      response = await fetch(form.action, {
        method: "POST",
        body,
        headers: { Accept: "text/event-stream, application/json" },
        credentials: "same-origin",
      });
    } catch {
      showError(failed);
      return;
    }
    const type = response.headers.get("Content-Type") ?? "";
    if (!type.startsWith("text/event-stream") || !response.body) {
      // Refused before any work (limits, a turn already running): a JSON answer.
      const data = (await response.json().catch(() => ({}))) as Payload;
      showError(data.message ?? failed);
      return;
    }

    input.value = "";
    root.querySelector("[data-assistant-intro]")?.remove();
    const turn = make("article", "assistant-turn");
    const promptBox = make("div", "assistant-prompt");
    promptBox.append(make("p", "", prompt));
    const answer = make("div", "assistant-answer");
    turn.append(promptBox, answer);
    log.append(turn);
    scrollDown();

    let live: HTMLElement | null = null;
    const chips = new Map<string, HTMLElement>();
    const endText = (): void => {
      live?.classList.remove("is-streaming");
      live = null;
    };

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
          const { kind, payload } = event;
          if (kind === "conversation") {
            started(payload, prompt);
          } else if (kind === "delta") {
            if (!live) {
              live = make("div", "assistant-live is-streaming");
              answer.append(live);
            }
            live.textContent += payload.text ?? "";
          } else if (kind === "reset") {
            live?.remove();
            live = null;
          } else if (kind === "tool" && payload.id) {
            endText();
            let chip = chips.get(payload.id);
            if (!chip) {
              chip = make("p", "assistant-tool", payload.label ?? "");
              chips.set(payload.id, chip);
              answer.append(chip);
            }
            chip.classList.toggle("is-running", payload.state === "running");
            chip.classList.toggle("is-failed", payload.state === "error");
          } else if (kind === "done") {
            const template = document.createElement("template");
            template.innerHTML = (payload.html ?? "").trim(); // server-rendered, sanitised Markdown
            const fresh = template.content.firstElementChild;
            if (fresh) turn.replaceWith(fresh);
            else endText();
            settled = true;
          } else if (kind === "error") {
            endText();
            answer.append(make("p", "assistant-note", payload.message ?? failed));
            settled = true;
          }
          scrollDown();
        }
      }
    } catch {
      // The connection dropped; the server finishes the answer and keeps it for the next visit.
    }
    if (!settled) {
      endText();
      showError(failed);
    }
  }

  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      form.requestSubmit();
    }
  });

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (busy || !form.reportValidity()) return;
    const prompt = input.value.trim();
    if (!prompt) return;
    error.hidden = true;
    setBusy(true);
    void send(prompt).finally(() => {
      setBusy(false);
      input.focus();
    });
  });
}
