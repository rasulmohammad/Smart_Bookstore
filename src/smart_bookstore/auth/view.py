"""Auth (S1) screens as an HTML string: a guided biometric onboarding flow.

The markup and frontend JS for registration and face + voice login. JS calls the
controller through the shared bridge under the `auth` namespace
(`pywebview.api.auth.<method>`). Screen switching lives here in JS; Python only
returns result dicts.

Both registration and login share one sequential, four-stage flow (a `flow`
variable selects the wording and the final call). The guiding principle: prove
the hardware works before asking for a biometric capture.

1. **Camera setup** - pick a camera, show the live preview, and confirm it is
   producing frames *and* a face is in view. Only then is capture enabled.
2. **Photo** - capture the face on a cancellable 3-2-1 countdown, then review the
   still. The captured photo is held in memory for the whole session, so moving
   back and forth never loses it; the user can accept it or retake.
3. **Microphone setup** - pick a microphone and speak briefly to test it. A live
   level meter must register sound before the user can continue.
4. **Voice** - record a short clip with a live meter, cancellable at any point.
   A recording is **mandatory**: the user cannot continue without one.

Then a dedicated full-page **processing** screen runs the login/registration and
shows success (dashboard / "account created") or a clear error with retry/back.

Resilience notes:

- The bridge is injected asynchronously. All calls go through `callAuth`, which
  fails soft (never throws) if the bridge is not ready; a boot screen shows until
  `whoami` reports the real auth state. The UI is reconciled to the backend
  session, never the reverse.
- Login is single-flight and stale-safe: every attempt carries a `loginToken`.
  A late result for an old token is dropped, and a late success is logged back
  out so an abandoned attempt can never leave a live session.
- Every device loop (preview, face check, level meter), the countdown, and the
  recording are cancellable, and leaving a stage stops them and releases devices.

Both entry points render this: the integrated app (`smart_bookstore.__main__`)
and the standalone auth demo (`smart_bookstore.auth.app`).
"""

