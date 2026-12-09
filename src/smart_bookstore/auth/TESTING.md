# S1 Auth: test it on your own

A hands-on guide for trying the biometric auth subsystem end to end: register,
log in, read the decision log, improve voice accuracy, and reset for a fresh
demo. Everything runs locally; nothing is sent anywhere.

## 1. Setup

You need a webcam and a microphone. From the project root:

```sh
uv sync --extra face --extra voice
```

The `face` extra pulls in `facenet-pytorch` (and `torch`); the `voice` extra
pulls in Resemblyzer, `soundfile`, and `sounddevice`. The first real login or
registration downloads the face and speaker model weights, so the first run is
slow and large. On macOS the `sounddevice` wheel bundles PortAudio, so no extra
system install is needed (Linux may need `libportaudio2`).

## 2. Run the auth demo

```sh
uv run python -m smart_bookstore.auth.app
```

A desktop window opens (pywebview). Grant camera and microphone permission the
first time.

## 3. Register and log in

Both registration and login run the same three steps: **photo -> voice ->
processing**. Face and voice are both mandatory; you cannot skip the voice step,
and there is no face-only or voice-only fallback. At login, the face and the
voice must identify the **same** user, or the attempt is rejected.

- **Register:** enter a username, capture your face, record a short voice clip.
  Usernames are unique, and the same face or voice cannot register twice (one
  body, one account).
- **Log in:** capture your face and record a clip. On a match it opens the
  dashboard for your role.

## 4. Read the decision log (transparency)

Every login attempt appends one record to `data/auth_log.json` through the
shared store, so you can see **why** an attempt passed or failed instead of a
single generic message. Look at it after a few attempts:

```sh
cat data/auth_log.json
```

Each record has:

- `timestamp` (UTC), `face_present`, `voice_present`
- `face` / `voice`: `best_score`, `matched_user_id`, `runner_up_score`, and
  `margin` (best minus runner-up)
- `face_threshold` and `voice_threshold` in force at the time
- `outcome`: a specific reason code, one of `no_devices`, `face_not_detected`,
  `face_below_threshold`, `voice_below_threshold`, `modality_mismatch`,
  `account_suspended`, `user_missing`, `success`
- `user_id`: the final matched user, or `null`

Use `best_score` and `margin` across several genuine logins to decide whether the
thresholds (`FACE_MATCH_THRESHOLD` in `faces.py`, `VOICE_MATCH_THRESHOLD` in
`voice.py`) are set well before changing them.

## 5. Improve voice accuracy (optional)

Voice scores vary more than face scores: a face login embeds one still frame,
while a voice login embeds a 3-second signal that changes with pacing, pauses,
and noise. The GUI enrolls a **single** clip, which is a noisy reference. To make
it steadier, re-enroll from several clips on the same mic you log in with:

```sh
# list users to find your id
uv run python -m smart_bookstore.auth.record_voice

# record 4 clips and rebuild that user's voice enrollment
uv run python -m smart_bookstore.auth.record_voice 1
```

Say something a little different each time (the encoder matches your voice, not
the words). This replaces that user's voice enrollment and leaves face untouched.
Then log in again and re-check the `voice` scores in `auth_log.json`.

## 6. Reset for a fresh demo

To remove a profile so a demo starts from scratch, delete the account by name:

```sh
uv run python -m smart_bookstore.auth.admin test1         # prompts to confirm
uv run python -m smart_bookstore.auth.admin test1 --yes   # no prompt
```

It removes that user and every record that references them (account, biometric
profile, suspensions, the face/voice index vectors, and their auth-log rows) so
they can no longer log in. The raw sample folders (`data/face_samples/<id>`,
`data/voice_samples/<id>`) are kept on purpose, so the material to re-enroll from
is not lost. Removing one user's vectors does not touch any other user's, so the
remaining accounts match exactly as before.

Note: the next registration reuses the lowest free id, so if you kept the sample
folders from a deleted account, a new account may reuse that id and sit beside the
old sample files. For a clean slate you can delete those folders by hand.

## 7. Try the super-user screen

Register an account, then make it a super-user and sign in again:

```sh
uv run python -m smart_bookstore.auth.admin test1 --make-su
```

The navbar then shows **Accounts**, which lists suspended accounts. **Reinstate
account** is enabled only when the account's balance is above $0.

A suspended account can still sign in, but only to a deposit screen. The auth log
records that sign-in as `account_suspended`.

## 8. Run the unit tests

No camera or mic needed: the tests inject fake face/voice backends.

```sh
uv run pytest        # all tests
uv run ruff check .  # lint (line length 100, py312)
```
