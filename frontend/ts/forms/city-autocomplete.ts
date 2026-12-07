/**
 * Birth-place combobox over /api/v1/geo/cities/. Picking a result fills the hidden city id;
 * typing again clears it, so the server never trusts a stale id. Without JS the server
 * resolves the typed text itself.
 */
interface City {
  id: number;
  label: string;
}

const ENDPOINT = "/api/v1/geo/cities/";
let uid = 0;

export function initCityAutocomplete(root: ParentNode): void {
  root.querySelectorAll<HTMLElement>("[data-city-field]").forEach(setup);
}

function setup(field: HTMLElement): void {
  if (field.dataset.bound) return;
  field.dataset.bound = "1";
  const input = field.querySelector<HTMLInputElement>("[data-city-input]");
  const hidden = field.querySelector<HTMLInputElement>("[data-city-id]");
  const list = field.querySelector<HTMLUListElement>("[data-city-results]");
  if (!input || !hidden || !list) return;

  list.id ||= `city-results-${++uid}`;
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-controls", list.id);
  input.setAttribute("aria-expanded", "false");

  let results: City[] = [];
  let active = -1;
  let timer: number | undefined;
  let controller: AbortController | null = null;

  const close = () => {
    list.hidden = true;
    list.replaceChildren();
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
    active = -1;
  };

  const highlight = (index: number) => {
    active = index;
    list.querySelectorAll("li").forEach((li, i) => li.setAttribute("aria-selected", String(i === index)));
    const current = list.children[index] as HTMLElement | undefined;
    if (current) {
      input.setAttribute("aria-activedescendant", current.id);
      current.scrollIntoView({ block: "nearest" });
    }
  };

  const choose = (city: City) => {
    input.value = city.label;
    hidden.value = String(city.id);
    close();
    input.dispatchEvent(new CustomEvent("city:selected", { bubbles: true, detail: city }));
  };

  const render = () => {
    list.replaceChildren(
      ...results.map((city, i) => {
        const li = document.createElement("li");
        li.id = `${list.id}-${i}`;
        li.setAttribute("role", "option");
        li.setAttribute("aria-selected", "false");
        li.textContent = city.label;
        li.addEventListener("mousedown", (event) => {
          event.preventDefault(); // keep focus in the input
          choose(city);
        });
        return li;
      }),
    );
    const open = results.length > 0;
    list.hidden = !open;
    input.setAttribute("aria-expanded", String(open));
  };

  const search = async (query: string) => {
    controller?.abort();
    controller = new AbortController();
    try {
      const response = await fetch(`${ENDPOINT}?q=${encodeURIComponent(query)}`, {
        headers: { Accept: "application/json" },
        signal: controller.signal,
      });
      if (!response.ok) return;
      const data = (await response.json()) as { results: City[] };
      if (input.value.trim() !== query) return;
      results = data.results;
      active = -1;
      render();
    } catch {
      /* aborted or offline: the server-side fallback still resolves the text */
    }
  };

  input.addEventListener("input", () => {
    hidden.value = "";
    window.clearTimeout(timer);
    const query = input.value.trim();
    if (query.length < 2) {
      close();
      return;
    }
    timer = window.setTimeout(() => void search(query), 180);
  });

  input.addEventListener("keydown", (event) => {
    if (list.hidden) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      highlight((active + 1) % results.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      highlight((active - 1 + results.length) % results.length);
    } else if (event.key === "Enter") {
      const city = results[active];
      if (!city) return;
      event.preventDefault();
      choose(city);
    } else if (event.key === "Escape") {
      close();
    }
  });

  input.addEventListener("blur", () => window.setTimeout(close, 120));
}
