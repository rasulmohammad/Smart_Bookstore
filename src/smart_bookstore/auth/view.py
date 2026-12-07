"""Auth (S1) registration screens as an HTML string.

This is the markup and frontend JS for the register flow. The JS calls the auth
controller through the shared bridge under the `auth` namespace, for example
`pywebview.api.auth.set_username(...)`. Screen switching (which `<div>` is
visible) lives here in JS; Python only returns result dicts.

Both entry points render this: the integrated app (`smart_bookstore.__main__`,
as a placeholder shell until the team builds the unified UI) and the standalone
auth demo (`smart_bookstore.auth.app`).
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
  #feed { width: 320px; height: 240px; border-radius: 8px; background: #000; object-fit: cover; }
  .row { display: flex; align-items: center; gap: 8px; font-size: 15px; }
  .check { color: #1a7f37; font-weight: 600; }
  .hidden { display: none; }
  .status { min-height: 20px; font-size: 14px; color: #333; }
  .count { font-size: 44px; font-weight: 700; min-height: 52px; }
</style>
</head>
<body>
  <div id="screen-login">
    <h1>Login</h1>
    <button onclick="alert('Login lands with the login slice')">Sign in with web view</button>
    <button onclick="alert('Login lands with the login slice')">Sign in with audio</button>
    <button onclick="showUsername()">Register account</button>
  </div>

  <div id="screen-username" class="hidden">
    <h1>Choose a username</h1>
    <input id="username" placeholder="Username" autocomplete="off">
    <button onclick="submitUsername()">Continue</button>
    <button onclick="show('screen-login')">Back</button>
    <div id="username-status" class="status"></div>
  </div>

  <div id="screen-menu" class="hidden">
    <h1>Set up your login</h1>
    <div class="row"><span id="face-state">Face: not captured</span></div>
    <button onclick="openCamera()">Capture face</button>
    <button id="complete" onclick="show('screen-login')" disabled>Login</button>
    <button onclick="show('screen-username')">Back</button>
    <div id="menu-status" class="status"></div>
  </div>

  <div id="screen-camera" class="hidden">
    <h1>Face capture</h1>
    <div class="status">Look directly into the camera.</div>
    <img id="feed" alt="camera feed">
    <div id="count" class="count"></div>
    <button id="snap" onclick="startCountdown()">Take picture</button>
    <button onclick="leaveCamera()">Back</button>
    <div id="camera-status" class="status"></div>
  </div>

<script>
  let previewTimer = null;

  function show(id) {
    for (const el of document.querySelectorAll('body > div')) el.classList.add('hidden');
    document.getElementById(id).classList.remove('hidden');
  }

  async function showUsername() {
    await pywebview.api.auth.reset();
    document.getElementById('username').value = '';
    document.getElementById('username-status').textContent = '';
    document.getElementById('menu-status').textContent = '';
    setFaceState(false);
    show('screen-username');
  }

  async function submitUsername() {
    const name = document.getElementById('username').value;
    const status = document.getElementById('username-status');
    const res = await pywebview.api.auth.set_username(name);
    if (res.ok) { show('screen-menu'); } else { status.textContent = res.error; }
  }

  function setFaceState(done) {
    document.getElementById('face-state').innerHTML =
      done ? 'Face: <span class="check">captured ✓</span>' : 'Face: not captured';
    document.getElementById('complete').disabled = !done;
  }

  async function openCamera() {
    show('screen-camera');
    document.getElementById('count').textContent = '';
    document.getElementById('camera-status').textContent = '';
    document.getElementById('snap').disabled = false;
    const res = await pywebview.api.auth.open_camera();
    if (!res.ok) { document.getElementById('camera-status').textContent = res.error; return; }
    previewTimer = setInterval(async () => {
      const frame = await pywebview.api.auth.preview_frame();
      if (frame.ok) document.getElementById('feed').src = 'data:image/jpeg;base64,' + frame.frame;
    }, 90);
  }

  function stopPreview() {
    if (previewTimer) { clearInterval(previewTimer); previewTimer = null; }
  }

  async function leaveCamera() {
    stopPreview();
    await pywebview.api.auth.close_camera();
    show('screen-menu');
  }

  function startCountdown() {
    const snap = document.getElementById('snap');
    const count = document.getElementById('count');
    snap.disabled = true;
    let n = 3;
    count.textContent = n;
    const tick = setInterval(async () => {
      n -= 1;
      if (n > 0) { count.textContent = n; return; }
      clearInterval(tick);
      count.textContent = '';
      stopPreview();  // stop live polling before we read + release the camera
      const res = await pywebview.api.auth.capture_face();
      if (!res.ok) {
        document.getElementById('camera-status').textContent = res.error;
        snap.disabled = false;
        return;
      }
      await pywebview.api.auth.close_camera();
      setFaceState(true);
      show('screen-menu');
      const status = document.getElementById('menu-status');
      const reg = await pywebview.api.auth.complete_registration();
      if (reg.ok) {
        status.textContent = 'Registration complete: You can now log in';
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
