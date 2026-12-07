/**
 * One person's block: show the time / window fields that fit the chosen accuracy,
 * and hide the new-person fields while a saved person is selected.
 */
export function initPersonBlocks(root: ParentNode): void {
  root.querySelectorAll<HTMLElement>("[data-person-block]").forEach((block) => {
    if (block.dataset.bound) return;
    block.dataset.bound = "1";

    const radios = [...block.querySelectorAll<HTMLInputElement>("input[data-time-accuracy]")];
    const updateAccuracy = () => {
      const value = radios.find((r) => r.checked)?.value ?? "exact";
      block.querySelectorAll<HTMLElement>("[data-show-when]").forEach((el) => {
        el.hidden = !(el.dataset.showWhen ?? "").split(" ").includes(value);
      });
    };
    radios.forEach((r) => r.addEventListener("change", updateAccuracy));
    updateAccuracy();

    const saved = block.querySelector<HTMLSelectElement>("select[name$='saved']");
    const fresh = block.querySelector<HTMLElement>("[data-new-person]");
    if (saved && fresh) {
      const updateSaved = () => {
        fresh.hidden = saved.value !== "";
      };
      saved.addEventListener("change", updateSaved);
      updateSaved();
    }
  });
}
