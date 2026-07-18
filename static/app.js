document.addEventListener("DOMContentLoaded", () => {
  if (window.lucide) window.lucide.createIcons();

  const sidebar = document.querySelector("#sidebar");
  document.querySelectorAll("[data-sidebar-toggle]").forEach((button) => {
    button.addEventListener("click", () => sidebar?.classList.toggle("open"));
  });

  document.querySelectorAll("[data-dialog-open]").forEach((button) => {
    button.addEventListener("click", () => {
      const dialog = document.getElementById(button.dataset.dialogOpen);
      if (!dialog) return;
      if (button.dataset.doctorId) {
        dialog.querySelector("[data-booking-doctor]").value = button.dataset.doctorId;
        dialog.querySelector("[data-booking-slot]").value = button.dataset.slot;
        const formatted = new Date(button.dataset.slot).toLocaleString("kk-KZ", {
          day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
        });
        dialog.querySelector("[data-booking-summary]").textContent = `${button.dataset.doctorName} · ${formatted}`;
      }
      dialog.showModal();
      if (window.lucide) window.lucide.createIcons();
    });
  });

  document.querySelectorAll("[data-dialog-close]").forEach((button) => {
    button.addEventListener("click", () => button.closest("dialog")?.close());
  });

  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
  });

  setTimeout(() => {
    document.querySelectorAll(".flash-stack .flash, .auth-flashes .flash").forEach((item) => item.remove());
  }, 5000);
});
