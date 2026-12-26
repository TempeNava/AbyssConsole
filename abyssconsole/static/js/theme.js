// Runs before the page is drawn, so the chosen look does not flash in late.
window.applyLook = () => {
  const root = document.documentElement;
  for (const key of ['theme', 'accent', 'size', 'width']) {
    let value = null;
    try { value = localStorage.getItem(key); } catch { /* private window */ }
    if (value) root.dataset[key] = value; else delete root.dataset[key];
  }
};
window.applyLook();
