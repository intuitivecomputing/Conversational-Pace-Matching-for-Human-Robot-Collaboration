# Sync or Sink: Conversational Pace Matching for Human-Robot Collaboration

Code for the HRI 2027 paper *Sync or Sink: Conversational Pace Matching for
Human-Robot Collaboration*. **Ella** is an LLM-powered social robot (ROS 2
Humble, M robot) that estimates the user's conversational pace and adapts
three dimensions of its own speech to it in real time:

| Pace dimension | Measured on the user (rolling 1-min window) | Actuated on the robot |
|---|---|---|
| **Speech rate** (WPM) | total words / total speaking time, from Google STT word timing | per-response TTS speaking-rate multiplier |
| **Utterance length** (words) | mean words per substantive utterance | target word count in the reply prompt |
| **Lexical density** | Study 1 content-word metric, word-weighted | 7 register candidates generated in parallel, the best joint match is spoken |

---

## Contents

1. [Architecture](#1-architecture)
2. [Running a session](#2-running-a-session)
3. [Requirements](#3-requirements)
4. [Installation](#4-installation)
5. [Credentials](#5-credentials)
6. [Audio and echo cancellation](#6-audio-and-echo-cancellation)
7. [Face display](#7-face-display)
8. [Task UI and session chain](#8-task-ui-and-session-chain)
9. [Head motor calibration](#9-head-motor-calibration)
10. [Outputs and tests](#10-outputs-and-tests)

---

## 1. Architecture

```
mic ─▶ silero_vad ─▶ turn_end_detector ─┐
  └──▶ google_asr ──asr_timed──▶ user_state_tracker ──user_state──▶ pace_adapter
            │                     (1-min window)                     (Table B.2 policy)
            └──asr_text──▶ dialog_manager ◀──rate_target_wpm, style_directive──┘
                              │  response_generator (GPT-5.4 mini; 7 register
                              │  candidates in pace_matching)
                              └──speak_request{text, speed}──▶ speech_synth (Google TTS)
                                                                 └──▶ audio_sink ─▶ speaker
```

* `user_state_tracker` measures each substantive ASR final (words, Study 1
  density, speaking time = first word start → last word end) and publishes the
  one-minute window estimate (`rate_wpm`, `length_words`, `density`).
* `pace_adapter` applies the policy. In `pace_matching` it publishes the
  applied targets: `rate_target_wpm` and `style_directive`
  `{"target_words", "density_target"}`. Before any estimate exists the targets
  are the robot base values $b_k$. In `baseline` it publishes nothing and only
  logs.
* `dialog_manager` turns the WPM target into a per-response multiplier
  (reply duration is modelled as speech units / voice rate, with the voice
  rate refined from each delivered reply) and runs the conversation loop
  (turn-taking, barge-in, task gate, face and gestures).

## 2. Running a session

```bash
cd /root/m_ws && source install/setup.bash

# practice conversation (90 s warm-up)
ros2 launch pace_matching pace_matching.launch.py condition:=baseline

# study tasks: one task with each condition, counterbalanced (schedule.json)
ros2 launch pace_matching desert_task.launch.py condition:=pace_matching   # Desert
ros2 launch pace_matching arctic_task.launch.py condition:=baseline        # Arctic
```

`condition` is required (`pace_matching` | `baseline`). The task launches set
`reply_temperature:=0.4` so every participant meets the same robot opinions.

### Variants

```bash
# Headless (no face)
ros2 launch pace_matching desert_task.launch.py condition:=baseline use_face:=false
# Slow machine: faster smart-turn model and a longer verdict hold
ros2 launch pace_matching desert_task.launch.py condition:=baseline \
    smart_turn_model:=/root/m_ws/src/audio_processing/models/smart-turn-v3.0.onnx verdict_hold_budget_s:=1.6
```

If `mic_streamer` reports "Invalid number of channels" (a mono source), wrap
it: `pactl load-module module-remap-source master="$SRC" source_name=remote_mic channels=2 channel_map=front-left,front-right`
and make `remote_mic` the default source.

Other launch arguments (`use_echo_cancel`, `alsa_card`, `use_face`,
`face_sim`, `task_ui`, `gesture_behavior`, `record_video`, `response_model`,
`google_voice`, turn-taking timings, credential paths) are documented inline in
[`pace_matching.launch.py`](src/pace_matching/launch/pace_matching.launch.py).

---

## 3. Requirements

### Hardware

- [M robot](https://doi.org/10.1109/LRA.2026.3759852) (Raspberry Pi 5)
- Speaker and microphone. A microphone that shares a clock with the speaker
  (e.g. an onboard sound HAT) works best with echo cancellation; a USB
  microphone also works.
- PCA9685 servo board on `/dev/i2c-1` for head and body gestures (optional;
  without it `motor_controller` runs in simulation mode)
- Camera at `/dev/video10` for session recording (optional)
- A display for the robot's face, and a separate screen for the participant's
  task UI

### Software

- Ubuntu 22.04, **ROS 2 Humble**, Python 3.10
- PipeWire/PulseAudio (`pactl`)
- `ffmpeg` (used by `finalize_sessions.py` to mux session video)
- Node.js (v22 tested) for the face server
- Python packages (tested versions):

```bash
pip install openai==2.8.1 httpx==0.28.1 requests==2.32.5 \
    google-auth==2.43.0 google-cloud-speech==2.34.0 google-cloud-texttospeech==2.33.0 \
    silero-vad==6.2.0 onnxruntime==1.23.2 torch==2.9.1 transformers==4.57.3 \
    sounddevice==0.5.3 numpy==2.2.6 PyYAML==5.4.1 nltk==3.10.2 \
    opencv-python-headless==4.14.0.94 \
    adafruit-circuitpython-pca9685==3.4.20 Adafruit-Blinka==8.68.0

# NLTK data used for lexical-density POS tagging
python3 -c "import nltk; nltk.download('punkt_tab'); nltk.download('averaged_perceptron_tagger_eng')"
```

## 4. Installation

On Ubuntu 22.04 with ROS 2 Humble:

```bash
git clone https://github.com/yifanyin11/sync_or_sink.git /root/sync_or_sink

# The launch files expect these locations (symlink or copy)
mkdir -p /root/m_ws
ln -s /root/sync_or_sink/src          /root/m_ws/src
ln -s /root/sync_or_sink/face-server  /root/face-server
ln -s /root/sync_or_sink/ella-task-ui /root/ella-task-ui

# Face server dependencies
cd /root/face-server && npm install

# Build the ROS 2 workspace (m_interfaces takes the longest)
cd /root/m_ws
source /opt/ros/humble/setup.bash
colcon build
source install/setup.bash
```

After the first full build, day-to-day rebuilds only need the two packages
that change most often:

```bash
cd /root/m_ws
colcon build --packages-select conversation_runtime pace_matching
source install/setup.bash
```

The pace-control prompt text (`config/prompt.yaml`) is installed with the
package; the head calibration (`head_forward.json`) is read from `src/` at
runtime.

---

## 5. Credentials

**No secrets are committed.** Provide these yourself:

| File | Used by | Purpose |
|---|---|---|
| `/root/openai_api.json` | `dialog_manager`, `task_ui` | OpenAI API key (reply LLM, board-update micro-calls), as `{"api_key": "sk-..."}`. Launch arg `openai_key_file`; the `OPENAI_API_KEY` environment variable takes precedence if set. |
| `/root/google_service_account.json` | `google_asr`, `speech_synth` | Google Cloud Speech-to-Text and Text-to-Speech. Launch arg `google_credentials`. |
| `/root/firebase_service_account.json` | `task_ui` | Firebase service account with RTDB access. Launch arg `ui_google_sa`. |

Set your Firebase Realtime Database URL in `ella-task-ui/config.js` (`dbUrl`)
and the launch argument `ui_db_url`. The database rules must allow
unauthenticated read and write under `/ella_ui` only:

```json
{ "rules": { ".read": false, ".write": false,
             "ella_ui": { ".read": true, ".write": true } } }
```

The questionnaire links on the task pages are placeholders.

---

## 6. Audio and echo cancellation

Ella uses PipeWire's `module-echo-cancel` (virtual devices `ec_source` and
`ec_sink`). `use_echo_cancel` **defaults to true on every launch**. Playback
then goes to `ec_sink` so the canceller gets its reference signal, and an
**ec-guard** loop reclaims the default sink and source every ~2 s. (Sunshine
remote desktop otherwise steals the default sink whenever a stream connects,
which silently breaks AEC.)

The module does **not** survive a PipeWire restart or reboot. To reload it
automatically, add this to `~/.bashrc`:

```bash
if command -v pactl >/dev/null 2>&1 && pactl info >/dev/null 2>&1; then
    if ! pactl list sinks short 2>/dev/null | grep -q "[[:space:]]ec_sink[[:space:]]"; then
        /root/m_ws/src/conversation_runtime/scripts/setup_echo_cancel.sh >/dev/null 2>&1
    fi
fi
```

After a restart, just open a shell once and then launch normally.

To load it by hand (no arguments = auto-detect the microphone and speaker; or
pass a source and a sink name from `pactl list short sources/sinks`):

```bash
/root/m_ws/src/conversation_runtime/scripts/setup_echo_cancel.sh [SOURCE SINK]
```

Pass `use_echo_cancel:=false` only to deliberately run without the canceller.
Playback then pins to the raw ALSA card (`alsa_card`, default `2`).

---

## 7. Face display

With `use_face:=true face_sim:=false`, the launch starts the face server
(`node /root/face-server/server.js`, port **3001**) and the real
`face_controller`. Expressions are chosen per reply in real time by a parallel
LLM micro-call, which adds no speech latency. A "thinking" face shows while
Ella generates a reply.

Open the face full-screen on the robot's display:

```bash
chromium-browser --kiosk http://localhost:3001
```

`face_sim:=true` (the default) logs expressions without starting the server.
`face-server/face-testing.html` is a manual expression tester.

---

## 8. Task UI and session chain

`ella-task-ui/` is a static site synced with the robot through Firebase
Realtime Database (set `dbUrl` in `ella-task-ui/config.js`; namespace `/ella_ui/*`). It uses plain REST
and SSE, with no SDK and no build step. The `task_ui` ROS node is the robot
side of the bridge. It is on by default; disable it with `task_ui:=false`.

```bash
cd ella-task-ui
python3 scripts/serve.py        # port 8000; or: python3 -m http.server 8080
# open http://<host>:8000/start.html (or practice.html)
```

| Page | Who | What |
|---|---|---|
| `start.html` / `practice.html` | participant | entry point and 90 s warm-up conversation |
| `task2.html`, `task3.html` | participant | drag-and-drop ranking board. Ella's moves flash a purple badge. |
| `monitor.html` | researcher | read-only: current step, what to launch next (and which model), heartbeats, timers, kit contents |

**Flow**
1. Each robot launch resets its task state in Firebase and starts the
   `task_ui` bridge, which heartbeats `meta/alive_seq` every 3 s.
2. A page's **Start** button stays disabled until the bridge for that page is
   alive.
3. Pressing **Start task** writes `meta/started_at`, the single shared clock.
   Announcements fire at 3:00 left (task-specific), at 90 s, and at time-up.
   The robot is muted instantly at 0:00.
4. Drags and announcements are mirrored into the robot's session
   trace.

**Session chain (counterbalancing).** On `practice.html`, press the researcher
⟳ button and enter the participant ID. Pages then chain practice → task A →
task B, with a researcher **Next task** button on each end screen. Task order
and condition per participant come from `schedule.json` (counterbalanced
task order × condition order; `scripts/xlsx_to_schedule.py` regenerates it
from a schedule spreadsheet, which is not included).

**Robot time awareness.** By default (`robot_time_aware:=false`), Ella never
sees the countdown or the announcements, though the UI popups still appear for
the participant. She always gets a count-up of conversation duration
(`conversation_clock:=false` disables that). Pass `robot_time_aware:=true` to
let her see the countdown.


---

## 9. Head motor calibration

Run this interactively with **no launch active**. Two processes must not
drive the same PCA9685 channels.

```bash
python3 /root/m_ws/src/motor_control/scripts/calibrate_head.py
```

Nudge the head to "looking forward" by eye. Keys: `w`/`s` pitch, `a`/`d` yaw
(2–3°; uppercase = 10°), **ENTER** saves, `q` quits without saving. Offsets are
saved to `motor_control/config/head_forward.json` and applied by
`motor_controller` at every startup (read from `src/`, no rebuild needed).

---

## 10. Outputs and tests

Each session writes a folder under `/root/m_ws/log/pace_matching_traces/`:

- `trace.json`: the conversation, events (including `rate_actuation`,
  `utterance_measured`, `targets_changed`) and the condition stamp;
- `control_trace.json` (both conditions): for every user turn, the user's
  one-minute estimate, the applied targets, whether they were applied, and the
  delivered reply's length and density;
- `raw_video_*.avi`, `raw_audio_*.wav`, and `session.mkv` (muxed at the next
  launch by `video_processing/scripts/finalize_sessions.py`).

Unit tests (policy, Study 1 metric, window estimator, prompt text):

```bash
cd src/pace_matching && PYTHONPATH=. python3 -m pytest -q test
```
