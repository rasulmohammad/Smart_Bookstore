"""Auth (S1) screens as an HTML string: registration and face + voice login.

The markup and frontend JS for the auth flow. JS calls the controller through
the shared bridge under the `auth` namespace (`pywebview.api.auth.<method>`).
Screen switching (which `<div>` is visible) lives here in JS; Python only returns
result dicts.

Both registration and login share one sequential, three-step shape, so the
screens are reused for both flows (a `flow` variable selects the wording and the
final call):

1. **Photo** - open the camera, show a live preview, capture the face on a
   3-2-1 countdown.
2. **Voice** - record a short voice clip. A recording is **mandatory**: the user
   cannot continue without one, and if no microphone is found the step blocks.
3. **Processing** - a dedicated full-page screen. While it runs, no other screen
   is visible, so Back/Login/navigation cannot be triggered and a second submit
   is refused. It ends in success (dashboard, or "account created") or a clear
   error with retry/back.

Design is deliberately plain; polish comes later. The focus here is resilience:

- The bridge is injected asynchronously. All calls go through `callAuth`, which
  fails soft (never throws) if the bridge is not ready, and a boot screen shows
  until `whoami` tells us the real auth state. The UI is reconciled to the
  backend session, never the reverse.
- Login is single-flight and stale-safe: every attempt carries a `loginToken`.
  If the user backs out, the token is bumped; a late result for an old token is
  dropped, and if that late result was a success the backend is logged back out
  so an abandoned attempt can never leave a live session.
- Leaving any camera screen stops the preview and releases the camera; the
  window-close hook (see app entry points) releases it on shutdown too.

Both entry points render this: the integrated app (`smart_bookstore.__main__`)
and the standalone auth demo (`smart_bookstore.auth.app`).
"""

