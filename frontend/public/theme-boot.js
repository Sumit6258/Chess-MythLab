// Chess MythLab | Copyright © 2026 Sumit Suman. All rights reserved.
// Applies the saved theme before the page is first painted, so a light-theme
// reload never flashes dark. Dark is the default. Loaded as a plain script
// from this site's own origin, as the Content Security Policy requires.
(function () {
  try {
    if (window.localStorage.getItem("chess-mythlab-theme") === "light") {
      document.documentElement.setAttribute("data-theme", "light");
    }
  } catch (error) {
    // Storage blocked (private modes, strict settings): stay with the default.
  }
})();
