(() => {
  const toggle = document.getElementById('themeToggle');
  const menu = document.getElementById('menuToggle');
  const nav = document.getElementById('mainNav');

  if (localStorage.getItem('ept-theme') === 'dark') {
    document.body.classList.add('dark');
  }

  toggle?.addEventListener('click', () => {
    document.body.classList.toggle('dark');
    localStorage.setItem(
      'ept-theme',
      document.body.classList.contains('dark') ? 'dark' : 'light'
    );
  });

  menu?.addEventListener('click', () => {
    nav?.classList.toggle('open');
  });

  // Loading state feedback on major screening form submissions
  document.querySelectorAll('form[data-loading]').forEach((form) => {
    form.addEventListener('submit', () => {
      const btn = form.querySelector('button[type="submit"], button:not([type])');
      if (btn) {
        btn.disabled = true;
        btn.dataset.originalText = btn.textContent;
        btn.textContent = form.dataset.loading || 'Processing...';
      }
    });
  });
})();
