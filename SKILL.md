---
name: voxel-lyric-video
description: Makes a vertical 3D lyric video in a blocky voxel style from a song file, with sung words built out of blocks in time with the vocals, new characters and story scenes for every song, and one continuous camera move, using Blender from Python. Use when the user wants a lyric video, a song animation, a voxel or block-style music video, a reel or short from a song, or wants to change a video made with this skill. Works with Hindi and English lyrics.
license: GPL-3.0-or-later, see LICENSE. Font under SIL OFL 1.1, see resources/OFL.txt
compatibility: Windows or Linux on 64-bit Intel/AMD, or macOS 14+ on Apple Silicon. About 6 GB of disk space and internet for the first setup. NVIDIA GPU recommended.
---

# Voxel lyric video

Turn a song section (best 30 to 60 s) into a 1080x1920 film: blocky characters act out a story, each word
flies together from small blocks as it is sung, and the camera never visibly cuts.

`VLV` below means `python "<this skill folder>/scripts/vlv.py"` (on Windows `py` also works; on macOS and Linux it is usually `python3`).

## Rules
1. **Ask first, act later.** Until the user has said yes to the summary in step 1, do not install, download, create, change or render anything. You may only read files and run `VLV status`, which changes nothing.
2. **There are five stops. At each one, end your turn and wait for a clear yes:** the plan (step 1), lyrics (step 3), story (step 4), preview pictures (step 6), full render (step 7). Silence, or an answer to another question, is not a yes.
3. **If you are unsure about anything that changes the result, ask.** Do not guess names, spellings, lyrics, religion, relationships or the meaning of a request. Decide small technical things (block sizes, exact camera distance) yourself.
4. Always look at the preview images yourself. `check` finds hidden words, not ugly pictures.
5. The visual style stays blocky. Characters, outfits, places, colours and story are **new for every song**. Do not reuse the demo's story.
6. The user supplies the audio file. Do not download songs from YouTube or streaming sites. Remind the user once that they need the right to use the song if they publish the video.
7. Do not edit `scripts/engine.py` for one song. Put new props in that project's `scene.py`.
8. Write to the user in the language they use, in plain words, without code or tool names they do not need.

## Workflow

### 1. Ask everything (STOP 1)
Do this for **every new video**. For a change to an existing video, ask only what is unclear about the change.

First look, without changing anything: list the audio files in the workspace, and check the computer.
- Is Python there? Try `python --version`, then `py --version` (Windows) or `python3 --version` (macOS, Linux). On Windows a message about the Microsoft Store means it is **not** installed.
- If it is, run `VLV status`. It lists what is installed, what is missing, the download size, the graphics card and the free space.

Then ask the questions below, **one group per message**, and wait for the answers before sending the next group. Number them, give 2 to 4
short suggestions for each, and say once that "you decide" is fine for any of them. Skip what the user has already told you.

**Group A: the song**
1. Which audio file? (Name the ones you found. If there is none, ask the user to put it in the folder.)
2. Which part, from when to when? (Suggest 30 to 60 s, such as the chorus. Offer the whole song only with a warning that it takes far longer.)
3. Which language is it sung in? (Hindi and English are supported. For others, say that lettering and timing are not tested.)
4. Do you have the lyrics, or should I write them down from the song for you to correct?

**Group B: the film**
5. Do you have a story in mind, or should I suggest some? Is there a person or memory it is about?
6. Who is in it? How many people, their look, age, clothes and colours?
7. Where does it happen, and what is the mood? (village, city, sea, mountains, school, dream world; day, evening, night, rain; happy, sad, funny)
8. Is there anything that must appear, or must not?

**Group C: text, ending and output**
9. Should the words on screen be in Hindi script or in Roman letters? Any favourite colours?
10. How should it end: a seamless loop, or a name, message or Instagram handle? (Ask for the exact spelling.)
11. Quality: a quick small draft first, or straight to full 1080x1920?
12. **Only if something is missing:** may I install it? State exactly what, how many GB, and where. If Python is missing, say that too.

If an answer is unclear or two answers conflict, ask a short follow-up. Then show a **summary**: every choice, the ones you decided yourself marked
"my choice", what will be installed, and the steps that follow. Ask "Shall I start?" and stop. Start only after a yes. If the user says no to
installing, explain that the video cannot be made without those parts, and stop there.