REGISTRATION_HTML = """
<!doctype html>
<html>
<head>
<meta charset="utf-8">
<style>
  :root {
    --font: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI",
      system-ui, Roboto, Helvetica, Arial, sans-serif;
    --brand-500: #3b82f6; --brand-600: #2563eb; --brand-700: #1d4ed8; --brand-800: #1e40af;
    --brand-grad: linear-gradient(150deg, #2563eb 0%, #1d4ed8 55%, #1e3a8a 100%);
    --ink-900: #0f172a; --ink-700: #334155; --ink-600: #475569; --ink-500: #64748b;
    --ink-400: #94a3b8;
    --line: #e2e8f0; --line-soft: #eef2f7; --bg: #f1f5f9; --card: #ffffff;
    --ok: #16a34a; --bad: #dc2626; --warn: #d97706;
    --radius: 18px; --radius-md: 14px; --radius-sm: 10px;
    --shadow-sm: 0 1px 2px rgba(15,23,42,.06), 0 1px 3px rgba(15,23,42,.08);
    --shadow-md: 0 6px 12px -4px rgba(15,23,42,.08), 0 16px 32px -12px rgba(15,23,42,.18);
  }
  * { box-sizing: border-box; }
  html, body { height: 100%; }
  body {
    margin: 0; font-family: var(--font); background: var(--bg); color: var(--ink-900);
    -webkit-font-smoothing: antialiased; font-size: 15px; line-height: 1.5;
    min-height: 100vh;
  }
  h1, h2, h3 { margin: 0; letter-spacing: -0.02em; }
  p { margin: 0; }

  /* ---- buttons ---- */
  .btn {
    appearance: none; border: 1px solid transparent; border-radius: var(--radius-sm);
    padding: 12px 18px; font-size: 15px; font-weight: 600; font-family: inherit;
    cursor: pointer; transition: background .15s, box-shadow .15s, border-color .15s, transform .05s;
    display: inline-flex; align-items: center; justify-content: center; gap: 8px;
  }
  .btn:active:not(:disabled) { transform: translateY(1px); }
  .btn:disabled { opacity: 0.5; cursor: default; }
  .btn-primary { background: var(--brand-600); color: #fff; box-shadow: var(--shadow-sm); width: 100%; }
  .btn-primary:hover:not(:disabled) { background: var(--brand-700); }
  .btn-ghost { background: #fff; color: var(--ink-700); border-color: var(--line); }
  .btn-ghost:hover:not(:disabled) { background: #f8fafc; border-color: #cbd5e1; }
  .btn-soft { background: #eff4ff; color: var(--brand-700); }
  .btn-soft:hover:not(:disabled) { background: #e2ebff; }
  .btn-white { background: #fff; color: var(--brand-700); }
  .btn-white:hover:not(:disabled) { background: #f1f5f9; }
  .btn-row { display: flex; gap: 10px; width: 100%; }
  .btn-row .btn { flex: 1; }
  .link-btn {
    background: none; border: none; color: var(--brand-600); font-weight: 600;
    font-family: inherit; font-size: 14px; cursor: pointer; padding: 4px; border-radius: 6px;
  }
  .link-btn:hover:not(:disabled) { color: var(--brand-700); text-decoration: underline; }

  input {
    width: 100%; padding: 12px 14px; font-size: 15px; font-family: inherit;
    border: 1px solid var(--line); border-radius: var(--radius-sm); background: #fff; color: var(--ink-900);
    transition: border-color .15s, box-shadow .15s;
  }
  input:focus { outline: none; border-color: var(--brand-500); box-shadow: 0 0 0 3px rgba(59,130,246,.18); }

  .hidden { display: none !important; }

  /* ---- layout: auth split-screen vs home ---- */
  #home-nav, #home-view { display: none; }
  body[data-view="home"] #auth-shell { display: none; }
  body[data-view="home"] #home-nav { display: flex; }
  body[data-view="home"] #home-view { display: block; }

  #auth-shell { display: flex; min-height: 100vh; }

  .brand-panel {
    flex: 0 0 42%; max-width: 520px; background: var(--brand-grad); color: #fff;
    padding: 40px 44px; display: flex; flex-direction: column; position: relative; overflow: hidden;
  }
  .brand-panel::after {
    content: ""; position: absolute; right: -120px; bottom: -140px; width: 360px; height: 360px;
    border-radius: 50%; background: radial-gradient(circle, rgba(255,255,255,.14), transparent 70%);
  }
  .brand-logo { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 18px; }
  .brand-logo svg { width: 24px; height: 24px; }
  .brand-hero { margin-top: auto; margin-bottom: auto; max-width: 420px; position: relative; z-index: 1; }
  .brand-hero h1 { font-size: 34px; line-height: 1.12; font-weight: 700; }
  .brand-hero p { margin-top: 16px; font-size: 15px; color: rgba(255,255,255,.82); }
  .brand-points { list-style: none; padding: 0; margin: 28px 0 0; display: flex; flex-direction: column; gap: 12px; }
  .brand-points li { display: flex; align-items: center; gap: 10px; font-size: 14px; color: rgba(255,255,255,.9); }
  .brand-points svg { width: 18px; height: 18px; flex: 0 0 auto; opacity: .95; }
  .brand-foot { margin-top: 24px; font-size: 12.5px; color: rgba(255,255,255,.6); position: relative; z-index: 1; }

  .auth-main {
    flex: 1; display: flex; align-items: center; justify-content: center;
    padding: 40px 32px; min-width: 0;
  }
  .auth-card {
    width: 100%; max-width: 440px; background: var(--card); border: 1px solid var(--line);
    border-radius: var(--radius); box-shadow: var(--shadow-md); padding: 34px 34px 30px;
    display: flex; flex-direction: column; align-items: center;
  }

  .auth-stepper { display: flex; align-items: center; gap: 10px; width: 100%; margin-bottom: 22px; }
  .auth-step { display: flex; align-items: center; gap: 8px; color: var(--ink-400); font-size: 13px; font-weight: 600; }
  .auth-step .step-num {
    width: 24px; height: 24px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
    background: #eef2f7; color: var(--ink-400); font-size: 13px; border: 1.5px solid var(--line);
  }
  .auth-step.current { color: var(--brand-700); }
  .auth-step.current .step-num { background: var(--brand-600); color: #fff; border-color: var(--brand-600); }
  .auth-step.done { color: var(--ok); }
  .auth-step.done .step-num { background: #dcfce7; color: var(--ok); border-color: #bbf7d0; }
  .step-line { flex: 1; height: 2px; background: var(--line); border-radius: 2px; }

  .screen { width: 100%; display: flex; flex-direction: column; align-items: center; gap: 14px; }
  .screen h1 { font-size: 23px; font-weight: 700; text-align: center; }
  .eyebrow { font-size: 12.5px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; color: var(--brand-600); }

  .status { min-height: 20px; font-size: 14px; color: var(--ink-500); max-width: 340px; text-align: center; }
  .error { color: var(--bad); }
  .check { color: var(--ok); font-weight: 600; }
  .row { display: flex; align-items: center; gap: 8px; font-size: 15px; color: var(--ink-700); }
  .count { font-size: 46px; font-weight: 700; min-height: 54px; color: var(--ink-900); }
  .step {
    font-size: 12px; color: var(--brand-700); background: #eff4ff; padding: 5px 12px;
    border-radius: 999px; font-weight: 700; letter-spacing: .02em;
  }
  .spinner {
    width: 44px; height: 44px; border: 4px solid var(--line); border-top-color: var(--brand-600);
    border-radius: 50%; animation: spin 0.9s linear infinite;
  }
  @keyframes spin { to { transform: rotate(360deg); } }

  .feed {
    width: 320px; height: 240px; border-radius: var(--radius-md); background: #0b1220;
    object-fit: cover; border: 1px solid var(--line);
    box-shadow: inset 0 0 0 1px rgba(255,255,255,.04);
  }

  /* Device selection controls */
  .device { width: 100%; max-width: 340px; display: flex; flex-direction: column; gap: 6px; }
  .device-row { display: flex; align-items: center; gap: 8px; }
  .device-row select {
    flex: 1; width: auto; padding: 9px 10px; font-size: 13px; font-family: inherit;
    border: 1px solid var(--line); border-radius: var(--radius-sm); background: #fff; color: var(--ink-700);
    cursor: pointer; text-overflow: ellipsis;
  }
  .device-row select:disabled { opacity: 0.5; cursor: default; }
  .device-row select:focus { outline: none; border-color: var(--brand-500); box-shadow: 0 0 0 3px rgba(59,130,246,.15); }
  .icon-btn {
    width: 38px; height: 38px; padding: 0; flex: 0 0 auto; font-size: 16px; line-height: 1;
    display: flex; align-items: center; justify-content: center; border: 1px solid var(--line);
    border-radius: var(--radius-sm); background: #fff; color: var(--ink-600); cursor: pointer; transition: background .15s;
  }
  .icon-btn:hover { background: #f8fafc; }
  .dot { flex: 0 0 auto; width: 10px; height: 10px; border-radius: 50%; background: #cbd5e1; }
  .dot.ok { background: var(--ok); }
  .dot.bad { background: var(--bad); }
  .dot.warn { background: var(--warn); animation: pulse 1s ease-in-out infinite; }
  @keyframes pulse { 50% { opacity: 0.35; } }
  .device-status { font-size: 12px; color: var(--ink-500); min-height: 16px; text-align: left; }
  .device-status.bad { color: var(--bad); }
  .facestatus { font-size: 13px; min-height: 18px; color: var(--ink-500); text-align: center; max-width: 340px; }
  .facestatus.ok { color: var(--ok); font-weight: 600; }
  .facestatus.bad { color: var(--bad); }
  .meter { width: 100%; max-width: 340px; height: 10px; border-radius: 5px; background: #e5eaf1; overflow: hidden; }
  .meter-bar { height: 100%; width: 0%; background: linear-gradient(90deg, var(--brand-500), var(--ok)); border-radius: 5px; transition: width 0.1s linear; }

  .auth-screen-buttons { width: 100%; display: flex; flex-direction: column; gap: 10px; align-items: center; }
  .auth-alt { font-size: 14px; color: var(--ink-500); text-align: center; margin-top: 4px; }

  /* ---- home navbar ---- */
  .home-nav {
    align-items: center; gap: 18px; padding: 0 28px; height: 66px; background: #fff;
    border-bottom: 1px solid var(--line); position: sticky; top: 0; z-index: 10;
  }
  .nav-brand { display: flex; align-items: center; gap: 9px; font-weight: 700; font-size: 17px; color: var(--ink-900); }
  .nav-brand svg { width: 22px; height: 22px; color: var(--brand-600); }
  .nav-links { display: flex; align-items: center; gap: 4px; margin-left: 10px; }
  .nav-link {
    padding: 8px 14px; border-radius: var(--radius-sm); font-size: 14px; font-weight: 600;
    color: var(--ink-500); text-decoration: none; cursor: pointer; transition: background .15s, color .15s;
  }
  .nav-link:hover:not(.disabled):not(.active) { background: #f1f5f9; color: var(--ink-700); }
  .nav-link.active { background: #eff4ff; color: var(--brand-700); }
  .nav-link.disabled { color: var(--ink-400); cursor: default; }
  .nav-link.disabled::after { content: "soon"; font-size: 9.5px; font-weight: 700; margin-left: 6px; color: var(--ink-400); background: #f1f5f9; padding: 1px 5px; border-radius: 999px; vertical-align: middle; }
  .nav-right { margin-left: auto; display: flex; align-items: center; gap: 14px; }
  .nav-user { display: flex; align-items: center; gap: 9px; }
  .nav-right .btn { white-space: nowrap; }
  .nav-avatar {
    width: 34px; height: 34px; border-radius: 50%; background: var(--brand-grad); color: #fff;
    display: flex; align-items: center; justify-content: center; font-size: 13px; font-weight: 700;
  }
  .nav-user-name { font-size: 14px; font-weight: 600; color: var(--ink-700); }

  /* ---- home content ---- */
  .home-inner { max-width: 1040px; margin: 0 auto; padding: 30px 28px 56px; }
  .home-greeting { font-size: 27px; font-weight: 700; display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
  .home-sub { margin-top: 6px; color: var(--ink-500); font-size: 15px; }
  .role-badge {
    font-size: 12px; font-weight: 700; color: var(--brand-700); background: #eff4ff;
    padding: 4px 10px; border-radius: 999px; letter-spacing: .01em;
  }
  .role-badge.vip { color: #92400e; background: #fef3c7; }

  .hero {
    margin-top: 22px; background: var(--brand-grad); color: #fff; border-radius: var(--radius);
    padding: 28px 30px; display: flex; align-items: center; gap: 24px; position: relative; overflow: hidden;
    box-shadow: var(--shadow-md);
  }
  .hero::after {
    content: ""; position: absolute; right: -80px; top: -90px; width: 280px; height: 280px;
    border-radius: 50%; background: radial-gradient(circle, rgba(255,255,255,.16), transparent 70%);
  }
  .hero-left { flex: 1; position: relative; z-index: 1; }
  .hero-eyebrow { font-size: 12.5px; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; color: rgba(255,255,255,.75); }
  .hero-title { font-size: 25px; font-weight: 700; margin-top: 6px; }
  .hero-text { margin-top: 8px; font-size: 14.5px; color: rgba(255,255,255,.85); max-width: 460px; }
  .hero-right { position: relative; z-index: 1; text-align: right; display: flex; flex-direction: column; align-items: flex-end; gap: 6px; }
  .hero-balance-label { font-size: 12.5px; color: rgba(255,255,255,.75); font-weight: 600; }
  .hero-balance { font-size: 32px; font-weight: 700; letter-spacing: -0.02em; }
  .hero-right .btn { margin-top: 6px; }

  .section-head { margin-top: 36px; display: flex; align-items: baseline; justify-content: space-between; gap: 12px; }
  .section-title { font-size: 19px; font-weight: 700; }
  .section-sub { margin-top: 4px; font-size: 13.5px; color: var(--ink-500); }

  .recs-grid { margin-top: 18px; display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; }
  .book-card {
    background: #fff; border: 1px solid var(--line); border-radius: var(--radius-md); overflow: hidden;
    display: flex; flex-direction: column; box-shadow: var(--shadow-sm);
    transition: box-shadow .18s, transform .18s, border-color .18s;
  }
  .book-card:hover { box-shadow: var(--shadow-md); transform: translateY(-3px); border-color: #dbe4f0; }
  .book-cover {
    height: 150px; display: flex; align-items: flex-end; padding: 14px; color: #fff; position: relative;
  }
  .book-cover.has-image { height: 220px; }
  .book-cover-img { display: block; width: 100%; object-fit: cover; object-position: top; }
  .book-cover-img[hidden] { display: none; }
  .book-cover .book-cover-img { position: absolute; inset: 0; height: 100%; }
  .book-rank {
    position: absolute; top: 12px; left: 12px; font-size: 11px; font-weight: 700; color: #fff;
    background: rgba(15,23,42,.35); padding: 3px 9px; border-radius: 999px; backdrop-filter: blur(2px);
  }
  .book-cover-title { font-size: 15px; font-weight: 700; line-height: 1.25; text-shadow: 0 1px 3px rgba(0,0,0,.25); }
  .book-body { padding: 14px 16px 16px; display: flex; flex-direction: column; gap: 6px; flex: 1; }
  .book-title { font-size: 15.5px; font-weight: 700; color: var(--ink-900); }
  .book-author { font-size: 13px; color: var(--ink-500); }
  .book-meta { display: flex; align-items: center; gap: 8px; margin-top: 2px; flex-wrap: wrap; }
  .book-rating { font-size: 12.5px; font-weight: 600; color: #b45309; display: flex; align-items: center; gap: 3px; }
  .book-tag { font-size: 11.5px; font-weight: 600; color: var(--ink-600); background: #f1f5f9; padding: 3px 9px; border-radius: 999px; }
  .book-foot { margin-top: auto; padding-top: 12px; display: flex; align-items: center; justify-content: space-between; }
  .book-price { font-size: 17px; font-weight: 700; color: var(--ink-900); }
  .book-foot .btn { padding: 8px 14px; font-size: 13.5px; }

  .cat-row { margin-top: 16px; display: flex; flex-wrap: wrap; gap: 10px; }
  .cat-chip {
    padding: 9px 16px; border-radius: 999px; background: #fff; border: 1px solid var(--line);
    font-size: 13.5px; font-weight: 600; color: var(--ink-700);
  }
  button.cat-chip { font-family: inherit; cursor: pointer; }
  button.cat-chip:hover { border-color: var(--brand-500); color: var(--brand-700); }
  #home-catalog-error:empty { display: none; }

  .empty-state {
    grid-column: 1 / -1; border: 1px dashed #cbd5e1; border-radius: var(--radius-md); background: #fff;
    padding: 34px 24px; text-align: center; color: var(--ink-500);
  }
  .empty-state .empty-title { font-weight: 700; color: var(--ink-700); font-size: 15px; margin-bottom: 4px; }
  .empty-state .empty-sub { font-size: 13.5px; }

  /* ---- SU: suspended accounts ---- */
  .nav-links button.nav-link { border: 0; background: transparent; font-family: inherit; }
  body:has(#screen-su-accounts:not(.hidden)) #nav-su-accounts { background: #eff4ff; color: var(--brand-700); }
  .su-head { display: flex; align-items: center; justify-content: space-between; gap: 16px; }
  #su-list { display: flex; flex-direction: column; gap: 12px; margin-top: 22px; }
  .su-row {
    display: flex; align-items: center; justify-content: space-between; gap: 20px;
    background: var(--card); border: 1px solid var(--line); border-radius: var(--radius-md);
    box-shadow: var(--shadow-sm); padding: 18px 20px;
  }
  .su-name { font-weight: 700; font-size: 16px; overflow-wrap: anywhere; }
  .su-meta { font-size: 13.5px; color: var(--ink-500); overflow-wrap: anywhere; }
  .su-action { display: flex; flex-direction: column; align-items: flex-end; gap: 6px; text-align: right; }
  .su-action .btn-primary { width: auto; }
  .su-hint { font-size: 12.5px; color: var(--ink-500); max-width: 230px; }
  .su-hint.ok { color: var(--ok); font-weight: 600; }
  body:has(#screen-su-notifications:not(.hidden)) #nav-su-notes { background: #eff4ff; color: var(--brand-700); }
  .nav-count {
    display: inline-block; min-width: 18px; margin-left: 6px; padding: 1px 6px;
    border-radius: 999px; background: var(--bad); color: #fff;
    font-size: 11px; font-weight: 700; text-align: center;
  }
  .su-banner {
    display: flex; align-items: center; justify-content: space-between; gap: 16px;
    margin: 0 0 18px; padding: 14px 18px; border-radius: var(--radius-md);
    background: #fffbeb; border: 1px solid #fde68a; color: #92400e; font-weight: 600;
  }
  .su-banner .btn { width: auto; }
  .auth-alt-admin { margin-top: 10px; }

  @media (max-width: 860px) {
    #auth-shell { flex-direction: column; }
    .brand-panel { flex: none; max-width: none; padding: 30px 28px; }
    .brand-hero { margin: 18px 0; }
    .brand-hero h1 { font-size: 26px; }
    .brand-points { margin-top: 18px; }
    .auth-main { padding: 28px 20px; }
    .recs-grid { grid-template-columns: 1fr; }
    .hero { flex-direction: column; align-items: flex-start; }
    .hero-right { text-align: left; align-items: flex-start; }
    .nav-links { display: none; }
  }
</style>
</head>
<body data-view="auth">

  <!-- ===== Home navbar (shown only in the home view) ===== -->
  <header id="home-nav" class="home-nav">
    <div class="nav-brand">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"></path><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"></path></svg>
      BookHub
    </div>
    <nav class="nav-links">
      <a id="catalog-nav-home" class="nav-link active">Home</a>
      <span id="catalog-nav-browse" class="nav-link disabled" title="Catalog browsing is not available in this build">Browse</span>
      <span class="nav-link disabled" title="The assistant is not available in this build">Assistant</span>
      <span id="balance-nav" class="nav-link disabled" title="The balance page is not available in this build">Balance</span>
      <button type="button" id="nav-su-accounts" class="nav-link hidden" onclick="openAccounts()">Accounts</button>
      <button type="button" id="nav-su-notes" class="nav-link hidden" onclick="openNotifications()">Notifications<span id="nav-su-count" class="nav-count hidden"></span></button>
    </nav>
    <div class="nav-right">
      <div class="nav-user">
        <span id="nav-avatar" class="nav-avatar">?</span>
        <span id="nav-user-name" class="nav-user-name"></span>
      </div>
      <button class="btn btn-ghost" onclick="signOut()">Sign out</button>
    </div>
  </header>

  <!-- ===== Auth split-screen shell (shown only in the auth view) ===== -->
  <div id="auth-shell">
    <aside class="brand-panel">
      <div class="brand-logo">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"></path><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"></path></svg>
        BookHub
      </div>
      <div class="brand-hero">
        <h1>Sign in with your face and voice.</h1>
        <p>No password needed. Your face and voice are both checked on this computer, and your biometric data never leaves the device.</p>
        <ul class="brand-points">
          <li><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path></svg>Data stays on this device</li>
          <li><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2l7 4v6c0 5-3.5 8-7 10-3.5-2-7-5-7-10V6z"></path></svg>Face and voice are both required</li>
          <li><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><path d="M12 8v4"></path><path d="M12 16h.01"></path></svg>Suspended accounts can only deposit</li>
        </ul>
      </div>
      <div class="brand-foot">Smart Bookstore &middot; GMI</div>
    </aside>

    <main class="auth-main">
      <div class="auth-card">
        <!-- Persistent two-phase indicator (face, then voice). Shown on capture screens. -->
        <div id="auth-stepper" class="auth-stepper hidden">
          <div id="step-face" class="auth-step"><span class="step-num">1</span><span class="step-label">Face recognition</span></div>
          <div class="step-line"></div>
          <div id="step-voice" class="auth-step"><span class="step-num">2</span><span class="step-label">Voice verification</span></div>
        </div>

        <div id="screen-boot" class="screen">
          <div class="spinner"></div>
          <div class="status">Starting&hellip;</div>
        </div>

        <div id="screen-login" class="screen hidden">
          <span class="eyebrow">Welcome back</span>
          <h1>Sign in to BookHub</h1>
          <div class="status">Authentication uses your face and voice together. Both checks are required.</div>
          <div class="auth-screen-buttons">
            <button class="btn btn-primary" onclick="startLogin()">Sign In with face &amp; voice</button>
          </div>
          <div class="auth-alt">New here? <button class="link-btn" onclick="startRegister()">Register with face and voice</button></div>
          <div class="auth-alt auth-alt-admin">Store admin? <button id="btn-admin" class="link-btn" onclick="openAdminLogin()">Sign in as Admin</button></div>
          <div id="login-status" class="status"></div>
        </div>

        <div id="screen-admin" class="screen hidden">
          <span class="eyebrow">Super-User</span>
          <h1>Admin sign-in</h1>
          <div class="status">The demo admin account signs in with a password. No face or voice is needed.</div>
          <form class="auth-screen-buttons" onsubmit="adminLogin(event)">
            <input id="admin-password" type="password" autocomplete="off"
                   placeholder="Password" aria-label="Admin password">
            <button id="btn-admin-login" type="submit" class="btn btn-primary">Sign in</button>
            <button type="button" class="btn btn-ghost" onclick="show('screen-login')">Back</button>
          </form>
          <div id="admin-status" class="status error" role="alert"></div>
        </div>

        <div id="screen-username" class="screen hidden">
          <h1>Choose a username</h1>
          <div class="status">This is the name your account will be created under.</div>
          <input id="username" placeholder="Username" autocomplete="off"
                 onkeydown="if (event.key === 'Enter') submitUsername()">
          <div class="auth-screen-buttons">
            <button id="btn-username" class="btn btn-primary" onclick="submitUsername()">Continue</button>
            <button class="btn btn-ghost" onclick="show('screen-login')">Back</button>
          </div>
          <div id="username-status" class="status error"></div>
        </div>

        <!-- Loading screen while cameras are found; the photo screen opens with one chosen -->
        <div id="screen-finding-camera" class="screen hidden">
          <div class="spinner"></div>
          <h1>Preparing your camera</h1>
          <div class="status">Finding your camera&hellip;</div>
        </div>

        <!-- Stage 1 (camera setup) + Stage 2 (photo capture + review) share this screen -->
        <div id="screen-photo" class="screen hidden">
          <div id="photo-step" class="step">Step 1 of 4 &middot; Camera</div>
          <h1 id="photo-title">Set up your camera</h1>
          <div id="photo-help" class="status">Pick your camera and center your face in the frame.</div>
          <div class="device" id="cam-device">
            <div class="device-row">
              <span id="cam-dot" class="dot"></span>
              <select id="cam-select" onchange="switchCamera()" disabled></select>
              <button class="icon-btn" onclick="refreshCameras()" title="Refresh camera list">&#x21bb;</button>
            </div>
            <div id="cam-device-status" class="device-status"></div>
          </div>
          <img id="feed" class="feed" alt="camera feed">
          <div id="count" class="count hidden"></div>
          <div id="face-status" class="facestatus"></div>
          <div class="auth-screen-buttons">
            <button id="btn-snap" class="btn btn-primary" onclick="startCountdown()" disabled>Take picture</button>
            <button id="btn-cancel-countdown" class="btn btn-ghost hidden" onclick="cancelCountdown()">Cancel</button>
            <div class="btn-row">
              <button id="btn-use" class="btn btn-primary hidden" onclick="usePhoto()">Use this photo</button>
              <button id="btn-retake" class="btn btn-ghost hidden" onclick="retakePhoto()">Retake</button>
            </div>
            <button id="btn-photo-back" class="btn btn-ghost" onclick="exitFlow()">Back</button>
          </div>
          <div id="camera-status" class="status error"></div>
        </div>

        <!-- Stage 3: microphone setup + verification -->
        <div id="screen-mic" class="screen hidden">
          <div class="step">Step 3 of 4 &middot; Microphone</div>
          <h1>Set up your microphone</h1>
          <div class="status">Pick your microphone and speak for a moment to test it.</div>
          <div class="device">
            <div class="device-row">
              <span id="mic-dot" class="dot"></span>
              <select id="mic-select" onchange="switchMic()" disabled></select>
              <button class="icon-btn" onclick="refreshMics()" title="Refresh microphone list">&#x21bb;</button>
            </div>
            <div id="mic-device-status" class="device-status"></div>
          </div>
          <div class="meter" title="Microphone input level"><div id="mic-meter-bar" class="meter-bar"></div></div>
          <div id="mic-test-status" class="status">Waiting for sound&hellip;</div>
          <div class="auth-screen-buttons">
            <button id="btn-mic-continue" class="btn btn-primary" onclick="enterVoice()" disabled>Continue</button>
            <button class="btn btn-ghost" onclick="showPhotoReview()">Back</button>
          </div>
        </div>

        <!-- Stage 4: voice recording -->
        <div id="screen-voice" class="screen hidden">
          <div class="step">Step 4 of 4 &middot; Voice</div>
          <h1>Record your voice</h1>
          <div class="status">Press record and keep talking until the countdown ends. A voice recording is required.</div>
          <div id="voice-mic-name" class="device-status"></div>
          <div class="meter" title="Microphone input level"><div id="voice-meter-bar" class="meter-bar"></div></div>
          <div id="voice-count" class="count hidden"></div>
          <div class="row"><span id="voice-state">Voice: not recorded</span></div>
          <div class="auth-screen-buttons">
            <button id="btn-record" class="btn btn-primary" onclick="recordVoice()">Record voice</button>
            <button id="btn-cancel-record" class="btn btn-ghost hidden" onclick="cancelRecording()">Cancel</button>
            <button id="btn-continue-voice" class="btn btn-primary" onclick="goProcessing()" disabled>Continue</button>
            <button id="btn-voice-back" class="btn btn-ghost" onclick="enterMicSetup()">Back</button>
          </div>
          <div id="voice-status" class="status"></div>
        </div>

        <div id="screen-suspended" class="screen hidden">
          <div class="eyebrow">Account suspended</div>
          <h1>Make a deposit</h1>
          <p id="susp-reason" class="status"></p>
          <div class="row">Balance <strong id="susp-balance"></strong></div>
          <p id="susp-hint" class="status"></p>
          <form class="auth-screen-buttons" onsubmit="depositSuspended(event)">
            <input id="susp-amount" inputmode="decimal" autocomplete="off"
                   placeholder="Amount in dollars" aria-label="Deposit amount in dollars">
            <p id="susp-status" class="status" role="status"></p>
            <button id="btn-deposit" type="submit" class="btn btn-primary">Deposit</button>
            <button type="button" class="btn btn-ghost" onclick="signOut()">Sign out</button>
          </form>
        </div>

        <div id="screen-processing" class="screen hidden">
          <div id="proc-spinner" class="spinner"></div>
          <h1 id="proc-title">Processing</h1>
          <div id="proc-msg" class="status">Saving and processing your information&hellip;</div>
          <div id="proc-actions" class="auth-screen-buttons hidden">
            <button id="proc-retry" class="btn btn-primary" onclick="retryFlow()">Try again</button>
            <button id="proc-back" class="btn btn-ghost" onclick="exitFlow()">Back to login</button>
          </div>
        </div>
      </div>
    </main>
  </div>

  <!-- ===== Home view (shown only after sign-in) ===== -->
  <div id="home-view">
    <div id="screen-dashboard" class="screen hidden">
      <div class="home-inner">
        <div class="welcome-row">
          <h1 class="home-greeting">Welcome back, <span id="home-name">reader</span><span id="home-role-badge" class="role-badge"></span></h1>
          <p class="home-sub">Here are today's picks, chosen from your purchases and the books you viewed.</p>
        </div>

        <div id="su-banner" class="su-banner hidden" role="status">
          <span id="su-banner-text"></span>
          <button type="button" class="btn btn-white" onclick="openNotifications()">Review</button>
        </div>

        <section class="hero">
          <div class="hero-left">
            <div class="hero-eyebrow">Your library</div>
            <div class="hero-title">Discover your next read</div>
            <p class="hero-text">Picks tuned to your activity, a catalog to explore, and your balance in one place.</p>
          </div>
          <div class="hero-right">
            <div class="hero-balance-label">Store balance</div>
            <div class="hero-balance" id="home-balance">$0.00</div>
            <button id="home-deposit" class="btn btn-white" disabled title="Deposits are not available in this build">Deposit</button>
          </div>
        </section>

        <div class="section-head">
          <div>
            <div class="section-title">Top Picks for You</div>
            <p class="section-sub">Personalized from your purchases and browsing history</p>
          </div>
        </div>
        <div id="recs" class="recs-grid"></div>
        <p id="home-catalog-error" class="status error" role="alert"></p>

        <div class="section-head">
          <div class="section-title">Browse by category</div>
        </div>
        <div id="categories" class="cat-row"></div>
      </div>
    </div>

    <div id="screen-su-accounts" class="screen hidden">
      <div class="home-inner" style="width:100%">
        <div class="su-head">
          <h1 class="home-greeting">Suspended accounts</h1>
          <button type="button" class="link-btn" onclick="enterHome()">Back to Home</button>
        </div>
        <p class="home-sub">An account can be reinstated when its balance is above $0.</p>
        <p id="su-status" class="status" role="status" style="max-width:none;text-align:left;margin-top:14px"></p>
        <div id="su-list"></div>
      </div>
    </div>

    <div id="screen-su-notifications" class="screen hidden">
      <div class="home-inner" style="width:100%">
        <div class="su-head">
          <h1 class="home-greeting">Notifications</h1>
          <button type="button" class="link-btn" onclick="enterHome()">Back to Home</button>
        </div>
        <p class="home-sub">These suspended accounts made a deposit and now have a balance above $0. Reinstate an account to give back full access.</p>
        <p id="notes-status" class="status" role="status" style="max-width:none;text-align:left;margin-top:14px"></p>
        <div id="notes-list" style="display:flex;flex-direction:column;gap:12px;margin-top:22px"></div>
      </div>
    </div>
  </div>

<script>
  let previewTimer = null;
  let previewFails = 0;
  let meterTimer = null;     // polls a level source (mic_level / recording_level)
  let meterFails = 0;
  let faceCheckTimer = null; // polls check_face while the camera is live
  let faceInFlight = false;
  let countdownTick = null;  // active photo countdown (for cancel)
  let loginToken = 0;
  let flow = null;           // 'login' or 'register': selects wording + final call
  let submitting = false;    // true while the processing screen is running
  let photoMode = 'live';    // 'live' | 'countdown' | 'review'
  let capturedPhoto = null;  // data URL of the captured face, kept across stages
  let cameraReady = false;   // the selected camera is open and delivering frames
  let faceReady = false;     // a face is visible (or face check is unavailable)
  let micAudioDetected = false;  // the test meter has registered sound
  let recordingActive = false;
  let clipSeconds = 6;        // clip length, fetched from the backend
  let voiceCountTick = null;  // active recording countdown (for cancel/cleanup)

  const MIC_DETECT_LEVEL = 0.06;  // level that counts as "the mic hears you"

  function el(id) { return document.getElementById(id); }

  function show(id) {
    for (const d of document.querySelectorAll('.screen')) d.classList.add('hidden');
    el(id).classList.remove('hidden');
    const signedIn = ['screen-dashboard', 'screen-su-accounts', 'screen-su-notifications'].includes(id);
    document.body.dataset.view = signedIn ? 'home' : 'auth';
    const homeLink = el('catalog-nav-home');
    if (homeLink) homeLink.classList.toggle('active', id === 'screen-dashboard');
    updateStepper(id);
  }

  // Highlight the face/voice phase on the capture screens; hide it elsewhere.
  function updateStepper(id) {
    const stepper = el('auth-stepper');
    if (!stepper) return;
    const facePhase = (id === 'screen-photo' || id === 'screen-finding-camera');
    const voicePhase = (id === 'screen-mic' || id === 'screen-voice');
    const verify = (id === 'screen-processing');
    stepper.classList.toggle('hidden', !(facePhase || voicePhase || verify));
    const f = el('step-face'), v = el('step-voice');
    if (f) f.className = 'auth-step' + (facePhase ? ' current' : (voicePhase || verify ? ' done' : ''));
    if (v) v.className = 'auth-step' + (voicePhase || verify ? ' current' : '');
  }

  // Bridge may not be ready yet; never throw out of a call.
  function authApi() {
    return (window.pywebview && window.pywebview.api && window.pywebview.api.auth) || null;
  }
  async function callAuth(method, ...args) {
    const api = authApi();
    if (!api) {
      return { ok: false, kind: 'bridge', error: 'The app is still starting. Please wait a moment.' };
    }
    try {
      return await api[method](...args);
    } catch (e) {
      return { ok: false, kind: 'bridge', error: 'Lost the connection to the app. Please try again.' };
    }
  }

  function withTimeout(promise, ms) {
    return Promise.race([
      promise,
      new Promise((resolve) => setTimeout(
        () => resolve({ ok: false, kind: 'timeout', error: 'This is taking longer than expected.' }), ms)),
    ]);
  }

  // ---- live camera preview ----
  function startPreview(feedId, statusId) {
    previewFails = 0;
    previewTimer = setInterval(async () => {
      const f = await callAuth('preview_frame');
      if (f.ok && f.frame) {
        el(feedId).src = 'data:image/jpeg;base64,' + f.frame;
        previewFails = 0;
      } else if (f.kind === 'bridge') {
        // transient; keep trying
      } else {
        previewFails += 1;
        if (previewFails >= 12) {  // ~1s of dropped frames: treat as lost
          stopPreview();
          stopFaceCheck();
          cameraReady = false; faceReady = false; updateSnapEnabled();
          setCamDot('bad', 'Lost the camera feed. It may be disconnected or in use. '
            + 'Pick another camera or press refresh.', true);
          setFaceStatus('bad', 'Camera feed lost.');
        }
      }
    }, 90);
  }
  function stopPreview() {
    if (previewTimer) { clearInterval(previewTimer); previewTimer = null; }
  }

  // ---- level meters (one at a time, mic setup or voice screen) ----
  function setBar(barId, frac) {
    el(barId).style.width = Math.round(Math.max(0, Math.min(1, frac)) * 100) + '%';
  }
  function startMeter(barId, method, opts) {
    stopMeter();
    meterFails = 0;
    opts = opts || {};
    let inFlight = false;
    meterTimer = setInterval(async () => {
      if (inFlight) return;  // don't stack calls if one tick runs long
      inFlight = true;
      const r = await callAuth(method);
      inFlight = false;
      if (r.ok) {
        setBar(barId, r.level || 0);
        meterFails = 0;
        if (opts.onLevel) opts.onLevel(r.level || 0);
      } else if (r.kind !== 'bridge') {
        meterFails += 1;
        if (meterFails >= 5) { stopMeter(); setBar(barId, 0); if (opts.onLost) opts.onLost(); }
      }
    }, 150);
  }
  function stopMeter() {
    if (meterTimer) { clearInterval(meterTimer); meterTimer = null; }
  }

  // ---- camera device selection ----
  function setCamDot(state, msg, bad) {
    el('cam-dot').className = 'dot ' + state;
    const s = el('cam-device-status');
    s.textContent = msg || '';
    s.classList.toggle('bad', !!bad);
  }

  async function refreshCameras() {
    stopPreview(); stopFaceCheck();
    el('feed').src = '';
    cameraReady = false; faceReady = false; updateSnapEnabled();
    el('cam-select').disabled = true;
    el('camera-status').textContent = '';
    setCamDot('', '');
    setFaceStatus('', '');
    show('screen-finding-camera');  // the user sees only a loading screen while we probe
    const res = await callAuth('list_cameras');
    show('screen-photo');
    const sel = el('cam-select');
    sel.innerHTML = '';
    if (!res.ok || !res.devices || res.devices.length === 0) {
      setCamDot('bad', 'No cameras detected. Connect a camera and press refresh.', true);
      setFaceStatus('bad', 'No camera available.');
      return;
    }
    for (const d of res.devices) {
      const opt = document.createElement('option');
      opt.value = d.index;
      opt.textContent = d.name + (d.available ? '' : ' (unavailable)');
      opt.disabled = !d.available;
      sel.appendChild(opt);
    }
    let target = res.devices.find(d => d.index === res.selected && d.available);
    if (!target) target = res.devices.find(d => d.available);
    if (!target) {
      sel.value = String(res.devices[0].index);
      sel.disabled = false;
      setCamDot('bad', 'No listed camera is usable. It may be in use by another app.', true);
      setFaceStatus('bad', 'No usable camera.');
      return;
    }
    sel.value = String(target.index);
    sel.disabled = false;
    await openSelectedCamera();
  }

  async function openSelectedCamera() {
    stopPreview(); stopFaceCheck();
    el('feed').src = '';
    cameraReady = false; faceReady = false; updateSnapEnabled();
    el('camera-status').textContent = '';
    setCamDot('warn', 'Starting camera\\u2026');
    const res = await callAuth('select_camera', parseInt(el('cam-select').value, 10));
    if (!res.ok) { setCamDot('bad', res.error, true); setFaceStatus('bad', 'Camera not available.'); return; }
    const opt = el('cam-select').selectedOptions[0];
    setCamDot('ok', 'Connected: ' + (opt ? opt.textContent : 'camera'));
    cameraReady = true;
    startPreview('feed', 'camera-status');
    startFaceCheck();
  }
  function switchCamera() { openSelectedCamera(); }

  // ---- Stage 1: face-in-frame verification ----
  function setFaceStatus(state, msg) {
    el('face-status').className = 'facestatus' + (state ? ' ' + state : '');
    el('face-status').textContent = msg || '';
  }
  function updateSnapEnabled() {
    el('btn-snap').disabled = !(cameraReady && faceReady);
  }
  function startFaceCheck() {
    stopFaceCheck();
    faceReady = false; faceInFlight = false;
    updateSnapEnabled();
    setFaceStatus('warn', 'Looking for your face\\u2026');
    faceCheckTimer = setInterval(async () => {
      if (photoMode !== 'live' || !previewTimer || faceInFlight) return;
      faceInFlight = true;
      const r = await callAuth('check_face');
      faceInFlight = false;
      if (!r.ok) return;  // no frame this tick; leave status as-is
      if (r.available === false) {
        faceReady = true;
        setFaceStatus('', 'Face check unavailable; you can still take the picture.');
      } else if (r.face) {
        faceReady = true;
        setFaceStatus('ok', 'Face detected. Ready to take the picture.');
      } else {
        faceReady = false;
        setFaceStatus('bad', 'No face detected. Center your face in the frame.');
      }
      updateSnapEnabled();
    }, 700);
  }
  function stopFaceCheck() {
    if (faceCheckTimer) { clearInterval(faceCheckTimer); faceCheckTimer = null; }
  }

  // ---- photo screen modes (live / countdown / review) ----
  function setPhotoMode(mode) {
    photoMode = mode;
    const live = mode === 'live', cd = mode === 'countdown', rv = mode === 'review';
    el('cam-device').classList.toggle('hidden', !live);
    el('photo-help').classList.toggle('hidden', !live);
    el('face-status').classList.toggle('hidden', !live);
    el('btn-snap').classList.toggle('hidden', !live);
    el('count').classList.toggle('hidden', !cd);
    el('btn-cancel-countdown').classList.toggle('hidden', !cd);
    el('btn-use').classList.toggle('hidden', !rv);
    el('btn-retake').classList.toggle('hidden', !rv);
    el('btn-photo-back').classList.toggle('hidden', cd);  // no Back mid-countdown
    if (live) { el('photo-step').textContent = 'Step 1 of 4 \\u00b7 Camera'; el('photo-title').textContent = 'Set up your camera'; }
    if (rv) { el('photo-step').textContent = 'Step 2 of 4 \\u00b7 Photo'; el('photo-title').textContent = 'Review your photo'; }
  }

  // ---- boot / reconcile UI to the real session ----
  async function init() {
    const who = await callAuth('whoami');
    if (who.ok && (who.authenticated || who.suspended)) { enterHome(who); }
    else { show('screen-login'); }
  }
  if (window.pywebview) { init(); }
  window.addEventListener('pywebviewready', init);

  // ---- flow entry points ----
  async function startLogin() {
    flow = 'login';
    loginToken += 1;            // start a fresh attempt context
    capturedPhoto = null;
    await callAuth('logout');   // clean slate: no stale session carries in
    await callAuth('reset');    // drop any held samples from a prior flow
    enterPhoto('login');
  }

  async function startRegister() {
    flow = 'register';
    capturedPhoto = null;
    await callAuth('reset');
    el('username').value = '';
    el('username-status').textContent = '';
    show('screen-username');
    el('username').focus();
  }

  async function submitUsername() {
    const btn = el('btn-username');
    btn.disabled = true;
    const res = await callAuth('set_username', el('username').value);
    btn.disabled = false;
    if (res.ok) { enterPhoto('register'); }
    else { el('username-status').textContent = res.error; }
  }

  // Leave the current flow and return to login. Clears the in-memory photo and
  // stops every device loop, countdown, and recording.
  async function exitFlow() {
    stopPreview(); stopFaceCheck(); stopMeter();
    if (countdownTick) { clearInterval(countdownTick); countdownTick = null; }
    capturedPhoto = null;
    submitting = false;
    await callAuth('cancel_recording');  // abort any in-flight recording
    await callAuth('reset');             // clear held samples + release devices
    if (flow === 'login') {
      loginToken += 1;                   // invalidate any in-flight attempt
      await callAuth('logout');
    }
    show('screen-login');
  }

  // ---- Stage 1 + 2: camera / photo ----
  function enterPhoto(which) {
    flow = which;
    if (capturedPhoto) { showPhotoReview(); return; }
    startCameraSetup();
  }

  async function startCameraSetup() {
    el('camera-status').textContent = '';
    setFaceStatus('warn', '');
    setPhotoMode('live');
    show('screen-finding-camera');
    stopMeter();                   // leaving a later stage, if we came from it
    await callAuth('close_mic');   // never hold the mic open during the photo step
    await refreshCameras();        // loading screen, then list + open the chosen camera
  }

  function startCountdown() {
    if (photoMode !== 'live' || el('btn-snap').disabled) return;
    stopFaceCheck();                // freeze the face status during capture
    setPhotoMode('countdown');
    let n = 3;
    el('count').textContent = n;
    countdownTick = setInterval(async () => {
      n -= 1;
      if (n > 0) { el('count').textContent = n; return; }
      clearInterval(countdownTick); countdownTick = null;
      el('count').textContent = '';
      stopPreview();                // stop live polling before we read the camera
      const res = await callAuth('capture_face');
      if (!res.ok) {
        el('camera-status').textContent = res.error || 'Could not capture the photo.';
        setPhotoMode('live');
        startPreview('feed', 'camera-status');
        startFaceCheck();
        return;
      }
      capturedPhoto = 'data:image/png;base64,' + res.frame;
      await callAuth('close_camera');
      showPhotoReview();
    }, 1000);
  }

  // Abort the countdown and return to the live camera, leaving no capture behind.
  function cancelCountdown() {
    if (countdownTick) { clearInterval(countdownTick); countdownTick = null; }
    el('count').textContent = '';
    setPhotoMode('live');
    if (!previewTimer) { startPreview('feed', 'camera-status'); }
    startFaceCheck();
  }

  function showPhotoReview() {
    stopMeter(); stopPreview(); stopFaceCheck();
    setPhotoMode('review');
    show('screen-photo');
    el('feed').src = capturedPhoto || '';
    el('camera-status').textContent = '';
  }

  function usePhoto() { enterMicSetup(); }

  // Retake reuses the camera already chosen for the first shot, so it does not
  // re-probe every device (which flashes each camera and is slow). The dropdown
  // still holds the prior selection; just reopen it and resume the live preview.
  async function retakePhoto() {
    capturedPhoto = null;
    el('camera-status').textContent = '';
    setFaceStatus('warn', '');
    setPhotoMode('live');
    show('screen-photo');
    await callAuth('close_mic');   // never hold the mic open during the photo step
    await openSelectedCamera();    // reopen the chosen camera; no re-probe
  }

  // ---- Stage 3: microphone setup + verification ----
  function enterMicSetup() {
    stopPreview(); stopFaceCheck();
    show('screen-mic');
    micAudioDetected = false;
    el('btn-mic-continue').disabled = true;
    setBar('mic-meter-bar', 0);
    refreshMics();
  }

  function setMicDot(state, msg, bad) {
    el('mic-dot').className = 'dot ' + state;
    const s = el('mic-device-status');
    s.textContent = msg || '';
    s.classList.toggle('bad', !!bad);
  }

  async function refreshMics() {
    stopMeter();
    setBar('mic-meter-bar', 0);
    micAudioDetected = false;
    el('btn-mic-continue').disabled = true;
    el('mic-select').disabled = true;
    el('mic-test-status').textContent = 'Waiting for sound\\u2026';
    el('mic-test-status').classList.remove('error');
    setMicDot('warn', 'Looking for microphones\\u2026');
    const res = await callAuth('list_microphones');
    const sel = el('mic-select');
    sel.innerHTML = '';
    if (!res.ok || !res.devices || res.devices.length === 0) {
      const msg = res.reason === 'no_audio'
        ? 'No microphone available. A voice recording is required to continue.'
        : 'No microphone detected. Connect one and press refresh.';
      setMicDot('bad', msg, true);
      el('mic-test-status').textContent = '';
      return;
    }
    for (const d of res.devices) {
      const opt = document.createElement('option');
      opt.value = d.index;
      opt.textContent = d.name + (d.available ? '' : ' (unavailable)');
      opt.disabled = !d.available;
      sel.appendChild(opt);
    }
    let target = res.devices.find(d => d.index === res.selected && d.available);
    if (!target) target = res.devices.find(d => d.available);
    if (!target) {
      sel.value = String(res.devices[0].index);
      sel.disabled = false;
      setMicDot('bad', 'No listed microphone is usable. It may be in use by another app.', true);
      el('mic-test-status').textContent = '';
      return;
    }
    sel.value = String(target.index);
    sel.disabled = false;
    await applySelectedMic();
  }

  async function applySelectedMic() {
    stopMeter();
    setBar('mic-meter-bar', 0);
    micAudioDetected = false;
    el('btn-mic-continue').disabled = true;
    el('mic-test-status').classList.remove('error');
    el('mic-test-status').textContent = 'Waiting for sound\\u2026';
    setMicDot('warn', 'Connecting microphone\\u2026');
    const res = await callAuth('select_microphone', parseInt(el('mic-select').value, 10));
    if (!res.ok) { setMicDot('bad', res.error, true); el('mic-test-status').textContent = ''; return; }
    const opt = el('mic-select').selectedOptions[0];
    setMicDot('ok', 'Selected: ' + (opt ? opt.textContent : 'microphone'));
    startMeter('mic-meter-bar', 'mic_level', { onLevel: onMicTestLevel, onLost: onMicLost });
  }
  function switchMic() { applySelectedMic(); }

  // Enable Continue only once the mic actually registers sound.
  function onMicTestLevel(level) {
    if (!micAudioDetected && level >= MIC_DETECT_LEVEL) {
      micAudioDetected = true;
      el('btn-mic-continue').disabled = false;
      el('mic-test-status').textContent = 'Microphone is working. You can continue.';
      setMicDot('ok', 'Microphone is picking up sound.');
    }
  }
  function onMicLost() {
    setMicDot('bad', 'Lost the microphone. Pick another device or press refresh.', true);
    el('btn-mic-continue').disabled = true;
    micAudioDetected = false;
  }

  // ---- Stage 4: voice recording ----
  async function enterVoice() {
    stopMeter();
    show('screen-voice');
    const s = await callAuth('voice_clip_seconds');
    if (s.ok && s.seconds) clipSeconds = s.seconds;
    const opt = el('mic-select').selectedOptions[0];
    el('voice-mic-name').textContent = 'Microphone: ' + (opt ? opt.textContent : 'selected device');
    el('voice-status').textContent = '';
    el('voice-status').classList.remove('error');
    el('btn-record').textContent = 'Record voice';
    el('btn-continue-voice').disabled = true;
    setVoiceState(false);
    setVoiceRecording(false);
    stopVoiceCountdown();
    setBar('voice-meter-bar', 0);
    startMeter('voice-meter-bar', 'mic_level', { onLost: voiceMeterLost });
  }

  // Count the recording seconds down on screen so the user knows how long to
  // keep talking. Purely cosmetic: the backend stops the clip after clipSeconds.
  function startVoiceCountdown() {
    stopVoiceCountdown();
    let n = clipSeconds;
    const c = el('voice-count');
    c.classList.remove('hidden');
    c.textContent = n;
    voiceCountTick = setInterval(() => {
      n -= 1;
      if (n > 0) { c.textContent = n; }
      else { c.textContent = ''; clearInterval(voiceCountTick); voiceCountTick = null; }
    }, 1000);
  }
  function stopVoiceCountdown() {
    if (voiceCountTick) { clearInterval(voiceCountTick); voiceCountTick = null; }
    el('voice-count').classList.add('hidden');
    el('voice-count').textContent = '';
  }

  function voiceMeterLost() {
    if (recordingActive) return;
    el('voice-status').classList.add('error');
    el('voice-status').textContent = 'Lost the microphone. Go back to microphone setup.';
  }

  function setVoiceState(done) {
    el('voice-state').innerHTML =
      done ? 'Voice: <span class="check">recorded \\u2713</span>' : 'Voice: not recorded';
  }

  // Toggle the recording UI: Record <-> Cancel, and lock navigation while active.
  function setVoiceRecording(on) {
    el('btn-record').classList.toggle('hidden', on);
    el('btn-cancel-record').classList.toggle('hidden', !on);
    el('btn-voice-back').disabled = on;
    if (on) {
      el('btn-continue-voice').disabled = true;
      el('voice-status').classList.remove('error');
      el('voice-status').textContent = 'Recording \\u2014 keep talking until the countdown ends\\u2026';
    }
  }

  async function recordVoice() {
    recordingActive = true;
    setVoiceRecording(true);
    startMeter('voice-meter-bar', 'recording_level', {});  // live level during the clip
    startVoiceCountdown();
    const res = await callAuth('capture_voice');
    stopVoiceCountdown();
    recordingActive = false;
    setVoiceRecording(false);
    startMeter('voice-meter-bar', 'mic_level', { onLost: voiceMeterLost });
    if (res.cancelled) {
      setVoiceState(false);
      el('voice-status').textContent = 'Recording cancelled. You can test again or record.';
      return;
    }
    if (res.ok && res.captured) {
      setVoiceState(true);
      el('voice-status').textContent = 'Voice recorded.';
      el('btn-record').textContent = 'Record again';
      el('btn-continue-voice').disabled = false;
    } else {
      setVoiceState(false);
      el('voice-status').classList.add('error');
      el('voice-status').textContent = res.error
        || 'No audio captured. Check your microphone and try again.';
      el('btn-continue-voice').disabled = true;
    }
  }

  async function cancelRecording() {
    await callAuth('cancel_recording');  // record loop aborts; recordVoice resets the UI
  }

  // ---- Stage 5: processing (dedicated full-page screen) ----
  async function goProcessing() {
    if (submitting) return;   // no duplicate submissions
    submitting = true;
    stopMeter();              // leave the voice step; stop sampling the mic
    el('proc-spinner').classList.remove('hidden');
    el('proc-actions').classList.add('hidden');
    el('proc-msg').classList.remove('error');
    el('proc-retry').classList.remove('hidden');
    el('proc-back').textContent = 'Back to login';
    if (flow === 'login') {
      el('proc-title').textContent = 'Signing you in';
      el('proc-msg').textContent = 'Checking your face and voice\\u2026';
    } else {
      el('proc-title').textContent = 'Creating your account';
      el('proc-msg').textContent = 'Saving and processing your information\\u2026';
    }
    show('screen-processing');
    try {
      if (flow === 'login') { await runLogin(); } else { await runRegister(); }
    } finally {
      submitting = false;
    }
  }

  async function runLogin() {
    const attempt = loginToken;
    const res = await withTimeout(callAuth('login_from_samples'), 20000);
    if (attempt !== loginToken) {
      // The user backed out. Drop this result; if it logged in on the backend,
      // undo it so an abandoned attempt leaves no live session.
      if (res.ok) { await callAuth('logout'); }
      return;
    }
    if (res.ok) { await enterHome(); return; }
    showProcessingError(res);
  }

  async function runRegister() {
    const res = await callAuth('complete_registration');
    if (res.ok) { showRegisterSuccess(); return; }
    showProcessingError(res);
  }

  function showProcessingError(res) {
    el('proc-spinner').classList.add('hidden');
    el('proc-msg').classList.add('error');
    el('proc-msg').textContent = res.error || 'Something went wrong. Please try again.';
    el('proc-actions').classList.remove('hidden');
    el('proc-retry').classList.remove('hidden');
  }

  function showRegisterSuccess() {
    el('proc-spinner').classList.add('hidden');
    el('proc-msg').classList.remove('error');
    el('proc-title').textContent = 'Account created';
    el('proc-msg').textContent = 'You can now sign in with your face and voice.';
    el('proc-actions').classList.remove('hidden');
    el('proc-retry').classList.add('hidden');       // nothing to retry
    el('proc-back').textContent = 'Continue to login';
  }

  // Retry a failed attempt: start over from camera setup of the same flow.
  async function retryFlow() {
    capturedPhoto = null;
    await callAuth('cancel_recording');
    enterPhoto(flow);
  }

  // ---- home (protected) ----
  const COVER_GRADS = [
    ['#6366f1', '#4338ca'], ['#0ea5e9', '#0369a1'], ['#10b981', '#047857'],
    ['#f59e0b', '#b45309'], ['#ec4899', '#be185d'], ['#8b5cf6', '#6d28d9'],
  ];
  function escapeHtml(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, (c) =>
      ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }
  function formatMoney(cents) {
    const n = Number(cents || 0);
    return (n < 0 ? '-$' : '$') + (Math.abs(n) / 100).toFixed(2);
  }
  function initials(name) {
    const parts = String(name || '').trim().split(/\\s+/).filter(Boolean);
    if (!parts.length) return '?';
    return (parts[0][0] + (parts[1] ? parts[1][0] : '')).toUpperCase();
  }
  function roleLabel(role) {
    return ({ VS: 'Visitor', RC: 'Member', VC: 'VIP Customer', SU: 'Admin' })[role] || 'Member';
  }

  function catalogApi() {
    return (window.pywebview && window.pywebview.api && window.pywebview.api.catalog) || null;
  }
  async function callCatalog(method, ...args) {
    const api = catalogApi();
    if (!api) return { ok: false };
    try { return await api[method](...args); } catch (e) { return { ok: false }; }
  }

  // Resolve the home view: real name, role, and balance from the backend session,
  // then the real (possibly empty) catalog recommendations.
  async function enterHome(who) {
    if (!who) who = await callAuth('whoami');
    if (who.ok && who.suspended) { renderSuspended(who); show('screen-suspended'); return; }
    if (!(who.ok && who.authenticated)) { show('screen-login'); return; }
    renderHome(who);
    show('screen-dashboard');
    loadRecommendations(who);
  }

  function renderHome(who) {
    const name = who.name ? who.name : ('user #' + who.user_id);
    el('home-name').textContent = name;
    el('nav-user-name').textContent = name;
    el('nav-avatar').textContent = initials(name);
    const badge = el('home-role-badge');
    badge.textContent = roleLabel(who.role);
    badge.classList.toggle('vip', who.role === 'VC');
    el('nav-su-accounts').classList.toggle('hidden', who.role !== 'SU');
    el('nav-su-notes').classList.toggle('hidden', who.role !== 'SU');
    el('home-balance').textContent = formatMoney(who.balance);
    // A Super-User cannot deposit; the finance summary is under Balance (issue #41).
    el('home-deposit').classList.toggle('hidden', who.role === 'SU');
    el('su-banner').classList.add('hidden');
    if (who.role === 'SU') refreshNotifications();
  }

  function bookCard(book, i) {
    const grad = COVER_GRADS[((book.book_id || i) % COVER_GRADS.length + COVER_GRADS.length) % COVER_GRADS.length];
    const rating = (book.avg_rating != null)
      ? '<span class="book-rating">&#9733; ' + Number(book.avg_rating).toFixed(1) + '</span>' : '';
    const cat = book.category ? '<span class="book-tag">' + escapeHtml(book.category) + '</span>' : '';
    const unavailable = el('catalog-details') ? '' : ' disabled title="Book details are not available in this build"';
    return '' +
      '<div class="book-card">' +
        '<div class="book-cover' + (book.cover_url ? ' has-image' : '') +
            '" style="background:linear-gradient(150deg,' + grad[0] + ',' + grad[1] + ')">' +
          (book.cover_url
            ? '<img class="book-cover-img" alt="" src="' + escapeHtml(book.cover_url) + '">' : '') +
          '<span class="book-rank">#' + (i + 1) + ' Pick</span>' +
          (book.cover_url
            ? '' : '<span class="book-cover-title">' + escapeHtml(book.title) + '</span>') +
        '</div>' +
        '<div class="book-body">' +
          '<div class="book-title">' + escapeHtml(book.title) + '</div>' +
          '<div class="book-author">by ' + escapeHtml(book.author) + '</div>' +
          '<div class="book-meta">' + rating + cat + '</div>' +
          '<div class="book-foot">' +
            '<span class="book-price">' + formatMoney(book.price_cents) + '</span>' +
            '<button type="button" class="btn btn-soft" data-catalog-book-id="' + escapeHtml(book.book_id) +
              '" aria-label="View details for ' + escapeHtml(book.title) + '"' + unavailable + '>View Details</button>' +
          '</div>' +
        '</div>' +
      '</div>';
  }

  async function loadRecommendations(who) {
    const recs = el('recs');
    el('home-catalog-error').textContent = '';
    recs.innerHTML = '<div class="empty-state"><div class="empty-sub">Loading recommendations&hellip;</div></div>';
    const user = { role: who.role, user_id: who.user_id };
    const r = await callCatalog('top_picks', user);
    const books = (r && r.ok && Array.isArray(r.books)) ? r.books : [];
    if (books.length) {
      recs.innerHTML = books.map(bookCard).join('');
    } else {
      recs.innerHTML =
        '<div class="empty-state">' +
          '<div class="empty-title">No recommendations yet</div>' +
          '<div class="empty-sub">Your personalized picks appear here once the catalog has books and you start browsing.</div>' +
        '</div>';
    }
    const c = await callCatalog('categories');
    const cats = (c && c.ok && Array.isArray(c.categories)) ? c.categories : [];
    const canBrowse = Boolean(el('screen-catalog'));
    el('categories').innerHTML = cats.length
      ? cats.map((cat) => {
          const label = escapeHtml(cat);
          return canBrowse
            ? '<button type="button" class="cat-chip" data-catalog-category="' + label + '">' + label + '</button>'
            : '<span class="cat-chip">' + label + '</span>';
        }).join('')
      : '<span class="cat-chip" style="color:var(--ink-400)">No categories yet</span>';
  }

  // ---- suspended account: deposit only (UC-08) ----
  function renderSuspended(who) {
    el('susp-reason').textContent = who.name + ', your account is suspended'
      + (who.reason ? ': ' + who.reason : '') + '.';
    el('susp-balance').textContent = formatMoney(who.balance);
    el('susp-hint').textContent = who.balance > 0
      ? 'Your balance is above $0. A super-user can now reinstate your account.'
      : 'A super-user can reinstate your account once your balance is above $0.';
    el('susp-amount').value = '';
    el('susp-status').textContent = '';
    el('susp-status').classList.remove('error');
  }

  async function depositSuspended(event) {
    event.preventDefault();
    const raw = el('susp-amount').value.trim();
    const status = el('susp-status');
    const fail = (message) => { status.classList.add('error'); status.textContent = message; };
    if (!/^\\d+(\\.\\d{1,2})?$/.test(raw) || Number(raw) <= 0) {
      fail('Enter an amount in dollars, such as 20 or 12.50.');
      return;
    }
    const cents = Math.round(Number(raw) * 100);
    el('btn-deposit').disabled = true;
    const res = await callAuth('deposit_while_suspended', cents);
    el('btn-deposit').disabled = false;
    if (!res.ok) { fail(res.error || 'The deposit did not go through. Please try again.'); return; }
    await enterHome();
    status.textContent = 'Deposited ' + formatMoney(cents) + '.';
  }

  // ---- SU: suspended accounts (UC-03) ----
  async function openAccounts(message) {
    show('screen-su-accounts');
    const status = el('su-status');
    const list = el('su-list');
    status.classList.remove('error');
    status.textContent = 'Loading\u2026';
    list.replaceChildren();
    refreshNotifications();
    const res = await callAuth('list_suspended');
    if (!res.ok) {
      status.classList.add('error');
      status.textContent = res.error || 'Could not load accounts.';
      return;
    }
    status.textContent = message || '';
    if (!res.accounts.length) {
      list.innerHTML = '<div class="empty-state"><div class="empty-title">No suspended accounts.</div></div>';
      return;
    }
    for (const account of res.accounts) list.append(accountRow(account));
  }

  function accountRow(account, onReinstated) {
    const eligible = account.balance > 0;
    const since = account.suspended_at
      ? ' \u00b7 since ' + new Date(account.suspended_at).toLocaleDateString() : '';
    const row = document.createElement('div');
    row.className = 'su-row';
    row.innerHTML =
      '<div>' +
        '<div class="su-name">' + escapeHtml(account.name) + '</div>' +
        '<div class="su-meta">' + escapeHtml(account.reason || 'No reason recorded') + since + '</div>' +
        '<div class="su-meta">Balance ' + formatMoney(account.balance) +
          ' \u00b7 Warnings ' + escapeHtml(account.warnings) + '</div>' +
      '</div>' +
      '<div class="su-action">' +
        '<button type="button" class="btn btn-primary">Reinstate account</button>' +
        '<div class="su-hint' + (eligible ? ' ok">Ready to reinstate'
          : '">Cannot reinstate until a deposit brings the balance above $0') + '</div>' +
      '</div>';
    const button = row.querySelector('button');
    button.disabled = !eligible;
    button.addEventListener('click', async () => {
      button.disabled = true;
      const res = await callAuth('reinstate', account.user_id);
      if (res.ok) {
        if (onReinstated) { onReinstated(account.name); return; }
        openAccounts(account.name + ' was reinstated and can sign in again.');
        return;
      }
      button.disabled = false;
      const status = el(onReinstated ? 'notes-status' : 'su-status');
      status.classList.add('error');
      status.textContent = res.error || 'Could not reinstate. Please try again.';
    });
    return row;
  }

  // ---- SU: notifications of accounts ready to reinstate (event A) ----
  async function refreshNotifications() {
    const res = await callAuth('list_notifications');
    const count = res.ok ? res.notifications.length : 0;
    const badge = el('nav-su-count');
    badge.textContent = String(count);
    badge.classList.toggle('hidden', count === 0);
    el('su-banner-text').textContent = count === 1
      ? '1 suspended account is ready to be reinstated.'
      : count + ' suspended accounts are ready to be reinstated.';
    el('su-banner').classList.toggle('hidden', count === 0);
    return res;
  }

  async function openNotifications(message) {
    show('screen-su-notifications');
    const status = el('notes-status');
    const list = el('notes-list');
    status.classList.remove('error');
    status.textContent = 'Loading\u2026';
    list.replaceChildren();
    const res = await refreshNotifications();
    if (!res.ok) {
      status.classList.add('error');
      status.textContent = res.error || 'Could not load notifications.';
      return;
    }
    status.textContent = message || '';
    if (!res.notifications.length) {
      list.innerHTML = '<div class="empty-state"><div class="empty-title">You are all caught up.</div>' +
        '<div class="empty-sub">No suspended account has a balance above $0.</div></div>';
      return;
    }
    for (const note of res.notifications) {
      const row = accountRow(note, async (name) => openNotifications(name + ' was reinstated and can sign in again.'));
      if (note.notified_at) {
        const when = document.createElement('div');
        when.className = 'su-meta';
        when.textContent = 'Deposited ' + new Date(note.notified_at).toLocaleString();
        row.firstElementChild.append(when);
      }
      list.append(row);
    }
  }

  // ---- Admin sign-in with a password (demo Super-User) ----
  function openAdminLogin() {
    el('admin-password').value = '';
    el('admin-status').textContent = '';
    show('screen-admin');
    el('admin-password').focus();
  }

  async function adminLogin(event) {
    event.preventDefault();
    const button = el('btn-admin-login');
    button.disabled = true;
    const res = await callAuth('admin_login', el('admin-password').value);
    button.disabled = false;
    if (!res.ok) {
      el('admin-status').textContent = res.error || 'Could not sign in.';
      el('admin-password').select();
      return;
    }
    el('admin-password').value = '';
    await enterHome();
  }

  async function signOut() {
    await callAuth('logout');
    show('screen-login');
  }
</script>
</body>
</html>
"""
