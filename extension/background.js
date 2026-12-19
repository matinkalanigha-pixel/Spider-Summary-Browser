const HOST = 'com.nexus_spider.bridge';
let port = null;
function connect() { try { if (!port) { port = browser.runtime.connectNative(HOST); port.onDisconnect.addListener(() => { port = null; }); } return port; } catch (_) { return null; } }
async function sendTab(tabId) {
  try {
    const page = await browser.tabs.sendMessage(tabId, {type: 'NEXUS_CAPTURE'});
    if (page?.text) connect()?.postMessage(page);
  } catch (_) { /* restricted browser pages cannot be captured */ }
}
browser.tabs.onActivated.addListener(info => sendTab(info.tabId));
browser.tabs.onUpdated.addListener((tabId, change, tab) => { if (change.status === 'complete' && tab.active) sendTab(tabId); });
browser.runtime.onStartup.addListener(async () => { const tabs = await browser.tabs.query({active:true,currentWindow:true}); if (tabs[0]) sendTab(tabs[0].id); });

browser.tabs.query({active:true,currentWindow:true}).then(tabs => { if (tabs[0]) sendTab(tabs[0].id); });
