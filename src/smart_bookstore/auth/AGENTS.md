# S1: Biometric Auth & User Management (Rasul)

Owner: Rasul. Folder: `src/smart_bookstore/auth`. See the repo root `AGENTS.md` for the
shared rules and the cross-subsystem calls. Use these exact class and method names.

## Classes and methods

| Class | Methods |
|---|---|
| BiometricAuth | `login(face_image, voice_clip)`, `enroll_user(user_id, samples)`, `create_session(user)` |
| FaceRecognizer | `detect_face(image)`, `identify_face(face)`, `train_model(samples)` |
| VoiceClassifier | `extract_features(audio)`, `identify_speaker(audio)`, `train_model(samples)` |
| AccountManager | `check_status(user_id)`, `suspend_user(user_id, reason)`, `reinstate_user(user_id, by_user_id)`, `add_warning(user_id)`, `demote_user(user_id)` |
| TierPolicy | `check_upgrade(user_id)`, `promote_to_vip(user_id)` |

## What S1 gives other subsystems

If you call an S1 method, this is what it does and returns.

| Method | Returns | What it does |
|---|---|---|
| `AccountManager.check_status(user_id)` | `"Active"`, `"Suspended"`, or None | Reads the account status |
| `AccountManager.suspend_user(user_id, reason)` | bool | Sets status to Suspended and creates a Suspension record. If already suspended, adds the reason to the open record. Ends the user's session. |
| `AccountManager.reinstate_user(user_id, by_user_id)` | bool | SU only, **manual**. Works only if the balance is **above $0**. Sets status to Active, resets warnings to 0, and records `by_user_id` (the SU) on the Suspension record as `reinstated_by`. A deposit that lifts a suspended user above $0 does **not** auto-reinstate; it raises a notification (event A) so an SU can act. See root AGENTS.md Section 4. |
| `AccountManager.add_warning(user_id)` | bool | Adds 1 warning. A **VC is demoted** to RC. An **RC with more than 2 warnings is suspended**. S4 does not need to suspend or demote anyone itself. |
| `AccountManager.demote_user(user_id)` | bool | VC to RC, and sets `demoted = true` |
| `TierPolicy.check_upgrade(user_id)` | bool (true if promoted) | RC becomes VC if they have **more than 3 purchases or more than $200 spent**. Skips users with `demoted = true`. |

## Admin sign-in and notifications (controller only)

| `AuthController` method | What it does |
|---|---|
| `admin_login(password)` | Signs in the demo Super-User `admin` with the password `GMI`, without face or voice. Creates the account on first use. Only the SHA-256 of the password is in the code. The name `admin` cannot be registered. |
| `list_notifications()` | SU only. Suspended accounts with a balance above $0 (event A), newest deposit first, with the time S3 saved the notification. |
| `reinstate(user_id)` | SU only. Calls `AccountManager.reinstate_user`, then closes the user's open notifications. |
| `whoami()` | Reads the role from `users.json`, so a promotion or demotion shows without signing in again. |

## Data tables (Section 3.2)

**User**, **Biometric Profile** (user_id, face_label, voice_label, face_sample_dir,
voice_sample_dir, enrolled_at), and **Suspension** (suspension_id, user_id, reason,
suspended_at, reinstated_at, reinstated_by).

## Section 4.1 pseudo-code

Full text as it goes in the report. Use it as an example of the Section 4 format (see
`docs/REPORT-STYLE.md`) and as the exact behavior of the S1 methods you call.

