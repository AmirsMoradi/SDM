let current = decodeURIComponent(location.pathname).replace(/^\//, "").replace(/\/install\.html$/i, "");
current = current.replaceAll("/", "\\");
document.getElementById("chromium-path").textContent = current;
document.getElementById("firefox-path").textContent = `${current}\\firefox`;
document.querySelectorAll("button[data-copy]").forEach((button) => {
  button.addEventListener("click", async () => {
    await navigator.clipboard.writeText(document.getElementById(button.dataset.copy).textContent);
    const original = button.textContent;
    button.textContent = "کپی شد";
    setTimeout(() => { button.textContent = original; }, 1500);
  });
});
