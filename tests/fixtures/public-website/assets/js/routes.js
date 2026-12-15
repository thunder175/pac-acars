// Illustrative routes, independent of the live flight schedule.
const routes = ["KCVG → PANC", "PANC → RJAA", "RJAA → KSEA"];
let current = 0;
document.getElementById("next").addEventListener("click", () => {
  current = (current + 1) % routes.length;
  document.getElementById("route").textContent = routes[current];
});
