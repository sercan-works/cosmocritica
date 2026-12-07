/**
 * Penta (3–5 people): the server renders all five blocks; optional empty ones are tucked
 * away behind "+ Kişi ekle". A hidden block is cleared, so the formset skips it as unchanged.
 */
const VALUE_INPUTS = "input[type=text], input[type=date], input[type=time], input[type=hidden][data-city-id]";

function isEmpty(member: HTMLElement): boolean {
  const filled = [...member.querySelectorAll<HTMLInputElement>(VALUE_INPUTS)].some((i) => i.value.trim() !== "");
  const saved = member.querySelector<HTMLSelectElement>("select[name$='saved']");
  return !filled && !saved?.value && !member.querySelector(".errorlist");
}

function clear(member: HTMLElement): void {
  member.querySelectorAll<HTMLInputElement>(VALUE_INPUTS).forEach((i) => (i.value = ""));
  member.querySelectorAll<HTMLInputElement>("input[type=checkbox]").forEach((i) => (i.checked = false));
  member.querySelectorAll<HTMLInputElement>("input[data-time-accuracy]").forEach((i) => {
    i.checked = i.value === "exact";
    i.dispatchEvent(new Event("change"));
  });
  member.querySelectorAll<HTMLSelectElement>("select").forEach((s) => {
    [...s.options].forEach((o) => (o.selected = o.defaultSelected));
    s.dispatchEvent(new Event("change"));
  });
}

export function initMembers(root: ParentNode): void {
  root.querySelectorAll<HTMLFormElement>("form[data-members]").forEach((form) => {
    if (form.dataset.bound) return;
    form.dataset.bound = "1";
    const optional = [...form.querySelectorAll<HTMLElement>("[data-member][data-optional]")];
    const add = form.querySelector<HTMLButtonElement>("[data-member-add]");
    if (!optional.length || !add) return;

    const sync = () => {
      add.hidden = !optional.some((m) => m.hidden);
    };
    optional.forEach((member) => {
      member.hidden = isEmpty(member);
      const remove = member.querySelector<HTMLButtonElement>("[data-member-remove]");
      if (remove) {
        remove.hidden = false;
        remove.addEventListener("click", () => {
          clear(member);
          member.hidden = true;
          sync();
          add.focus();
        });
      }
    });
    add.addEventListener("click", () => {
      const next = optional.find((m) => m.hidden);
      if (!next) return;
      next.hidden = false;
      next.querySelector<HTMLElement>("input:not([type=hidden]), select")?.focus();
      sync();
    });
    sync();
  });
}
