// Apply a saved light/dark choice before the first paint (see src/lib/theme.ts).
// A file rather than an inline script, so the Content-Security-Policy can
// allow scripts from this site only.
try {
  var theme = localStorage.getItem("broadcastflow-theme");
  if (theme === "light" || theme === "dark") document.documentElement.dataset.theme = theme;
} catch {
  // Storage can be blocked (e.g. some private modes): keep the system theme.
}
