# Voxel Lyric Video

An agent skill that turns a song you have into a vertical 3D block-style lyric video. The sung words build themselves
out of small blocks in time with the vocals, blocky characters act out a new story for every song, and the camera never visibly cuts.

![Four frames from the included demo](docs/demo.jpg)

It works with AI coding agents that support `SKILL.md` skills. Instructions for Claude Code and Google Antigravity are below.

## What you get
- A 1080x1920, 30 fps MP4 with the song, ready for reels and shorts
- Hindi and English lyrics, written down and timed from the song for you to correct
- New characters, places and story each time, planned with you
- A check for hidden or cut-off words, and preview pictures before the long render
- Rendering that can be stopped and continued

## What you need
| | |
|---|---|
| **System** | Windows 10/11 (64-bit Intel/AMD), macOS 14 or newer on Apple Silicon, or 64-bit Intel/AMD Linux. Intel Macs and ARM Linux are not supported. |
| **Tested on** | Windows 11 with an NVIDIA RTX graphics card. macOS and Linux have not been tested yet; reports are welcome. |
| **Graphics card** | NVIDIA recommended, with a current driver. It also runs on the processor alone, but much more slowly. |
| **Disk and internet** | About 6 GB of free space, and about 1.3 GB to download at the first setup |
| **Python** | Any recent Python 3 to start the setup, which then makes its own private Python 3.13 |

## Install
The folder must be called `voxel-lyric-video`, with `SKILL.md` directly inside it.

**Claude Code** (Windows PowerShell, macOS or Linux)

```
git clone https://github.com/SamwitAdhikary/Voxel-Lyric-Video "$HOME/.claude/skills/voxel-lyric-video"
```

**Google Antigravity**

```
git clone https://github.com/SamwitAdhikary/Voxel-Lyric-Video "$HOME/.gemini/config/skills/voxel-lyric-video"
```

For one project only, clone into `.claude/skills/voxel-lyric-video` (Claude Code) or `.agents/skills/voxel-lyric-video` (Antigravity)
inside that project. Without Git, use **Code > Download ZIP** on GitHub, unzip it, and rename the folder to `voxel-lyric-video`.

Then restart the agent, open a folder for your videos, and put your song in it.

## Use
Ask the agent, for example:

> Make a voxel lyric video for song.mp3 from 0:30 to 1:20. The lyrics are in Hindi.

It first asks about the song, lyrics, story, characters, places, on-screen text, ending and quality. You can answer "you decide" to
any question. It then stops for your approval five times: the plan, the lyrics, the story, the preview pictures, and the final render.

The skill checks what is missing, tells you the download size, and **asks before installing anything**. Blender, FFmpeg and the
speech models go into `.voxel-lyric-video` in your home folder.

## Good to know
- The AI model you choose writes the story and scenes, so stronger models give better films. Expect a few rounds of changes.
- Rendering stops if the computer sleeps, but continues where it left off when you run it again.
- Your song is processed on your own computer by these scripts. Your AI agent does see the lyrics and preview pictures.
- **You are responsible for having the right to use a song you publish.**

## What is inside
| Path | What it is |
|---|---|
| `SKILL.md` | The instructions the agent follows |
| `scripts/vlv.py` | The command-line tool: setup, lyrics, preview, render, export |
| `scripts/speech.py` | Vocal separation, lyric transcription and word timing |
| `scripts/engine.py` | The 3D engine: words, characters, props, camera, light |
| `references/` | Guides for the agent on the engine and on story and pictures |
| `examples/demo/` | A complete 16-second film with original lyrics |

## Remove
Delete the skill folder and the `.voxel-lyric-video` folder in your home folder.

## Licence
Everything except the font is free software under the GNU General Public License, version 3 or later. See [LICENSE](LICENSE).
The font Baloo 2 in `resources/` is under the SIL Open Font License 1.1. See [resources/OFL.txt](resources/OFL.txt).

These parts are downloaded during setup and have their own licences: Blender, FFmpeg, Whisper, Omnilingual ASR, UVR MDX-Net, sherpa-onnx, ONNX Runtime and several Python libraries.