REGISTRATION_HTML = """
<!doctype html>
<html>
<head>
<meta charset="utf-8">
<style>
  body {
    margin: 0; height: 100vh; display: flex; flex-direction: column;
    align-items: center; justify-content: center; gap: 14px;
    font-family: -apple-system, system-ui, sans-serif; background: #f5f5f7;
  }
  h1 { margin: 0 0 6px; }
  button {
    width: 260px; padding: 12px 16px; font-size: 15px;
    border: 1px solid #ccc; border-radius: 8px; background: white; cursor: pointer;
  }
  button:hover:not(:disabled) { background: #ececf0; }
  button:disabled { opacity: 0.45; cursor: default; }
  input { width: 240px; padding: 10px; font-size: 15px; border: 1px solid #ccc; border-radius: 8px; }
  .feed { width: 320px; height: 240px; border-radius: 8px; background: #000; object-fit: cover; }
  .row { display: flex; align-items: center; gap: 8px; font-size: 15px; }
  .check { color: #1a7f37; font-weight: 600; }
  .hidden { display: none; }
  .status { min-height: 20px; font-size: 14px; color: #333; max-width: 320px; text-align: center; }
  .error { color: #b3261e; }
  .count { font-size: 44px; font-weight: 700; min-height: 52px; }
  .step { font-size: 13px; color: #6e6e73; letter-spacing: 0.3px; }
  .spinner {
    width: 42px; height: 42px; border: 4px solid #d2d2d7; border-top-color: #333;
    border-radius: 50%; animation: spin 0.9s linear infinite;
  }
  @keyframes spin { to { transform: rotate(360deg); } }
</style>
</head>
<body>
  <div id="screen-boot">
    <h1>Smart Bookstore</h1>
    <div class="status">Starting&hellip;</div>
  </div>

  <div id="screen-login" class="hidden">
    <h1>Login</h1>
    <button onclick="startLogin()">Sign in (face and voice)</button>
    <button onclick="startRegister()">Register account</button>
    <div id="login-status" class="status"></div>
  </div>

  <div id="screen-username" class="hidden">
    <h1>Choose a username</h1>
    <input id="username" placeholder="Username" autocomplete="off"
           onkeydown="if (event.key === 'Enter') submitUsername()">
    <button id="btn-username" onclick="submitUsername()">Continue</button>
    <button onclick="show('screen-login')">Back</button>
    <div id="username-status" class="status error"></div>
  </div>

  <div id="screen-photo" class="hidden">
    <div class="step">Step 1 of 2 &middot; Photo</div>
    <h1>Capture your face</h1>
    <div class="status">Look directly into the camera, then take the picture.</div>
    <img id="feed" class="feed" alt="camera feed">
    <div id="count" class="count"></div>
    <button id="snap" onclick="startCountdown()">Take picture</button>
    <button onclick="exitFlow()">Back</button>
    <div id="camera-status" class="status error"></div>
  </div>

  <div id="screen-voice" class="hidden">
    <div class="step">Step 2 of 2 &middot; Voice</div>
    <h1>Record your voice</h1>
    <div class="status">A voice recording is required. Press record and speak for a few seconds.</div>
    <div class="row"><span id="voice-state">Voice: not recorded</span></div>
    <button id="btn-record" onclick="recordVoice()">Record voice</button>
    <button id="btn-continue-voice" onclick="goProcessing()" disabled>Continue</button>
    <button onclick="startPhoto(flow)">Back</button>
    <div id="voice-status" class="status"></div>
  </div>

  <div id="screen-processing" class="hidden">
    <h1 id="proc-title">Processing</h1>
    <div id="proc-spinner" class="spinner"></div>
    <div id="proc-msg" class="status">Saving and processing your information&hellip;</div>
    <div id="proc-actions" class="hidden">
      <button id="proc-retry" onclick="retryFlow()">Try again</button>
      <button id="proc-back" onclick="exitFlow()">Back to login</button>
    </div>
  </div>

  <div id="screen-dashboard" class="hidden">
    <h1>Welcome</h1>
    <div id="dash-msg" class="status"></div>
    <button onclick="signOut()">Sign out</button>
  </div>

<script>
  let previewTimer = null;
  let previewFails = 0;
  let loginToken = 0;
  let flow = null;          // 'login' or 'register': selects wording + final call
  let submitting = false;   // true while the processing screen is running

  function el(id) { return document.getElementById(id); }

  function show(id) {
    for (const d of document.querySelectorAll('body > div')) d.classList.add('hidden');
    el(id).classList.remove('hidden');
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

  // ---- live preview (shared by every camera screen) ----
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
          el(statusId).textContent = 'Lost the camera feed. Go back and reopen the camera.';
        }
      }
    }, 90);
  }
  function stopPreview() {
    if (previewTimer) { clearInterval(previewTimer); previewTimer = null; }
  }

  function withTimeout(promise, ms) {
    return Promise.race([
      promise,
      new Promise((resolve) => setTimeout(
        () => resolve({ ok: false, kind: 'timeout', error: 'This is taking longer than expected.' }), ms)),
    ]);
  }

  // ---- boot / reconcile UI to the real session ----
  async function init() {
    const who = await callAuth('whoami');
    if (who.ok && who.authenticated) { renderDashboard(who); show('screen-dashboard'); }
    else { show('screen-login'); }
  }
  if (window.pywebview) { init(); }
  window.addEventListener('pywebviewready', init);

  // ---- flow entry points ----
  async function startLogin() {
    flow = 'login';
    loginToken += 1;            // start a fresh attempt context
    await callAuth('logout');   // clean slate: no stale session carries in
    await callAuth('reset');    // drop any held samples from a prior flow
    startPhoto('login');
  }

  async function startRegister() {
    flow = 'register';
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
    if (res.ok) { startPhoto('register'); }
    else { el('username-status').textContent = res.error; }
  }

  // Leave the current flow and return to the login screen. Used by every Back
  // button on the photo, voice, and processing screens.
  async function exitFlow() {
    stopPreview();
    await callAuth('close_camera');
    await callAuth('close_mic');
    submitting = false;
    if (flow === 'login') {
      loginToken += 1;            // invalidate any in-flight attempt
      await callAuth('logout');
    }
    show('screen-login');
  }

  // ---- step 1: photo ----
  async function startPhoto(which) {
    flow = which;
    el('count').textContent = '';
    el('camera-status').textContent = '';
    el('snap').disabled = false;
    el('feed').src = '';
    show('screen-photo');          // switch first; the bridge calls below may lag
    await callAuth('close_mic');   // never hold the mic open during the photo step
    const res = await callAuth('open_camera');
    if (!res.ok) { el('camera-status').textContent = res.error; return; }
    startPreview('feed', 'camera-status');
  }

  function startCountdown() {
    const snap = el('snap');
    const count = el('count');
    snap.disabled = true;        // one capture at a time
    let n = 3;
    count.textContent = n;
    const tick = setInterval(async () => {
      n -= 1;
      if (n > 0) { count.textContent = n; return; }
      clearInterval(tick);
      count.textContent = '';
      stopPreview();  // stop live polling before we read the camera
      const res = await callAuth('capture_face');
      if (!res.ok) {
        el('camera-status').textContent = res.error;
        snap.disabled = false;
        startPreview('feed', 'camera-status');  // resume preview so they can retry
        return;
      }
      await callAuth('close_camera');
      startVoice();   // advance to the voice step
    }, 1000);
  }

  // ---- step 2: voice (mandatory) ----
  function startVoice() {
    el('voice-status').textContent = '';
    el('voice-status').classList.remove('error');
    el('btn-record').textContent = 'Record voice';
    el('btn-record').disabled = false;
    el('btn-continue-voice').disabled = true;
    setVoiceState(false);
    show('screen-voice');
  }

  function setVoiceState(done) {
    el('voice-state').innerHTML =
      done ? 'Voice: <span class="check">recorded \\u2713</span>' : 'Voice: not recorded';
  }

  // Record a voice sample. A recording is required to continue: Continue stays
  // disabled until one is captured, and no microphone blocks the step (no mic
  // means no account, by team decision; see AGENTS.md Section 4).
  async function recordVoice() {
    const btn = el('btn-record');
    const status = el('voice-status');
    btn.disabled = true;
    status.classList.remove('error');
    status.textContent = 'Recording, please speak\\u2026';
    const res = await callAuth('capture_voice');
    btn.disabled = false;
    if (res.ok && res.captured) {
      setVoiceState(true);
      status.textContent = 'Voice recorded.';
      btn.textContent = 'Record again';
      el('btn-continue-voice').disabled = false;
    } else if (res.ok) {
      setVoiceState(false);
      status.classList.add('error');
      status.textContent = 'No microphone found. A voice recording is required to continue.';
      el('btn-continue-voice').disabled = true;
    } else {
      setVoiceState(false);
      status.classList.add('error');
      status.textContent = res.error || 'Could not record your voice.';
      el('btn-continue-voice').disabled = true;
    }
  }

  // ---- step 3: processing (dedicated full-page screen) ----
  async function goProcessing() {
    if (submitting) return;   // no duplicate submissions
    submitting = true;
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
    if (res.ok) { renderDashboard(res); show('screen-dashboard'); return; }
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
    // A suspended account cannot be fixed by retrying; it needs a super-user.
    el('proc-retry').classList.toggle('hidden', res.kind === 'suspended');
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

  // Retry a failed attempt: start over from the photo step of the same flow.
  function retryFlow() {
    startPhoto(flow);
  }

  // ---- dashboard (protected) ----
  function renderDashboard(who) {
    const label = who.name ? who.name : 'user #' + who.user_id;
    el('dash-msg').textContent =
      'Signed in as ' + label + ' (' + who.role + ', user #' + who.user_id + ')';
  }
  async function signOut() {
    await callAuth('logout');
    show('screen-login');
  }
</script>
</body>
</html>
"""