### 2. Set up and create the project
Only install what the user agreed to.
- **Python missing (Windows):** `winget install -e --id Python.Python.3.13 --scope user`. Then open a new terminal; if `python` is still not found, use `py`, or
  `%LOCALAPPDATA%\Programs\Python\Python313\python.exe`. Without winget, ask the user to install it from python.org with "Add to PATH" ticked.
- **Tools missing:** `VLV setup` (safe to repeat), then `VLV doctor`, which renders a test frame and estimates the time. Open the test image it names.
- **Graphics driver:** never install or change it yourself. If doctor finds no usable GPU on a computer that has one, ask the user to update the driver from the NVIDIA app or nvidia.com, then run doctor again. Ask before continuing on the slow processor.

Put projects in the user's workspace, not in this skill folder:
`VLV new my-song --audio "song.mp3" --start 0:30 --end 1:20`
Save the agreed summary as `my-song/brief.md`. Read it again before steps 4, 5 and 6, and keep to it. Update it when the user changes something.

### 3. Lyrics (STOP 2)
- **No lyrics given:** `VLV transcribe my-song --language hi` writes `my-song/lyrics.txt` (`en` for English). Singing is often misheard. Fix the obvious mistakes, using the "also heard" lines, and put one sung phrase on each line.
- **Lyrics given:** still run transcribe to hear which words fall inside the section, then write the user's words into `lyrics.txt`: only what is sung, in order, with every repeat.
- **Roman letters on screen for a Hindi song:** write each line as `Hindi script | roman words`, with the same number of words on both sides. The left side is used for timing and the right side is shown.
- Show the user the lines, mark the words you are unsure of, and **wait for their corrections or yes**.
- Then `VLV align my-song` writes `words.json`: a number and a start time for each word. For words marked CHECK BY EAR, ask the user.

### 4. Story (STOP 3)
Read `references/story_guide.md`. If the user asked for ideas, offer 2 or 3 in two sentences each and let them pick. Then propose the characters
(looks and outfits), the recurring symbol, and a table with time, words, what happens, place and mood. **Wait for approval** before writing scene code.

### 5. Write `my-song/scene.py`
Read `references/engine_api.md` and `examples/demo/scene.py` first. Build it scene by scene, not all at once.
Take every word time from `film.W(number)`. Never type sung times by hand.

### 6. Check and preview (STOP 4)
- `VLV check my-song` takes seconds. Fix every PROBLEM line.
- `VLV preview my-song` renders small frames into `preview_1.png`, `preview_2.png`... **Open and study every sheet.** For one part: `--frames 200-260`.
- Go through the list in `references/story_guide.md` ("What to look for").
- Fix and repeat until it is clean and matches `brief.md`. Then show the user the sheets, ask what they want changed, and **wait for a yes**.

### 7. Render and export (STOP 5)
- Say how long it will probably take (from doctor), that the laptop must stay plugged in and awake, and that it can be stopped and continued. **Ask whether to start now.** You may ask this together with the preview approval.
- `VLV render my-song` makes 1080x1920 frames. Run the same command again to continue after a stop.
- After a change in one part, use `--frames A-B` for just those frames, including everything the change affects. After a big change use `--fresh`.
- `--quality draft` is fast and small. `--quality high` is slower and cleaner.
- `VLV export my-song` writes `my-song/video.mp4`. Then give the user the path and ask them to watch it once with sound. Ask if they want any changes.

## If something goes wrong
| Message or symptom | Do this |
|---|---|
| not installed yet | Ask the user, then run `VLV setup` |
| no usable GPU | Update the driver; `--device cpu` works but is slow, so ask first |
| scene.py failed | Read the traceback; it is a mistake in the project's `scene.py` |
| rendering keeps failing on GPU | Close other programs that use the GPU, then run render again. Last resort: `--device cpu` |
| finished frames were made with a different scene | Use `--frames A-B` or `--fresh`, as the message says |
| an object slowly drifts when it should be still | Two far-apart keys on it. Animate with `to()` rather than `key()` |
| black patches or flickering surfaces | Two boxes share the same surface, or two `land()` areas are visible together. Offset them slightly or split their spans |
| faces too dark at night | Add `point_light()` about 4 in front of and slightly above them |
| a word is timed wrongly | Edit its `start` in `words.json` |
