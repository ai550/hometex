// Loaded as a separate file because the server's Content-Security-Policy blocks inline scripts.
// It runs before the page paints so a saved light or dark theme applies without a flash.
try {
  const theme = localStorage.getItem('hometex-theme')
  if (theme === 'light' || theme === 'dark') document.documentElement.dataset.theme = theme
} catch {
  // Follow the system preference if storage is unavailable.
}
