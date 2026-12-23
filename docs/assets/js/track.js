// Visitor tracking, the same contract as semantido.ai's lib/tracking.ts.
// This site is static, so the browser posts to hikarilabs.io, which stores the
// visit. No cookies: a random session id lives in sessionStorage and dies with
// the tab. Nothing is sent under Global Privacy Control or Do Not Track, or
// from a local preview.
(() => {
  const ENDPOINT = "https://hikarilabs.io/api/track";
  const HOST = "docs.semantido.ai";
  // Links to these carry the session id, so one visit across them is one session.
  const SISTERS = [
    "semantido.ai", "www.semantido.ai",
    "hikarilabs.io", "www.hikarilabs.io",
    "dragoscrintea.me", "www.dragoscrintea.me",
  ];
  const SESSION_KEY = "sm_sid";
  const FIRST_TOUCH_KEY = "sm_ft";
  const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

  if (location.hostname !== HOST) return;
  const disabled = navigator.globalPrivacyControl === true || navigator.doNotTrack === "1";

  const store = {
    get: (key) => { try { return sessionStorage.getItem(key); } catch { return null; } },
    set: (key, value) => { try { sessionStorage.setItem(key, value); } catch {} },
  };

  // A sister site handed over its session id: take it out of the address bar,
  // and keep it only if the visitor really came from that site.
  const here = new URL(location.href);
  const handed = here.searchParams.get("sid");
  if (handed) {
    here.searchParams.delete("sid");
    history.replaceState(history.state, "", here.toString());
    let from = "";
    try { from = new URL(document.referrer).host; } catch {}
    if (!disabled && SISTERS.includes(from) && UUID.test(handed)) store.set(SESSION_KEY, handed);
  }
  if (disabled) return;

  let sid = store.get(SESSION_KEY);
  if (!sid && window.crypto && crypto.randomUUID) {
    sid = crypto.randomUUID();
    store.set(SESSION_KEY, sid);
  }

  // The first campaign tags seen in this session, for attribution.
  function firstTouchUtm() {
    const saved = store.get(FIRST_TOUCH_KEY);
    if (saved) { try { return JSON.parse(saved); } catch {} }
    const utm = {};
    for (const key of ["source", "medium", "campaign", "term", "content"]) {
      const value = here.searchParams.get("utm_" + key);
      if (value) utm[key] = value.slice(0, 256);
    }
    if (!Object.keys(utm).length) return null;
    store.set(FIRST_TOUCH_KEY, JSON.stringify(utm));
    return utm;
  }

  function send(event, extra) {
    const body = JSON.stringify({
      event,
      path: location.pathname,
      referrer: null,
      sessionId: sid || null,
      utm: null,
      screenWidth: window.innerWidth,
      props: null,
      ...extra,
    });
    // text/plain keeps this a simple cross-origin request, with no preflight.
    const type = "text/plain;charset=UTF-8";
    try {
      if (navigator.sendBeacon(ENDPOINT, new Blob([body], { type }))) return;
    } catch {}
    fetch(ENDPOINT, {
      method: "POST", body, keepalive: true, mode: "no-cors", headers: { "content-type": type },
    }).catch(() => {});
  }

  send("pageview", { referrer: document.referrer || null, utm: firstTouchUtm() });

  // Capture phase, so links are decorated before the browser follows them.
  document.addEventListener("click", (event) => {
    const link = event.target.closest && event.target.closest("a[href]");
    if (!link || !link.host || link.host === location.host) return;
    if (SISTERS.includes(link.host) && sid) {
      const url = new URL(link.href);
      url.searchParams.set("sid", sid);
      link.href = url.toString();
    }
    send("outbound", { props: { href: link.href.split("?")[0].slice(0, 256) } });
  }, { capture: true });
})();