**Implementation note.** Both face and voice are **pretrained inference, no training**
(team decision, issue #5): MTCNN + facenet for face, a text-independent speaker encoder
(Resemblyzer) for voice. `login` matches **face and voice** and both must identify the
same user when both are supplied; if one device is missing, the available method alone is
used (UC-01). Voice is **text-independent**: the user may say anything. The models load
lazily behind a backend, so the package imports without the ML libraries; tests inject
fakes. Real runs need the extras: `uv sync --extra face --extra voice`.

Wired: the GUI captures a voice clip. `AuthController` records a short fixed-length clip
(`VOICE_CLIP_SECONDS`) with `sounddevice`, writes it to WAV bytes with `soundfile`, and
passes it to `login`/`enroll_user`. In the GUI a voice recording is **mandatory**: both
registration and login run photo -> voice -> processing, and the user cannot continue past
the voice step without a clip. If no microphone (or the `voice` extra) is present the
recorder returns None, so the step blocks and the flow cannot complete (team decision, no
face-only fallback; see root AGENTS.md Section 4). `BiometricAuth.login` itself still accepts
a missing clip; the controller/GUI enforce the "both required" policy. Recording needs
`uv sync --extra voice`; on macOS the `sounddevice` wheel bundles PortAudio (no system install).

```
BiometricAuth

login(face_image, voice_clip)
Input: face_image (image or None), voice_clip (audio or None)
Output: session object if login succeeds, otherwise an error message (string)
Function: logs a user in with face and voice. A suspended account gets a restricted
session that can only deposit.
Pseudo-code:
if face_image is None and voice_clip is None:
    return "No camera or microphone found";
face_id = None;
voice_id = None;
if face_image is not None:
    face = FaceRecognizer.detect_face(face_image);
    if face is None:
        return "Biometric Verification Failed";
    face_id = FaceRecognizer.identify_face(face);
    if face_id is None:
        return "Biometric Verification Failed";
if voice_clip is not None:
    voice_id = VoiceClassifier.identify_speaker(voice_clip);
    if voice_id is None:
        return "Biometric Verification Failed";
if face_id is not None and voice_id is not None and face_id != voice_id:
    return "Identity mismatch, please try again";
user_id = face_id if face_id is not None else voice_id;
Connect to database;
user = get user with user_id;
Close connection;
return create_session(user);

enroll_user(user_id, samples)
Input: user_id (int), samples (list of face images and list of voice clips)
Output: boolean, true if enrollment succeeds
Function: saves a new customer's face and voice samples and retrains both models.
Pseudo-code:
if samples.faces is empty or samples.voices is empty:
    return false;
Connect to database;
if user_id not in User records:
    Close connection;
    return false;
save samples.faces to folder face_samples/user_id;
save samples.voices to folder voice_samples/user_id;
create Biometric Profile record (user_id, face_label = user_id, voice_label = user_id,
    face_sample_dir, voice_sample_dir, enrolled_at = now);
Close connection;
all_faces = face samples of every enrolled user;
all_voices = voice samples of every enrolled user;
if not FaceRecognizer.train_model(all_faces):
    return false;
if not VoiceClassifier.train_model(all_voices):
    return false;
return true;

create_session(user)
Input: user (entity)
Output: session object
Function: starts a session and opens the dashboard for the user's role, or the
deposit-only screen if the account is suspended.
Pseudo-code:
session = new session with user_id = user.user_id, role = user.role, login_time = now,
    suspended = (user.status == "Suspended");
if session.suspended:
    show the deposit-only screen with the suspension reason;
else:
    show dashboard for user.role (RC, VC, or SU);
return session;


FaceRecognizer

Pretrained inference, no model training (team decision, issue #5). MTCNN finds
and crops the face; facenet-pytorch (InceptionResnetV1, vggface2) turns a crop
into an embedding vector; a new face is matched to an enrolled user by cosine
similarity over the vectors saved in face_index.json. "train_model" builds that
vector index; it does not train a network.

detect_face(image)
Input: image (webcam frame)
Output: cropped face image, or None if no face is found
Function: finds and crops the face with MTCNN.
Pseudo-code:
box = MTCNN detects the largest face in image;
if box is None:
    return None;
return image cropped to box;

identify_face(face)
Input: face (cropped face image)
Output: user_id (int), or None if no enrolled user matches
Function: matches a face to an enrolled user by embedding similarity.
Pseudo-code:
index = read face_index (list of {user_id, vector});
if index is empty:
    return None;
vector = facenet embedding of face;
best = entry in index with the highest cosine similarity to vector;
if best.similarity < FACE_MATCH_THRESHOLD:
    return None;
return best.user_id;

train_model(samples)
Input: samples (list of (user_id, face image) pairs)
Output: boolean, true if at least one face was indexed
Function: builds the embedding index for the given users (no network training).
Pseudo-code:
if samples is empty:
    return false;
index = read face_index, dropping entries for the user_ids in samples;
for (user_id, image) in samples:
    face = detect_face(image);
    if face is not None:
        append {user_id, vector = facenet embedding of face} to index;
if nothing was added:
    return false;
save index to face_index;
return true;


VoiceClassifier

Pretrained, text-independent inference, no model training. A pretrained speaker
encoder (Resemblyzer d-vectors) turns any spoken clip into an embedding vector;
a new clip is matched to an enrolled user by cosine similarity over the vectors
saved in voice_index.json. "train_model" builds that vector index. The user may
say anything; we match the voice, not the words.

extract_features(audio)
Input: audio (voice clip)
Output: speaker embedding vector (list of float)
Function: turns a clip into its speaker embedding.
Pseudo-code:
return speaker encoder embedding of audio;

identify_speaker(audio)
Input: audio (voice clip)
Output: user_id (int), or None if no enrolled user matches
Function: matches a clip to an enrolled user by embedding similarity.
Pseudo-code:
index = read voice_index (list of {user_id, vector});
if index is empty:
    return None;
vector = extract_features(audio);
best = entry in index with the highest cosine similarity to vector;
if best.similarity < VOICE_MATCH_THRESHOLD:
    return None;
return best.user_id;

train_model(samples)
Input: samples (list of (user_id, voice clip) pairs)
Output: boolean, true if at least one clip was indexed
Function: builds the embedding index for the given users (no network training).
Pseudo-code:
if samples is empty:
    return false;
index = read voice_index, dropping entries for the user_ids in samples;
for (user_id, clip) in samples:
    append {user_id, vector = extract_features(clip)} to index;
save index to voice_index;
return true;


AccountManager

check_status(user_id)
Input: user_id (int)
Output: string, "Active" or "Suspended", or None if the user does not exist
Function: tells other classes if an account is in good standing.
Pseudo-code:
Connect to database;
user = get user with user_id;
Close connection;
if user is None:
    return None;
return user.status;

suspend_user(user_id, reason)
Input: user_id (int), reason (string)
Output: boolean, true if the account is suspended
Function: suspends an account and records the reason.
Pseudo-code:
Connect to database;
user = get user with user_id;
if user is None:
    Close connection;
    return false;
if user.status == "Suspended":
    add reason to the user's open Suspension record;
else:
    user.status = "Suspended";
    create Suspension record (next suspension_id, user_id, reason,
        suspended_at = now, reinstated_at = None, reinstated_by = None);
save user;
Close connection;
end the user's session if the user is logged in;
return true;

reinstate_user(user_id, by_user_id)
Input: user_id (int), by_user_id (int, the logged-in SU)
Output: boolean, true if the account is reinstated
Function: lets the SU restore a suspended account with a positive balance.
Pseudo-code:
Connect to database;
user = get user with user_id;
if user is None or user.status != "Suspended":
    Close connection;
    return false;
if user.balance <= 0:
    Close connection;
    return false;
user.status = "Active";
user.warnings = 0;
suspension = user's open Suspension record;
suspension.reinstated_at = now;
suspension.reinstated_by = by_user_id;
save user and suspension;
Close connection;
return true;

add_warning(user_id)
Input: user_id (int)
Output: boolean, true if the warning is recorded
Function: adds a warning, then demotes a VC or suspends an RC with more than 2 warnings.
Pseudo-code:
Connect to database;
user = get user with user_id;
if user is None:
    Close connection;
    return false;
user.warnings += 1;
save user;
Close connection;
if user.role == "VC":
    demote_user(user_id);
else if user.role == "RC" and user.warnings > 2:
    suspend_user(user_id, "More than 2 warnings");
return true;

demote_user(user_id)
Input: user_id (int)
Output: boolean, true if the user is demoted
Function: changes a VC back to RC and blocks automatic re-promotion.
Pseudo-code:
Connect to database;
user = get user with user_id;
if user is None or user.role != "VC":
    Close connection;
    return false;
user.role = "RC";
user.demoted = true;
save user;
Close connection;
return true;


TierPolicy

check_upgrade(user_id)
Input: user_id (int)
Output: boolean, true if the user is promoted to VC
Function: checks the VIP rule after each purchase.
Pseudo-code:
Connect to database;
user = get user with user_id;
Close connection;
if user is None or user.role != "RC" or user.demoted == true:
    return false;
orders = OrderHistory.get_orders(user_id);
count = length of orders;
total = 0;
for order in orders:
    total += order.amount;
if count > 3 or total > 200:
    return promote_to_vip(user_id);
return false;

promote_to_vip(user_id)
Input: user_id (int)
Output: boolean, true if the role is changed
Function: changes an RC to VC and tells the user.
Pseudo-code:
Connect to database;
user = get user with user_id;
if user is None:
    Close connection;
    return false;
user.role = "VC";
save user;
Close connection;
show upgrade notification on the user's dashboard;
return true;
```
