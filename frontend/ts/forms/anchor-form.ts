/**
 * The rising-sign finder's "add a memory" form: show only the fields the chosen
 * relation needs (a mark or a part of the day, a second mark for "between", a clock
 * time for "clock", the channel for news). Without JavaScript every field shows and
 * the server ignores the unused ones.
 */
export function initAnchorForms(root: ParentNode): void {
  root.querySelectorAll<HTMLFormElement>("form[data-anchor-form]").forEach((form) => {
    if (form.dataset.anchorBound) return;
    form.dataset.anchorBound = "1";

    const control = (name: string) =>
      form.querySelector<HTMLInputElement | HTMLSelectElement>(`[name="${name}"]`);
    const show = (name: string, visible: boolean) => {
      const field = control(name)?.closest<HTMLElement>(".field");
      if (field) field.hidden = !visible;
    };
    const value = (name: string) => control(name)?.value ?? "";

    const update = () => {
      const relation = value("relation");
      const during = relation === "during";
      const between = relation === "between";
      show("mark", !during);
      show("clock", !during && value("mark") === "clock");
      show("until", between);
      show("until_clock", between && value("until") === "clock");
      show("day_part", during);
      show("channel", value("moment") === "news");
    };
    form.addEventListener("change", update);
    update();
  });
}
