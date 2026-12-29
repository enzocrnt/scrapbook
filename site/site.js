'use strict';
const pick = os => {
  document.querySelectorAll('[data-os]').forEach(b => b.setAttribute('aria-pressed', b.dataset.os === os));
  document.querySelectorAll('[data-for]').forEach(e => { e.hidden = e.dataset.for !== os; });
  document.querySelectorAll('code[data-win]').forEach(c => { c.textContent = c.dataset[os]; });
};
document.addEventListener('click', async e => {
  const b = e.target.closest('button'); if (!b) return; if (b.dataset.os) return pick(b.dataset.os);
  try { await navigator.clipboard.writeText(b.previousElementSibling.textContent); b.textContent = 'Copied'; } catch { b.textContent = 'Select it'; }
  setTimeout(() => { b.textContent = 'Copy'; }, 1600);
});
pick(/Windows/.test(navigator.userAgent) ? 'win' : 'unix');
