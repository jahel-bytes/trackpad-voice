# trackpad-voice

Make a MacBook's Force Touch trackpad talk. It has no speaker: the sound comes from its haptic motor (the Taptic Engine) shaking the glass.

```sh
make
./trackpad-say "Hello, this is your trackpad speaking."
```

It's a robotic, whistly voice. You can follow it best when you already know the sentence.

## Requirements

- A Mac with a Force Touch trackpad (tested on an M2 Pro MacBook Pro, macOS 26)
- Xcode command line tools (`clang`)
- Python 3

## Usage

```sh
./trackpad-say "text"                 # sine-wave speech (default)
./trackpad-say "text" -r 90           # slower (words per minute, default 110)
./trackpad-say "text" -v Samantha     # a different macOS voice as the source
./trackpad-say "text" -m pulse        # formant bursts once per voice pitch cycle
./trackpad-say "text" --gain 0.7      # quieter, less distortion
```

## How it works

1. macOS `say` renders the text to 16 kHz audio.
2. `analyze.py` finds, every 10 ms: loudness, voicing, pitch and the first three formants (the resonant frequencies that make "ah" sound different from "ee"), using LPC.
3. Voiced sounds become three sine tones that follow the formants (sine-wave speech). Hiss sounds (s, f, sh) become bursts of short random high tones.
4. Every tone is pre-equalized with a measured curve of the trackpad's loudness per frequency.
5. `happlay` builds every burst ahead of time, then sends them to the trackpad on schedule.

## The private API

This uses Apple's private `MultitouchSupport` framework. It's undocumented and can change with any macOS update.

| Call | What it does |
|---|---|
| `MTActuatorCreateFromDeviceID(id)` / `MTActuatorOpen` | Open the trackpad's actuator. The ID is the `Multitouch ID` property of the `AppleMultitouchDevice` IOKit service. |
| `MTActuatorActuate(actuator, id, 0, 0.0, 2.0)` | Play a built-in click (IDs 1-6, 15, 16). Rate tops out at about 265 clicks/s. |
| `MTActuationCreateFromDictionary(recipe, NULL)` | Build a custom actuation from a recipe dictionary. |
| `MTActuationActuate(actuation, actuator, 0, 1.0, 1.0)` | Play it. The call takes about 3.7 ms. A new actuation cuts off the previous one; nothing queues. |

A recipe looks like the ones in the trackpad's built-in click library (`MTActuatorGetProductionPlist`):

```text
BaseWaveform:    { Type: Gaussian, Amplitude: 0-~20, DurationMS }
Tones:           [ { Type: Sine | Square, Amplitude: 0-1, DelayMS, DurationMS, FrequencykHz }, ... ]
BaseMultipliers / ToneMultipliers: { Light, Medium, Firm }
```

The Mac turns it into a few bytes, sent to the trackpad firmware (HID report `0x53`), which synthesizes the sound at 24 kHz:

| Bytes | Meaning |
|---|---|
| 0 | Number of tones |
| 1 | Gaussian amplitude |
| 2 | Gaussian duration, in samples |
| 5 per tone | type (1 sine, 2 square), amplitude 0-255, delay in samples, duration in samples, period in samples minus 1 |

So each tone lasts at most 255 samples (10.6 ms), can start at most 10.6 ms late, and has a frequency of 24000 / period (94 Hz up to several kHz). A burst holds up to 11 tones (60-byte buffer). Durations and periods are rounded to the nearest sample.

The firmware starts and stops tones abruptly. A tone that ends mid-cycle makes a click that rings the glass at its resonant frequencies, so every tone here lasts a whole number of periods and starts and ends on a zero crossing.

## Calibration

The trackpad's loudness varies a lot with frequency: strong at 280-400 Hz and at 1.55 kHz and 2.4 kHz, weak below 250 Hz and above 3.5 kHz. `analyze.py` stores a curve measured with the built-in microphone. To measure your own:

```sh
ffmpeg -f avfoundation -i ":0" -t 14 -ac 1 -ar 48000 sweep.wav & sleep 0.4
.venv/bin/python calibrate/sweep.py | ./happlay
.venv/bin/python calibrate/response.py sweep.wav
```

Paste the printed `RESP_HZ` / `RESP_DB` into `analyze.py`. Your terminal app needs microphone permission.

## Limits

- The glass resonances and the motor's distortion blur some vowels. Pushing a weak frequency hard creates harmonics that land on a resonance.
- Consonants are rough imitations.
- Voices above about 260 Hz don't fit the `pulse` mode.
