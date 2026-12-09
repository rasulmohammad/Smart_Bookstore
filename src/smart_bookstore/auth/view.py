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
  body {
    margin: 0; height: 100vh; display: flex; flex-direction: column;
    align-items: center; justify-content: center; gap: 12px;
    font-family: -apple-system, system-ui, sans-serif; background: #f5f5f7;
  }
  h1 { margin: 0 0 4px; }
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

  /* Device selection controls */
  .device { width: 320px; display: flex; flex-direction: column; gap: 6px; }
  .device-row { display: flex; align-items: center; gap: 8px; }
  .device-row select {
    flex: 1; width: auto; padding: 7px 8px; font-size: 13px;
    border: 1px solid #ccc; border-radius: 8px; background: white; cursor: pointer;
    text-overflow: ellipsis;
  }
  .device-row select:disabled { opacity: 0.5; cursor: default; }
  .icon-btn {
    width: 34px; height: 34px; padding: 0; flex: 0 0 auto; font-size: 16px;
    line-height: 1; display: flex; align-items: center; justify-content: center;
  }
  .dot {
    flex: 0 0 auto; width: 10px; height: 10px; border-radius: 50%;
    background: #c7c7cc;  /* idle grey */
  }
  .dot.ok { background: #1a7f37; }       /* connected / working */
  .dot.bad { background: #b3261e; }      /* unavailable / none */
  .dot.warn { background: #cc8500; animation: pulse 1s ease-in-out infinite; }
  @keyframes pulse { 50% { opacity: 0.35; } }
  .device-status { font-size: 12px; color: #6e6e73; min-height: 16px; text-align: left; }
  .device-status.bad { color: #b3261e; }
  .facestatus { font-size: 13px; min-height: 18px; color: #6e6e73; text-align: center; max-width: 320px; }
  .facestatus.ok { color: #1a7f37; font-weight: 600; }
  .facestatus.bad { color: #b3261e; }
  .meter { width: 320px; height: 10px; border-radius: 5px; background: #e3e3e8; overflow: hidden; }
  .meter-bar {
    height: 100%; width: 0%; background: #1a7f37; border-radius: 5px;
    transition: width 0.1s linear;
  }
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

  <!-- Loading screen while cameras are found; the photo screen opens with one chosen -->
  <div id="screen-finding-camera" class="hidden">
    <h1>Preparing your camera</h1>
    <div class="spinner"></div>
    <div class="status">Finding your camera&hellip;</div>
  </div>

  <!-- Stage 1 (camera setup) + Stage 2 (photo capture + review) share this screen -->
  <div id="screen-photo" class="hidden">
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
    <button id="btn-snap" onclick="startCountdown()" disabled>Take picture</button>
    <button id="btn-cancel-countdown" class="hidden" onclick="cancelCountdown()">Cancel</button>
    <button id="btn-use" class="hidden" onclick="usePhoto()">Use this photo</button>
    <button id="btn-retake" class="hidden" onclick="retakePhoto()">Retake</button>
    <button id="btn-photo-back" onclick="exitFlow()">Back</button>
    <div id="camera-status" class="status error"></div>
  </div>

  <!-- Stage 3: microphone setup + verification -->
  <div id="screen-mic" class="hidden">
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
    <button id="btn-mic-continue" onclick="enterVoice()" disabled>Continue</button>
    <button onclick="showPhotoReview()">Back</button>
  </div>

  <!-- Stage 4: voice recording -->
  <div id="screen-voice" class="hidden">
    <div class="step">Step 4 of 4 &middot; Voice</div>
    <h1>Record your voice</h1>
    <div class="status">Press record and keep talking until the countdown ends. A voice recording is required.</div>
    <div id="voice-mic-name" class="device-status"></div>
    <div class="meter" title="Microphone input level"><div id="voice-meter-bar" class="meter-bar"></div></div>
    <div id="voice-count" class="count hidden"></div>
    <div class="row"><span id="voice-state">Voice: not recorded</span></div>
    <button id="btn-record" onclick="recordVoice()">Record voice</button>
    <button id="btn-cancel-record" class="hidden" onclick="cancelRecording()">Cancel</button>
    <button id="btn-continue-voice" onclick="goProcessing()" disabled>Continue</button>
    <button id="btn-voice-back" onclick="enterMicSetup()">Back</button>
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
    if (who.ok && who.authenticated) { renderDashboard(who); show('screen-dashboard'); }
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

  // Retry a failed attempt: start over from camera setup of the same flow.
  async function retryFlow() {
    capturedPhoto = null;
    await callAuth('cancel_recording');
    enterPhoto(flow);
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
