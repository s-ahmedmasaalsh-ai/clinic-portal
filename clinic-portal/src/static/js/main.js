// Progressive enhancement only: all forms work without JavaScript.
// No scheduling or permission rules run in the browser (SDD 3.2).

document.addEventListener("DOMContentLoaded", () => {
    const slotInput = document.querySelector('input[name="scheduled_at"]');
    const slotButtons = document.querySelectorAll("[data-slot]");

    function markSelectedSlot() {
        if (!slotInput) return;
        slotButtons.forEach((button) => {
            const isSelected = button.dataset.slot === slotInput.value;
            button.classList.toggle("slot--selected", isSelected);
            button.classList.toggle("slot--free", !isSelected);
        });
    }

    slotButtons.forEach((button) => {
        button.addEventListener("click", () => {
            if (!slotInput) return;
            slotInput.value = button.dataset.slot;
            markSelectedSlot();
        });
    });

    if (slotInput) {
        slotInput.addEventListener("input", markSelectedSlot);
        markSelectedSlot();
    }

    document.querySelectorAll("select[data-autosubmit]").forEach((select) => {
        select.addEventListener("change", () => {
            if (select.form) select.form.submit();
        });
    });
});
