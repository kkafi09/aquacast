(function () {
  var m = window.matchMedia("(prefers-color-scheme: dark)");
  var apply = function () {
    document.documentElement.classList.toggle("dark", m.matches);
  };
  apply();
  m.addEventListener("change", apply);
})();
