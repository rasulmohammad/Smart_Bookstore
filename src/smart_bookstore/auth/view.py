"""Auth (S1) screens as an HTML string: registration and face login.

The markup and frontend JS for the auth flow. JS calls the controller through
the shared bridge under the `auth` namespace (`pywebview.api.auth.<method>`).
Screen switching (which `<div>` is visible) lives here in JS; Python only returns
result dicts.

Design is deliberately plain; polish comes later. The focus here is resilience:

- The bridge is injected asynchronously. All calls go through `callAuth`, which
  fails soft (never throws) if the bridge is not ready, and a boot screen shows
  until `whoami` tells us the real auth state. The UI is reconciled to the
  backend session, never the reverse.
- Login is single-flight and stale-safe: every attempt carries a `loginToken`.
  If the user cancels or walks away, the token is bumped; a late result for an
  old token is dropped, and if that late result was a success the backend is
  logged back out so an abandoned attempt can never leave a live session.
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
</style>
</head>
<body>
  <div id="screen-boot">
    <h1>Smart Bookstore</h1>
    <div class="status">Starting&hellip;</div>
  </div>

  <div id="screen-login" class="hidden">
    <h1>Login</h1>
    <button id="btn-signin-start" onclick="openLoginCamera()">Sign in (face and voice)</button>
    <button onclick="showUsername()">Register account</button>
    <div id="login-status" class="status"></div>
  </div>

  <div id="screen-login-camera" class="hidden">
    <h1>Sign in</h1>
    <div class="status">Look at the camera, then sign in and speak when asked.</div>
    <img id="login-feed" class="feed" alt="camera feed">
    <button id="btn-signin" onclick="signIn()">Sign in</button>
    <button onclick="abandonLogin()">Cancel</button>
    <div id="login-camera-status" class="status error"></div>
  </div>

  <div id="screen-authenticating" class="hidden">
    <h1>Signing in</h1>
    <div id="auth-msg" class="status">Checking your face&hellip;</div>
    <button id="auth-cancel" onclick="abandonLogin()">Cancel</button>
    <div id="auth-actions" class="hidden">
      <button id="auth-retry" onclick="openLoginCamera()">Try again</button>
      <button onclick="abandonLogin()">Back to login</button>
    </div>
  </div>

  <div id="screen-dashboard" class="hidden">
    <h1>Welcome</h1>
    <div id="dash-msg" class="status"></div>
    <button onclick="signOut()">Sign out</button>
  </div>

  <div id="screen-username" class="hidden">
    <h1>Choose a username</h1>
    <input id="username" placeholder="Username" autocomplete="off"
           onkeydown="if (event.key === 'Enter') submitUsername()">
    <button id="btn-username" onclick="submitUsername()">Continue</button>
    <button onclick="show('screen-login')">Back</button>
    <div id="username-status" class="status error"></div>
  </div>

  <div id="screen-menu" class="hidden">
    <h1>Set up your login</h1>
    <div class="status">Record your voice first (optional), then capture your face to finish.</div>
    <div class="row"><span id="voice-state">Voice: not captured</span></div>
    <button id="btn-voice" onclick="recordVoice()">Record voice (optional)</button>
    <div class="row"><span id="face-state">Face: not captured</span></div>
    <button onclick="openCamera()">Capture face</button>
    <button id="complete" onclick="show('screen-login')" disabled>Continue to login</button>
    <button onclick="showUsername()">Back</button>
    <div id="menu-status" class="status"></div>
  </div>

  <div id="screen-camera" class="hidden">
    <h1>Face capture</h1>
    <div class="status">Look directly into the camera.</div>
    <img id="feed" class="feed" alt="camera feed">
    <div id="count" class="count"></div>
    <button id="snap" onclick="startCountdown()">Take picture</button>
    <button onclick="leaveCamera()">Back</button>
    <div id="camera-status" class="status error"></div>
  </div>

<script>
  let previewTimer = null;
  let previewFails = 0;
  let loginToken = 0;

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

  // ---- live preview (shared by registration and login cameras) ----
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

  // ---- boot / reconcile UI to the real session ----
  async function init() {
    const who = await callAuth('whoami');
    if (who.ok && who.authenticated) { renderDashboard(who); show('screen-dashboard'); }
    else { show('screen-login'); }
  }
  if (window.pywebview) { init(); }
  window.addEventListener('pywebviewready', init);

  // ---- login ----
  async function openLoginCamera() {
    loginToken += 1;              // start a fresh attempt context
    await callAuth('logout');     // clean slate: no stale session carries in
    el('login-camera-status').textContent = '';
    el('login-feed').src = '';
    el('btn-signin').disabled = false;
    show('screen-login-camera');
    const res = await callAuth('open_camera');
    if (!res.ok) { el('login-camera-status').textContent = res.error; return; }
    startPreview('login-feed', 'login-camera-status');
  }

  async function signIn() {
    const attempt = ++loginToken;
    el('btn-signin').disabled = true;   // block rapid double-clicks
    stopPreview();
    el('auth-msg').classList.remove('error');
    el('auth-msg').textContent = 'Recording, please speak\\u2026';
    el('auth-actions').classList.add('hidden');
    el('auth-cancel').classList.remove('hidden');
    show('screen-authenticating');

    const res = await withTimeout(callAuth('login_from_camera'), 20000);

    if (attempt !== loginToken) {
      // The user cancelled or moved on. Drop this result; if it logged in on the
      // backend, undo it so an abandoned attempt leaves no live session.
      if (res.ok) { await callAuth('logout'); }
      return;
    }
    if (res.ok) { renderDashboard(res); show('screen-dashboard'); return; }
    showAuthError(res);
  }

  function withTimeout(promise, ms) {
    return Promise.race([
      promise,
      new Promise((resolve) => setTimeout(
        () => resolve({ ok: false, kind: 'timeout', error: 'This is taking longer than expected.' }), ms)),
    ]);
  }

  function showAuthError(res) {
    el('auth-msg').textContent = res.error || 'Sign-in failed.';
    el('auth-msg').classList.add('error');
    el('auth-cancel').classList.add('hidden');
    el('auth-actions').classList.remove('hidden');
    // A suspended account cannot be fixed by retrying; it needs a super-user.
    el('auth-retry').classList.toggle('hidden', res.kind === 'suspended');
  }

  // Cancel / back out of any login attempt: invalidate it, free the camera,
  // and force the backend signed out so nothing half-finished lingers.
  async function abandonLogin() {
    loginToken += 1;
    stopPreview();
    await callAuth('logout');
    await callAuth('close_camera');
    await callAuth('close_mic');
    show('screen-login');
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

  // ---- registration ----
  async function showUsername() {
    await callAuth('reset');
    el('username').value = '';
    el('username-status').textContent = '';
    el('menu-status').textContent = '';
    setFaceState(false);
    setVoiceState(false);
    show('screen-username');
    el('username').focus();
  }

  async function submitUsername() {
    const btn = el('btn-username');
    btn.disabled = true;
    const res = await callAuth('set_username', el('username').value);
    btn.disabled = false;
    if (res.ok) { show('screen-menu'); }
    else { el('username-status').textContent = res.error; }
  }

  function setFaceState(done) {
    el('face-state').innerHTML =
      done ? 'Face: <span class="check">captured \\u2713</span>' : 'Face: not captured';
    el('complete').disabled = !done;
  }

  function setVoiceState(done) {
    el('voice-state').innerHTML =
      done ? 'Voice: <span class="check">captured \\u2713</span>' : 'Voice: not captured';
  }

  // Record a voice sample (optional). Recording runs Python-side for a few
  // seconds; no mic just means the account stays face-only.
  async function recordVoice() {
    const btn = el('btn-voice');
    const status = el('menu-status');
    btn.disabled = true;
    status.classList.remove('error');
    status.textContent = 'Recording, please speak\\u2026';
    const res = await callAuth('capture_voice');
    btn.disabled = false;
    if (res.ok && res.captured) {
      setVoiceState(true);
      status.textContent = 'Voice captured.';
    } else if (res.ok) {
      setVoiceState(false);
      status.textContent = 'No microphone found. You can continue with face only.';
    } else {
      setVoiceState(false);
      status.classList.add('error');
      status.textContent = res.error || 'Could not record your voice.';
    }
  }

  async function openCamera() {
    el('count').textContent = '';
    el('camera-status').textContent = '';
    el('snap').disabled = false;
    el('feed').src = '';
    show('screen-camera');
    const res = await callAuth('open_camera');
    if (!res.ok) { el('camera-status').textContent = res.error; return; }
    startPreview('feed', 'camera-status');
  }

  async function leaveCamera() {
    stopPreview();
    await callAuth('close_camera');
    show('screen-menu');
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
      stopPreview();  // stop live polling before we read + release the camera
      const res = await callAuth('capture_face');
      if (!res.ok) {
        el('camera-status').textContent = res.error;
        snap.disabled = false;
        return;
      }
      await callAuth('close_camera');
      setFaceState(true);
      show('screen-menu');
      const status = el('menu-status');
      status.textContent = 'Saving\\u2026';
      const reg = await callAuth('complete_registration');
      if (reg.ok) {
        status.textContent = 'Registration complete. You can now sign in with your face.';
      } else {
        status.textContent = 'Failed: ' + reg.error;
        setFaceState(false);
      }
    }, 1000);
  }
</script>
</body>
</html>
"""
