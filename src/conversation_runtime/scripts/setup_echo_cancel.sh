#!/usr/bin/env bash

set -uo pipefail

say() { printf '%s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

command -v pactl >/dev/null || die "pactl not found — PulseAudio/PipeWire is not installed."

if ! pactl info >/dev/null 2>&1; then
    die "pactl cannot reach a sound server. Is PulseAudio running for this user?
     Try:  pulseaudio --start    (or systemctl --user start pulseaudio)"
fi

unload_existing() {
    local ids
    ids=$(pactl list short modules 2>/dev/null | awk '/module-echo-cancel/ {print $1}')
    for id in $ids; do
        say "  unloading existing module-echo-cancel (#$id)"
        pactl unload-module "$id" 2>/dev/null || true
    done
}

if [[ "${1:-}" == "--off" ]]; then
    say "Tearing down echo cancellation..."
    unload_existing
    say "Done. Remember to launch with the default alsa_card:=2 again."
    exit 0
fi

say "== current devices =="
say "sources (inputs):"
pactl list short sources | sed 's/^/  /'
say "sinks (outputs):"
pactl list short sinks | sed 's/^/  /'
say ""

MIC="${1:-}"
SPK="${2:-}"

if [[ -z "$MIC" ]]; then
    MIC=$(pactl list short sources | awk '$2 ~ /platform/ && $2 !~ /monitor|echo|ec_/ {print $2; exit}')
    if [[ -z "$MIC" ]]; then
        MIC=$(pactl get-default-source 2>/dev/null)
        [[ "$MIC" == *echo* || "$MIC" == *ec_* || -z "$MIC" ]] && MIC=$(
            pactl list short sources | awk '$2 !~ /monitor|echo|ec_/ {print $2; exit}')
    fi
fi
if [[ -z "$SPK" ]]; then
    SPK=$(pactl list short sinks | awk '$2 !~ /monitor|echo|ec_|sunshine/ {print $2; exit}')
    [[ -n "$SPK" ]] || SPK=$(pactl get-default-sink 2>/dev/null)
fi

[[ -n "$MIC" ]] || die "could not determine a microphone; pass it explicitly"
[[ -n "$SPK" ]] || die "could not determine a speaker; pass it explicitly"

say "== using =="
say "  mic     : $MIC"
say "  speaker : $SPK"
say ""

unload_existing

AEC_ARGS="analog_gain_control=0 digital_gain_control=1 \
noise_suppression=1 voice_detection=0 extended_filter=1"

say "loading module-echo-cancel (aec_method=webrtc)..."
if ! pactl load-module module-echo-cancel \
        aec_method=webrtc \
        aec_args="$AEC_ARGS" \
        source_master="$MIC" \
        sink_master="$SPK" \
        source_name=ec_source \
        sink_name=ec_sink \
        source_properties=device.description=EchoCancelledMic \
        sink_properties=device.description=EchoCancelledSpeaker >/dev/null 2>&1; then
    say ""
    die "failed to load module-echo-cancel.
     Most likely the module is not installed. On Debian/Ubuntu it ships with the
     'pulseaudio' package; PipeWire users want 'pipewire-pulse' plus
     'module-echo-cancel' support. Check with:
         pactl list modules short | grep echo
     Retry manually to see the real error:
         pactl load-module module-echo-cancel aec_method=webrtc \\
             source_master=$MIC sink_master=$SPK"
fi

pactl set-default-source ec_source
pactl set-default-sink ec_sink

say ""
say "== verification =="
if pactl list short sources | grep -q ec_source; then
    say "  ec_source present   : yes"
else
    die "ec_source did not appear — the module loaded but produced no source"
fi
say "  default source      : $(pactl get-default-source)"
say "  default sink        : $(pactl get-default-sink)"
CH=$(pactl list sources | awk '/Name: ec_source/,/Channel Map/' | awk '/Sample Specification/ {print $NF}')
say "  ec_source format    : ${CH:-unknown}"

cat <<'EOF'

== next ==

1. Launch with ALSA pinning OFF, so playback goes through the canceller's sink.
   Without this, audio bypasses PulseAudio, the AEC never sees what is being
   played, and it silently does nothing:

     ros2 launch pace_matching pace_matching.launch.py \
         condition:=baseline use_face:=false alsa_card:=-1

2. Measure whether it actually worked:

     python3 scripts/measure_echo.py

   Above ~25 dB of echo return loss means open-mic conversation should be
   comfortable. Below ~10 dB, the robot will still hear itself.

3. To undo:  ./setup_echo_cancel.sh --off
EOF
