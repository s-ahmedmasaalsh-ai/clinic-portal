const prescriptionForm = document.querySelector("[data-prescription-form]");
if (prescriptionForm) {
    const lines = prescriptionForm.querySelector("[data-prescription-lines]");
    const add = prescriptionForm.querySelector("[data-add-medicine]");
    const max = Number(prescriptionForm.dataset.maxItems);
    let next = Math.max(...Array.from(lines.querySelectorAll("select"), (field) =>
        Number(field.name.split("-")[1]))) + 1;
    const syncButtons = () => {
        add.hidden = false;
        add.disabled = lines.children.length >= max;
        for (const button of lines.querySelectorAll("[data-remove-medicine]")) {
            button.hidden = false;
            button.disabled = lines.children.length <= 1;
        }
    };
    add.addEventListener("click", () => {
        if (lines.children.length >= max) return;
        const line = lines.firstElementChild.cloneNode(true);
        line.querySelectorAll(".field-errors").forEach((node) => node.remove());
        line.querySelectorAll(".form-field--invalid").forEach((node) => node.classList.remove("form-field--invalid"));
        const reindex = (value) => value.replace(/^items-\d+-/, `items-${next}-`);
        for (const field of line.querySelectorAll("input, select")) {
            field.name = reindex(field.name);
            field.id = reindex(field.id);
            field.value = field.tagName === "SELECT" ? "0" : "";
        }
        for (const label of line.querySelectorAll("label")) label.htmlFor = reindex(label.htmlFor);
        next += 1;
        lines.append(line);
        syncButtons();
        line.querySelector("select").focus();
    });
    lines.addEventListener("click", (event) => {
        if (!event.target.matches("[data-remove-medicine]") || lines.children.length <= 1) return;
        event.target.closest("[data-prescription-line]").remove();
        syncButtons();
        add.focus();
    });
    syncButtons();
}
