(() => {
  const clean = s => (s || '').replace(/\s+/g, ' ').trim();
  const capture = () => ({
    type: 'page', url: location.href, title: document.title,
    text: clean(document.body?.innerText || '').slice(0, 30000),
    headings: [...document.querySelectorAll('h1,h2,h3,h4')].map(x => clean(x.innerText)).filter(Boolean).slice(0, 60),
    links: [...document.querySelectorAll('a[href]')].filter(a => a.innerText.trim()).slice(0, 80).map(a => ({text: clean(a.innerText).slice(0,100), url: a.href})),
    captured_at: new Date().toISOString()
  });
  browser.runtime.onMessage.addListener(msg => { if (msg?.type === 'NEXUS_CAPTURE') return Promise.resolve(capture()); });
})();
