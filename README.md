# ComfyUI Workflows – a Pipe function for Open WebUI

Exposes every ComfyUI workflow in a directory as its own **model** in Open WebUI.
Type a prompt, add a few flags, get images back in the chat – no ComfyUI UI, no
node fiddling for end users.

```
A tabby cat chasing a butterfly in a meadow --ar 16:9 --batch 2 --seed 42
```

Built for a small self-hosted setup (Open WebUI + ComfyUI + Ollama on the same
box), including non-technical family members as users. That shaped a lot of the
design: strict validation instead of silent failure, defaults that survive
across chats, and a manual reachable from inside the chat. A local LLM can
write whole series of prompts that are then rendered one after another.
Optionally the pipe shares the GPU with chat models through the
[Alpaka Ollama Log Proxy](https://github.com/WolfgangW77/Alpaka-Ollama-Log-Proxy).

> **Language note:** the code, comments and this README are English. The
> **user-facing texts** (help output, in-chat manual, status and error
> messages, valve descriptions) are **German**, because that is what the
> people using this instance speak. They are plain strings in the source and
> easy to translate if you need another language. The instructions for the
> prompt LLM of the image series (valves `series_system*`) are English, like
> the prompts it writes.

## Features

- **One workflow = one model.** Drop an API-format workflow JSON into a
  directory; it shows up in the model picker under its file name. No restart
  needed – files are re-read when they change.
- **Flags in the prompt.** `--ar`, `--mp`, `--batch`, `--steps`, `--seed`,
  `--cfg`, `--guidance`, `--no` (negative prompt), `--translate`, `--triggers`,
  `--arauto`. Flags start with `--` or the em dash `—` (Open WebUI turns
  `--` into it); since v0.15.0 the en dash `–` no longer starts a flag.
  Values that cannot be used are dropped with a note in the info line –
  since v0.16.2 also a non-numeric `--seed` and an unreadable `--ar` on
  workflows with plain width/height nodes.
- **Workflow-specific flags via markers.** Rename any node in ComfyUI to
  `PIPE_something` (or `PIPE_something:field`) and it becomes `--something`.
  Markers on model files (`PIPE_VAE`, `PIPE_MODEL`, `PIPE_CLIP`) accept a
  fragment of the file name and are matched against ComfyUI's option lists.
- **LoRA control.** `--lora1 0.4` sets strength, `--lora1 cat_v1` swaps the
  file by name fragment, `--lora1 cat_v1:0.8` does both. `PIPE_LOCK …` on a
  LoRA loader keeps it out of the numbering. Trigger words per LoRA are
  appended automatically (valve `lora_triggers`, only for LoRAs with a
  strength other than 0); `--triggers 0` switches them off per message or
  as a saved default.
- **Option listing.** Any flag with an option list gets a listing twin:
  `--loras`, `--vaes`, `--models`, `--ars`, a search term behind it filters the
  output.
- **Persistent defaults.** A message consisting only of flags saves them as
  defaults – per user and per workflow, valid in every chat. A flag without a
  value resets that entry; `--reset` clears all. Precedence:
  message > defaults > user valves > workflow file.
- **Validation before it hurts.** Values are checked against ComfyUI's option
  lists when saving *and* when rendering, so nothing is accepted in one place
  and rejected in the other.
- **Audio workflows (ACE-Step).** Workflows with an audio output take their
  own path: tags as text, lyrics from the first line starting with `[`,
  music flags (`--bpm`, `--tonart`, `--dauer`, `--temp`, `--format` …), the
  song as a player in the chat. Style templates (`--stil`) for all users,
  maintained in the chat. See [Audio workflows](#audio-workflows).
- **Optional prompt translation** via a local Ollama model, with quoted text
  protected from translation (useful for lettering in the image).
- **Image series.** `brief --serie 10` lets a local LLM write ten English
  image prompts as an editable list in the chat; `--los` renders them in
  that order, each image appearing as soon as it is done. For image
  workflows the LLM sees the input photo. Optionally driven by spoken
  commands at the end of a dictation ("… Serie zehn Bilder Querformat
  sofort starten"). See [Image series](#image-series).
- **Image editing workflows.** Attach an image; if the workflow has an image
  input (`PIPE_IMAGE` or a `LoadImage` node), the image alone is enough – no
  prompt required.
- **Several images at once.** Attach up to `max_images` (default 8) images
  to one message: each is processed with the same prompt and flags, one
  ComfyUI job per image, and the results appear in the order of the
  images, each as soon as it is done. Each image gets its own format (unless `--ar` is set); a fixed seed
  applies to all, otherwise each gets a new one. A failed image is reported
  and the next one follows; three failures in a row end the request. More
  images than allowed are refused as a whole. The workflows need no change.
- **Edit series.** `--editserie` sends the attached image(s) through a list
  of editors from the user valve `edit_series_models` (comma separated, a
  unique part of the name is enough, an exact name wins). An editor is a
  workflow of this pipe or a workspace model built on one – its system
  prompt is the edit instruction (own models only; admins can use all).
  For a workflow the pipe takes the system prompt and display name set
  directly on that model in the admin settings; both the display name and
  the file name can be used in the list.
  The model the message goes to does not matter. Image 1 goes through
  every editor, then image 2 …; per image a table `Editor | Original |
  Ergebnis`, streamed as each job finishes, the GPU slot held for all. Typed
  text is appended to every system prompt and translated once; typed flags
  apply to every editor, saved defaults come from each editor's workflow.
  Unknown or ambiguous entries stop everything before the first job; an
  editor that failed twice is skipped for the remaining images; three
  failures in a row end the series. Images × editors above `max_edit_jobs`
  (default 24) are refused as a whole.
- **Original next to the result.** For workflows with an image input
  (one image, several images, image series) every result block shows the original again
  first (user valve `show_original`, default on). It links the file Open
  WebUI already stored on upload, so nothing is copied; only when no file id
  fits (e.g. a temporary chat) the original is stored once per request.
  By default original and result stand side by side in a table, one row
  per result image (`compare_side_by_side`, off = stacked). Both are
  shown equally wide, whatever their pixel sizes: Open WebUI would share
  the table width in proportion to the pixel width of the images, so the
  pipe puts an invisible spacer image (transparent, inline, no file) into
  the cells; an image narrower than its column keeps its own size. In the
  `--editserie` table the editor name stands at the top of its row.
- **Before/after slider.** Below the answer every result with an original
  gets a slider: drag the dividing line (mouse, finger, arrow keys), switch
  it between vertical and horizontal, full screen button. It is an Open
  WebUI embed (sandboxed iframe) with JPEG previews embedded in the page
  (`slider_size`, default 1024 px), so it adds no files but makes the chat
  entry larger (roughly 100–300 KB per slider). User valve
  `compare_slider`, default on. Needs Pillow (ships with Open WebUI). All
  sliders of an answer sit in one grid, `slider_columns` columns (default
  2, never more than there are sliders).
- **Aspect ratio from the image.** For workflows with an image input the
  output format follows the attached image: the pipe reads its dimensions
  and picks the closest entry from the `ResolutionSelector` (or sets
  width:height directly for plain latent nodes). An explicit `--ar` always
  wins; `--arauto 0` switches it off per message or as a saved default,
  the `auto_ar` user valve per user, `auto_ar_from_image` globally.
- **Per-model system prompt.** The system prompt of an Open WebUI workspace
  model is prepended to every job. Typed text extends it. Handy for
  "make this cat look like *our* cat" style presets.
  Blocks Open WebUI itself adds to the system message – attached-file
  descriptions, the `<memory_context>` block of the memory feature, the
  `[CONVERSATION SUMMARY]` of Context Compaction – are stripped first, so
  neither memories nor chat summaries leak into the image prompt.
- **GPU sharing with chat models (optional).** With Alpaka (v5.3+) the pipe
  takes a GPU slot before the translation step and holds it through the
  ComfyUI job, so image and chat jobs don't fight over VRAM. While it waits,
  the status line shows the position in Alpaka's queue, and the stop button
  cancels the wait. The slot is released on every end path (success, error,
  timeout, stop) and kept alive by a heartbeat; the slot holder's own
  translation requests are let through immediately. Uploads and option
  queries run before the slot is taken, and waiting for the slot does not
  count against `timeout_seconds`. An image series holds its slot for all
  of its images; writing the prompt list needs no slot.
- **Several ComfyUI instances, series in parallel (optional).** If Alpaka
  (v5.5+) knows more than one ComfyUI instance – typically one per graphics
  card – it hands out one image slot per instance and tells the pipe where
  to render. A single image renders on the assigned instance. Everything
  that consists of several jobs – `--serie`/`--los`, `--editserie`, several
  input images – takes one slot per reachable instance and spreads its jobs
  over them: whichever card is free takes the next open job, so the faster
  card renders more, and the output stays in the usual order. Status line
  and info line name the card. A job that fails on one instance is tried
  once more on another. See
  [Several ComfyUI instances](#several-comfyui-instances).
- **Jobs are withdrawn, not orphaned.** The stop button, the compute cap
  (`timeout_seconds`) and a lost connection while waiting for the result all
  withdraw the job from ComfyUI before the GPU slot is released: pending jobs
  are deleted from the queue, the running one is interrupted (only if it
  really is ours). The outcome is reported in the chat.
- **Admin clean-up and clean handover.** Admin-only flags handled inside the
  pipe, without slot, translation or ComfyUI job – they also work when every
  chat model is stuck: abort running Ollama requests, unload Ollama models,
  free ComfyUI's VRAM, and view or switch Alpaka's clean handover (automatic
  VRAM hand-back between Ollama and ComfyUI, Alpaka v5.4+). See
  [Admin commands](#admin-commands).
- **Robustness.** One automatic retry on sporadic ComfyUI execution errors,
  queue position in the status line, tracebacks clipped in the middle so the
  actual cause stays visible, unique upload names so queued jobs don't
  overwrite each other's input image.
- **Auto titles for image-only chats.** Chats without typed text get
  `YYYYMMDD HH:MM <model name>` as title – only if they have none yet.
  Open WebUI sets the title again after the first answer; with the task
  model set to "current model" it asks the pipe, which then returns the
  same title (otherwise an image-only chat could end up untitled).
- **Images stored as files** in Open WebUI's file storage (with automatic
  fallback to inline Base64), with the MIME type taken from the file name
  (PNG, JPEG, WebP, GIF).

## Requirements

- Open WebUI (Pipe functions with `__event_emitter__`, `__task__` and
  `__metadata__` support – any reasonably recent version)
- ComfyUI reachable from the Open WebUI container over HTTP
- Python package `aiohttp` (declared in the function header; Open WebUI
  installs it). Pillow is used for reading image dimensions if present
  (it ships with Open WebUI); without it a small built-in header parser
  covers PNG, JPEG and WebP.
- Optional: Ollama for prompt translation and for the image series (any
  recent version with JSON-schema `format` support; for image workflows the
  series model must be able to process images); the `ResolutionSelector`
  custom node if you want `--ar` with named presets
- Optional: the [Alpaka Ollama Log Proxy](https://github.com/WolfgangW77/Alpaka-Ollama-Log-Proxy)
  for GPU sharing – v5.3+ for the slot, v5.4+ for `--handover`.
  **`use_alpaka_proxy` is on by default:** without Alpaka, switch it off,
  otherwise every image job ends with a clear "no GPU slot" error.

## Installation

1. In Open WebUI go to **Admin Panel → Functions → +** and paste the contents
   of `comfyui_workflows.py`. Save and enable it.
2. Create the workflow directory inside the Open WebUI data volume:
   `/app/backend/data/comfy_workflows`
3. Set the **Valves** (gear icon on the function), at least `comfy_url`.
   Without Alpaka: switch `use_alpaka_proxy` off and, if you want
   translation or image series, point `ollama_url` at Ollama directly
   (usually port 11434). For image series set `series_model`.
4. Export a workflow from ComfyUI and drop it into the directory (see below).
5. Pick the new model in a chat and send `--help`.

## Preparing a workflow in ComfyUI

1. Rename the node that receives the prompt text to `PIPE_PROMPT`.
   (If you don't, the pipe tries to find the positive prompt via the
   sampler – but explicit is better.)
2. Optional markers:
   - `PIPE_NEGATIVE` – negative prompt node, enables `--no`
   - `PIPE_IMAGE` – image input for editing workflows
   - `PIPE_PROMPT_RESULT` – a text output node whose result (e.g. a refined
     prompt) is shown under the image
   - `PIPE_LOCK …` – on a LoRA loader: fixed, not exposed as `--loraN`
   - `PIPE_INTERNAL …` – the node is removed from the job before it is
     sent to ComfyUI (preview/debug outputs that should stay in the
     canvas and out of the chat; dead-end nodes only)
   - `PIPE_NAME` or `PIPE_NAME:field` – any other node: becomes `--name`
3. Run the workflow once successfully, then **Workflow → Export (API)**.
   The normal save format is rejected with a clear message.
4. Copy the file to the workflow directory. The file name becomes the model
   name.
5. Send `--help` in a chat with the new model. It lists what was detected –
   including problems such as a missing image output node or a marker
   pointing at a non-existent field.

Detected automatically by `class_type`: seed (RandomNoise, KSampler, …),
steps (BasicScheduler, KSampler), cfg (CFGGuider, KSampler), FluxGuidance,
resolution (EmptyLatentImage, EmptySD3LatentImage, ResolutionSelector, plus
any node with plain width/height inputs), LoRAs (LoraLoader,
LoraLoaderModelOnly), image input (LoadImage), image outputs (SaveImage,
PreviewImage, …).

After re-exporting a workflow, send `--help` again – node IDs and therefore
LoRA slot numbers can shift, and stale defaults may need a `--reset`.

## Usage in the chat

| Command | Effect |
|---|---|
| `--help` | What the pipe detected in this workflow, available flags, saved defaults |
| `--anleitung` | Full manual (admins get an extra section) |
| `--loras`, `--vaes`, `--ars`, … | List options; add a search term to filter |
| `--reset` | Delete all saved defaults for this workflow |
| `--arauto 0/1` | Aspect ratio from the attached image off/on (image workflows only) |
| `brief --serie 10` | Let the prompt LLM write a list of 10 prompts (see [Image series](#image-series)) |
| `--los`, `--los 1,3,7` | Render the latest prompt list in the chat, or a selection of it |
| images + `--editserie` | Send every attached image through the editors in `edit_series_models` |
| flags only, no prompt | Save these flags as defaults |
| `--flag` without value | Reset that one entry (permanently when saving, once when rendering) |

Turn on the user valve **show_prompt** at first – it adds an info line under
every image with everything the pipe did (seed, resolution, translation,
LoRAs, title handling …). That line is where every "why did it do that?"
question gets answered.

### Admin commands

Restricted to the Open WebUI role `admin` and listed in `--help` /
`--anleitung` for admins only. They run inside the pipe – no GPU slot, no
translation, no ComfyUI job – need only `proxy_url` (or `comfy_url` for
`--unload-comfy` without Alpaka) and work with `use_alpaka_proxy` off.

| Command | Effect |
|---|---|
| `--kill-ollama-tasks` | Abort all running Ollama requests via Alpaka |
| `--unload-ollama [name]` | Unload Ollama models via Alpaka (`keep_alive` 0); without a name all of them, a name fragment selects one |
| `--unload-comfy` | ComfyUI's `/free`: unload models, clear the execution cache – on every instance Alpaka (v5.5+) knows, plus the one from `comfy_url`; an instance that is not running is reported |
| `--handover` | Show the state of Alpaka's clean handover |
| `--handover on\|off\|custom` | Set the clean-handover mode |
| `--handover-comfy 0/1` | Free ComfyUI's VRAM before chat jobs (switches the mode to `custom`) |
| `--handover-ollama 0/1` | Unload Ollama models before image jobs (switches the mode to `custom`) |

Order in an emergency: first kill (stops what is computing), then unload
(frees VRAM on the Ollama and/or ComfyUI side). Handover changes are
persisted by Alpaka; no proxy restart needed.

## Audio workflows

Since v0.17.0 a workflow with an audio output node (`SaveAudio`,
`SaveAudioMP3`, `SaveAudioOpus`, `SaveAudioAdvanced`, `PreviewAudio`) and no
image output is an audio workflow. Built and tested with ACE-Step 1.5
(`TextEncodeAceStepAudio1.5`, `EmptyAceStep1.5LatentAudio`); the pipe finds
the fields by node type, no `PIPE_` markers needed.

A message:

```
Irish folk pub song, male tenor, fiddle --bpm 120 --tonart d major
[Chorus - Lead Vocal & Group Sing-Along]
Sing along, sing along
[Verse 1 - Lead Vocal]
...
--sprache en --dauer 180
```

- **Tags:** the text before the first line that starts with `[`.
- **Lyrics:** from that line to the next flag or the end. `--` and `—`
  start a flag everywhere, so lyrics must not contain them. Placeholders
  such as `(Text)` stop the job with a hint.
- No translation, no image input; the model's system prompt goes in front
  of the tags.

| Flag | Field |
|---|---|
| `--bpm 120` | `bpm` (10–300) |
| `--tonart D major` | `keyscale`, matched against ComfyUI's list |
| `--takt 3` | `timesignature` (2, 3, 4, 6) |
| `--sprache de` | `language` |
| `--dauer 210` | `duration` of the encoder **and** `seconds` of the latent |
| `--temp 0.6` | `temperature` |
| `--lm-cfg 2` / `--top-p 0.9` | `cfg_scale` / `top_p` of the encoder |
| `--format flac\|mp3\|opus` | `SaveAudioAdvanced` (quality in `format.quality`, removed for flac) |
| `--qualität 320k` | mp3: V0, 128k, 320k; opus: 64k–320k |
| `--batch 2` | `batch_size` of the latent, capped by `max_batch_audio` |
| `--seed`, `--steps`, `--cfg` | as for images; a seed fed by a primitive node is set at the source, so sampler and encoder vary together |
| `--start` | run with the workflow's values when neither tags nor lyrics are typed |

Saved defaults and `--reset` work as for images. The file goes to Open
WebUI's file storage and shows as a player plus download link (a ComfyUI
address would be refused cross-site behind a reverse proxy).

### Style templates

One file for all users and all audio workflows:
`/app/backend/data/comfy_audio_styles.json`. Each template holds title,
description, tags, a lyrics skeleton with placeholders, music flags and who
changed it last.

| Command | Effect |
|---|---|
| `--stile` | List all templates |
| `--stil-zeigen irish` | Tags, values and a copyable lyrics skeleton |
| `--stil irish` + lyrics | Run with the template; without own tags its tags apply |
| `--stil irish` without lyrics | Show the template instead of running |
| `--stil irish --start` | Run with the template and the workflow's lyrics |
| `--stil-speichern name` | Tags, lyrics and music flags of this message become a template; with `--stil other` a changed copy; `--titel`, `--beschreibung` optional |
| `--stil-speichern name --überschreiben` | Replace an existing template (admins only) |
| `--stil-löschen name` / `… --ja` | Delete, with confirmation (admins only) |

A unique start of the name is enough (`--stil iri`). Layers, the last wins:
workflow file < saved defaults < style < message. A flag without a value
still means "use the workflow's value".

The file is written atomically (temp file + `os.replace`, with a lock).
If it is broken (hand edit), the pipe reports it and does not write into
it until it is fixed.

## Image series

A local LLM turns a brief into a list of image prompts; the pipe then
renders them one after another with the selected workflow. Works with every
workflow model.

```
A cat in the four seasons, photo style --serie 10
```

1. **Write the list.** `--serie N` (default 10, at most `series_max`) asks
   `series_model` via `ollama_url` for N English prompts. The JSON schema
   of the request demands exactly N entries (Ollama's structured output
   enforces it; models otherwise tend to stop early on long lists). The
   answer is streamed and the status line counts the words as they
   arrive. While the request still waits in Alpaka's queue, the status
   line shows the usual queue text of the Ollama-Status filter
   (`Serie: Warteschlange: noch 1 laufende Anfrage vor deiner ...`);
   the pipe tags the request with `x_owui_tag` for that (only with
   `use_alpaka_proxy` on). The list
   shows up as a numbered list with a header:

   ```
   **Prompt-Serie** · Krea2 · 10 Prompts · Format: je Prompt vom LLM gewählt · Länge: ~60 Wörter (Ø 57)

   Vorgabe: A cat in the four seasons, photo style

   1. [16:9] Photo of a black British shorthair cat in fresh spring grass ...
   2. [3:2] ...
   ```

2. **Check and edit.** Open WebUI's edit function works on the list – the
   pipe reads the visible text back from the chat history, so the edited
   version is what gets rendered. One line per prompt, `N. [ratio] text` or
   `N. text`.
3. **Render.** `--los` renders the whole list, `--los 1,3,7` the given
   numbers. `--serie N --nowait` (or `--serie N --los`) writes the list and
   renders right away; a later `--los 4` re-renders a single entry.

**Rendering.** The GPU slot is held for the whole series (with several
ComfyUI instances at Alpaka: one slot per instance, the images spread over
them, see [Several ComfyUI instances](#several-comfyui-instances)). Each
image appears as soon as it is done, with its prompt and the format above it
(`**Nr. 3** · Format 16:9 (LLM) · Bild 2/3`). A failed image is reported and
the series continues; three failures in a row or ComfyUI being unreachable
end it. The stop button ends the series and withdraws the running job;
finished images stay.

**The list request** runs without a GPU slot as a normal request through
Alpaka, asks for JSON with a schema (`format`) with thinking switched off,
and has no read timeout (it may wait in Alpaka's queue; the stop button
cancels it). A cut-off answer (`done_reason` "length" or incomplete JSON)
is reported – lower the count or the length, or raise `series_num_ctx`.

**When an attempt fails** (list request and translation alike): a request
that failed – for example because Ollama's runner crashed while loading the
model – is repeated once, unchanged, so thinking stays off. The reason is
shown: for the list under "Hinweise" (`ein Anlauf an das Prompt-Modell ist
gescheitert (…) und wurde wiederholt`), for the translation in the info
line; the status line says `Serie (2. Anlauf): …` meanwhile. The think
switch is only left out if Ollama says the model has none ("does not
support thinking"). An answer that arrived but cannot be used (empty, no
valid JSON) is asked for again with the instruction inside the prompt
instead of the system role. A second failure ends the request with
Ollama's own message.

**Length.** `--words N` or the user valve `series_words` (default 60,
`0` = no target, at most 500) sets the approximate length per prompt in
English words. The header shows target and achieved average. Models tend
to shorten the single prompts of long lists, so from a total of
`series_total_hint` words (prompts × length, default 600) the request
adds that about N words are expected in total and that individual prompts
must not be shortened to save space; with `show_prompt` the info line
notes it.

**Format.** First match wins: `--ar` (message or saved default) → input
image → `aspect_ratio` user valve → the LLM picks one per prompt (from the
`ResolutionSelector` entries, or `series_ar_options` for plain width/height
workflows) → workflow file. A fixed format is named once in the header
(`Format: 1:1, fixiert über User-Valve`) and the LLM is not asked. Every
request tells the LLM not to put formats into the prompt text. Above and
below each image the format appears in short form: `Format 1:1 (User-Valve)`,
`(--ar)`, `(Vorgabe)`, `(Bild-Input)`, `(LLM)` or `Format wie Workflow`.

**All other flags** (`--lora1`, `--seed`, `--batch`, markers …) are taken
1:1 for every image. Flags on the `--los` message override those of the
`--serie` message, which override saved defaults. A fixed seed applies to
every image of the series, otherwise each image gets a new one. `--batch`
applies per prompt. There is no translation step – the LLM writes English.
The system prompt of a workspace model goes to the LLM as fixed
requirements for every prompt.

**Image workflows** (with `PIPE_IMAGE` / `LoadImage`):

- The photo belongs on the `--serie` message; without it the pipe stops
  right away, before any prompt is written.
- A series takes exactly one photo: two or more on the `--serie` or
  `--los` message are refused (for several photos with the same prompt,
  send the message without `--serie`).
- The pipe first checks via Ollama's `/api/show` whether `series_model`
  can process images. If not, it says so and writes no list; if the check
  itself fails, the image goes anyway with a note.
- Photos larger than 1536 px on the long side are scaled down (JPEG,
  EXIF orientation applied) before they go to the LLM.
- `--bildart edit` (default) asks for short edit instructions – for
  workflows where the image model sees the photo. `--bildart control` asks
  the LLM to describe the subject of the photo concretely – for structure
  workflows like depth control, where the image model only sees the shape.
  Save it once per workflow as a default (`--bildart control`). The header
  names the mode (`Bildart: control`).
- `--los` reuses the photo of the `--serie` message; a photo attached to
  `--los` replaces it.

### Spoken commands

With the user valve `voice_commands` (default off), a dictated text – e.g.
via Open WebUI's Whisper speech-to-text, which often sets no punctuation –
may end with commands after the signal word "Serie". The pipe turns them
into flags, so a dictation can be sent without editing:

| Spoken (German) | Flag |
|---|---|
| a number right after "Serie", "zehn Bilder", "10 Prompts", "5 Stück" | `--serie N` |
| "130 Worte", "mit je 150 Wörtern" | `--words N` |
| "Querformat" / "Hochformat" / "quadratisch" | `--ar 16:9` / `--ar 9:16` / `--ar 1:1` |
| "sofort starten", "sofort" | `--nowait` |
| "Serie los", "Serie los 1, 3 und 5" | `--los`, `--los 1,3,5` |

```
Eine Katze läuft über eine Straße Serie 10 Bilder 130 Worte quadratisch sofort starten
```

becomes the brief "Eine Katze läuft über eine Straße" with
`--serie 10 --words 130 --ar 1:1 --nowait`.

- Numbers as digits or German number words up to 500 ("hundertfünfzig").
  Fillers ("und", "bitte", "mit", "je", "jeweils", "von", "im", "in",
  "als", "lang", "Nummer") and punctuation are skipped.
- The command part starts at the last "Serie" that is directly followed by
  a command; everything after it must be understood. Otherwise the pipe
  stops with a message naming the unknown words – nothing is started.
  "Eine Serie von Leuchttürmen" stays normal text.
- "Serie los" after a brief works like `--nowait`.
- Typed flags win (with a note). The generated flags behave exactly like
  typed ones and are listed as a note (`Sprachbefehle: …`); `--los` reads
  the dictated `--serie` message the same way, so a spoken format still
  applies.

## Valves

**Admin valves** (gear icon on the function):

| Valve | Default | Meaning |
|---|---|---|
| `comfy_url` | `http://host.docker.internal:8189` | ComfyUI base URL. With several instances at Alpaka: the instance for uploads and option lists; rendering happens where Alpaka assigns the slot |
| `timeout_seconds` | `900` | Compute cap from submission; on expiry the job is withdrawn from ComfyUI. `0` = no cap. Waiting for the GPU slot does not count; fixed transport timeouts (connect 10 s, read 120 s) detect dead connections |
| `max_batch` | `8` | Upper limit for `--batch` |
| `max_batch_audio` | `4` | Upper limit for `--batch` in audio workflows |
| `max_images` | `8` | Maximum number of attached images per request for image workflows (one job per image); more are refused as a whole. Image series take exactly one image |
| `max_edit_jobs` | `24` | Edit series: maximum jobs per request (images × editors, `--batch` not counted); more are refused as a whole |
| `retry_on_error` | on | Retry once on a ComfyUI execution error |
| `store_images_as_files` | on | Store images in Open WebUI's file storage instead of inline Base64 |
| `ollama_url` | `http://host.docker.internal:11435` | Base URL for translation – Alpaka by default; without Alpaka Ollama directly (usually port 11434) |
| `proxy_url` | `http://host.docker.internal:11435` | Alpaka base URL (slot and admin endpoints) |
| `use_alpaka_proxy` | on | Take a GPU slot before every image job; if Alpaka is unreachable while on, the job fails with a clear message instead of rendering ungated |
| `parallel_series` | on | Spread series (`--serie`/`--los`, `--editserie`, several input images) over all reachable ComfyUI instances Alpaka (v5.5+) knows. Off = a series uses one instance, the other stays free for further image jobs |
| `instance_file_suffix` | empty | Addition to the output file names per ComfyUI instance where Alpaka knows several: `Name=addition`, separated by commas or line breaks (`RTX 5070 Ti=a, RTX 5060 Ti=b` gives `ComfyUI_a_00012_.png`). Empty = the instance name in lower case (`ComfyUI_rtx-5070-ti_00012_.png`). Letters, digits and hyphens; a leading digit gets an `i` in front; the same addition for two instances is ignored |
| `translate_model` | empty | Ollama model for translation; empty = no translation |
| `translate_keep_alive` | `5m` | How long the translation model stays loaded |
| `translate_system` | built-in | System instruction for the translation (a glossary fits in here) |
| `lora_triggers` | empty | One `name_fragment \| trigger word` per line |
| `auto_ar_from_image` | on | Aspect ratio from the attached image, globally |
| `series_model` | empty | Ollama model that writes the prompt list for `--serie`; empty = image series off. For workflows with an image input it must process images (checked via `/api/show`) |
| `series_keep_alive` | `0` | How long the prompt model stays loaded after the list (GPU work follows anyway) |
| `series_num_ctx` | `0` | Context size (`num_ctx`) of the list request; `0` = Ollama's or the model's setting |
| `series_system` | built-in | Instruction for the prompt LLM, workflows without image input |
| `series_system_edit` | built-in | Instruction with input image, `--bildart edit`: short edit instructions |
| `series_system_control` | built-in | Instruction with input image, `--bildart control`: describe the subject of the photo |
| `series_max` | `20` | Upper limit for `--serie N` (counts prompts, not images) |
| `series_ar_options` | `1:1, 4:3, 3:4, 3:2, 2:3, 16:9, 9:16` | Formats the LLM may pick for workflows without `ResolutionSelector` |
| `series_total_hint` | `600` | From this total (prompts × length in words) the list request asks the LLM not to shorten individual prompts; `0` = off |

The pipe appends count, length, the total length hint, the format ban,
fixed requirements and the allowed formats to the `series_system*` texts itself, so these valves only
hold the actual instruction.

**User valves** (slider icon in the chat): `aspect_ratio`, `megapixels`,
`batch_size`, `steps`, `seed`, `translate`, `show_prompt`, `auto_ar`,
`series_words` (prompt length for image series, default 60),
`voice_commands` (spoken commands at the end of a dictation, default off),
`show_original` (show the original again before every result with several
input images and in image series, default on), `compare_side_by_side`
(original and result as a table side by side, default on),
`compare_slider` / `slider_size` / `slider_columns` (before/after
sliders with the answer, default on / 1024 px / 2 columns),
`edit_series_models` (editors for `--editserie`, comma separated).

Precedence for the aspect ratio, first match wins: `--ar` in the message or
saved defaults, then the attached image (if `auto_ar` is on), then the
`aspect_ratio` user valve, then the workflow file.

## Several ComfyUI instances

Needs Alpaka v5.5+ with its instances listed in Alpaka's `.env`
(`ALPAKA_COMFY_<n>_NAME`, `_URL`, `_CLIENT_URL`; the client URL is the
address the pipe can reach, e.g. `http://host.docker.internal:8190` from
inside Docker). Nothing has to be set in the pipe; `comfy_url` keeps
pointing at one of the instances.

- **Single image, `--batch`, audio:** one job on the instance Alpaka
  assigns – the first free one in the order of Alpaka's list. `--batch`
  is never split.
- **Series:** `--serie`/`--los`, `--editserie` and several input images ask
  for one slot per reachable instance. The first slot is waited for with
  the usual position display; the others join whenever Alpaka grants them
  – at once, later (somebody else is still rendering there), or never
  (then the series runs on one instance as before). Each instance takes
  the next open job when it is free; near the end a free instance leaves
  the last job(s) to the other one if that one will have them ready
  sooner. Results are shown in job order, each as soon as it and all
  before it are done. The closing line says who rendered how many
  (`5× RTX 5070 Ti, 3× RTX 5060 Ti`).
- **Before the slot:** uploads, option lists and format checks go to the
  instance from `comfy_url`; if Alpaka reports that one as down and
  another one answers, to that one. This assumes the instances share
  their input folder (true for duplicated Comfy Desktop instances with
  shared folders). If they do not, a job with an input image fails on the
  other instance and is repeated on the first one.
- **Failures:** a job that failed on one instance is tried once more on
  another. An instance that cannot be reached leaves the series at once;
  one on which two jobs failed that went through elsewhere is left out
  for the rest (a line under the result says so). The compute cap and a
  failed upload are not repeated. While a job is in trouble, no later
  job is started, so the rules "three failures in a row end the series"
  and "an editor is skipped after two failures" work as with one
  instance.
- **An instance that starts later** is taken in while the series runs:
  right before every new image job the pipe asks Alpaka once which
  instances answer (only while the series uses fewer instances than
  Alpaka knows and a further job is open; the job does not wait for the
  answer). The new instance takes the next open job, and a line under
  the result says that it joined. An instance that comes up right after
  a job has started is noticed with the next job. An instance that
  dropped out may come back the same way; after a second loss in the
  same series it stays out, and one that was left out because of its
  failures stays out.
- **File names:** ComfyUI numbers its output files by looking into the
  output folder (highest number with the same prefix plus one) and
  writes without a lock. Instances that share their output folder can
  therefore take the same number at almost the same moment and write
  the same file – the pipe then fetched a half-written image or the
  image of the other instance. So the pipe appends an addition to the
  `filename_prefix` of every save node right before a job goes to its
  instance: `ComfyUI_rtx-5070-ti_00012_.png` (the instance name in
  lower case), or your own additions from the admin valve
  `instance_file_suffix` (`RTX 5070 Ti=a, RTX 5060 Ti=b`). A job that is
  repeated on another instance gets that one's addition. Not covered: a
  prefix that is fed from another node, save nodes without a
  `filename_prefix` field, and jobs started directly in the ComfyUI
  windows of both instances.
- **Other image jobs** wait while a series holds all slots – as they
  already did with one instance. Switch `parallel_series` off if single
  images should get through next to a running series.
- **Waiting behind a series:** the pipe reports the size and progress of
  a series to Alpaka (v5.6+). Whoever waits behind it is told how many
  images are still to come, the ones rendering right now included – a
  chat request through the Ollama-Status filter (v0.15.0+)
  (`Warteschlange: vor deiner Anfrage läuft noch eine Bildserie (noch 4
  von 10 Bildern) ...`), an image job in its own status line (`… wartet
  auf freie GPU hinter einer Bildserie (noch 4 von 10 Bildern) …`). With
  Alpaka v5.5 the series is named without the numbers.
- **No instance reachable:** Alpaka answers the slot request with HTTP
  503; the chat shows which instances were tried.
- **One instance, an older Alpaka, or no Alpaka:** everything uses
  `comfy_url` and runs one job after another, exactly as before; card
  names are not shown and file names are not changed.

A simulation of all this lives in `tests/` (`run_pipe_tests.py`: two
simulated ComfyUI instances, a simulated Ollama and the real Alpaka
proxy, v5.6 or newer; see the docstring for how to run it).

## Storage locations

- Workflows: `/app/backend/data/comfy_workflows/*.json`
- Saved defaults: `/app/backend/data/comfy_pipe_defaults.json` (written
  atomically; a broken file is kept as `….defekt-<time>`)
- Style templates for audio workflows: `/app/backend/data/comfy_audio_styles.json`
- Images and songs: Open WebUI file storage (plus ComfyUI's own output folder)
- Prompt lists of image series: only in the chat itself (the assistant
  message with the `**Prompt-Serie**` header)
- Uploaded input images: ComfyUI's input folder, named
  `owui_upload_<timestamp>_<random>_<n>.<ext>` – these accumulate; clean up
  occasionally if disk space matters

## A note on Open WebUI internals

Seven things rely on Open WebUI internals or behaviour rather than a public
API:

- storing images as files (`open_webui.models.files`,
  `open_webui.storage.provider`)
- setting chat titles (`open_webui.models.chats`) and answering Open WebUI's
  title task with `{"title": ...}`
- recognising what Open WebUI itself writes into the system message (the
  `<memory_context>` block, the `[CONVERSATION SUMMARY]` prefix)
- image series: Open WebUI streaming an async generator returned by a pipe
  piece by piece, sending edited assistant messages as part of the history,
  and resending images of earlier user messages as base64 (checked against
  the Open WebUI v0.12.5 source and in the live setup)
- the before/after slider: the `embeds` event and how Open WebUI shows
  embeds (sandboxed iframe, height via `postMessage`, checked against the
  Open WebUI v0.12.5 source)
- showing the original again (`show_original`): the file ids of the
  attached images in `__metadata__["user_message"]["files"]`, for `--los`
  the message from `Chats.get_message_by_id_and_message_id` (checked
  against the Open WebUI v0.12.5 source)
- edit series: the workspace models from
  `open_webui.models.models.Models.get_models()`, the settings made
  directly on workflow models from `Models.get_base_models()` (same id as
  the model, empty `base_model_id`), and their system prompt in
  `params["system"]` (checked against the Open WebUI v0.12.5 source)

The first two are wrapped so that a changed internal API degrades gracefully
(images fall back to inline Base64, titles are simply not set) and the reason
shows up in the info line. For the third, a changed format would let
memories or chat summaries reach the image prompt again; the info line notes
every time such a block was removed. For the fourth, a change would show as
images arriving only at the end, edits to a list being ignored, or `--los`
asking for an image again. For the fifth, the slider would simply not
appear. For the sixth, the original is stored as a new file once per
request instead, and the info line says so. For the seventh, only
workflows can be named in `edit_series_models` any more, and the answer
says why. If an Open WebUI
update breaks one of them, that is where to look.

## Versioning

The version history lives in the docstring at the top of the source file.
Each release is a complete file; there are no patches to apply.

## Development

Written with AI assistance (Claude by Anthropic). Design decisions,
testing against the live setup and integration are the author's; the
code was reviewed and is maintained by the author.

## License

MIT – see `LICENSE`.