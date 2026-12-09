"""
title: OI-ComfyUI-Workflows
author: Wolfgang Weber (WolfgangW77 on github)
version: 0.20.0
license: MIT
description: Exposes every API-format ComfyUI workflow in a directory as its own model - prompt flags (--ar, --no, --steps ...), several input images per request for image workflows, edit series (--editserie: every image through a list of editor models), audio workflows (ACE-Step: tags, lyrics, music flags, player in the chat), image series from an LLM-written prompt list (--serie, --los; the LLM sees the input image of image workflows; optional spoken commands at the end of a dictation), optional prompt translation via Ollama, GPU sharing via the Alpaka Ollama Log Proxy (slot v5.3+, --handover v5.4+; several ComfyUI instances with series rendered in parallel v5.5+).
requirements: aiohttp

Written with AI assistance (Claude by Anthropic); reviewed and maintained
by the author.

Version history
(before v0.4.0 there was no versioning - one file, overwritten continuously)

v0.4.0
- First versioned release
- Help (--help): commands additionally shown as copyable blocks

v0.4.1
- Copyable commands as inline fields instead of full-width blocks
- Error messages end with a hint to `--reset`

v0.5.0
- Markers can point at model files (PIPE_VAE:vae_name,
  PIPE_MODEL:unet_name, PIPE_CLIP:clip_name); a fragment of the name is
  enough, the pipe matches it against ComfyUI's option list
- Ambiguous or unknown names are reported instead of guessed

v0.6.0
- One shared validation stage (_normalize) for saving AND rendering:
  no more values that are accepted in one place and rejected in the other
- --ar is therefore validated when saving defaults as well

v0.7.0
- A flag without a value resets exactly that entry (permanently when
  saving, once when rendering); booleans now need an explicit value:
  --refine 1 / --refine 0
- Flag + "s" lists the possible values, a search term filters
  (--vaes, --models, --clips, --loras, --ars) - generated automatically
  from the workflow's markers
- Feedback when saving repaired (stayed empty if nothing was accepted)

v0.7.1
- Additions to the help output (--help): notes on refine and
  enablelora, copyable commands

v0.7.2
- Bug fix: an aspect ratio from the chat controls went to ComfyUI
  unvalidated ("1:1" instead of "1:1 (Square)") and made the job fail.
  All sources now pass through the same validation.
- Help: the note per marker depends on the data type
- Help: the copyable commands are derived from the workflow itself

v0.7.3
- Bug fix: Open WebUI describes attached files with an <attached_files>
  block inside the message text. That block silently ended up in the
  prompt (and thus in PIPE_PROMPT_RESULT). Such blocks are now removed
  before prompt and flags are separated.

v0.8.0
- If ComfyUI aborts during execution (typically a sporadic RuntimeError
  in the KSampler on first load), the pipe retries the job exactly once.
  If the second attempt fails as well, the usual error output follows.
  Can be disabled via the retry_on_error valve.

v0.8.1
- Fixed: v0.8.0 shipped the valve but the retry itself was missing from
  the released file.

v0.8.2
- Editing workflows run without a prompt again: attach an image and, if
  the workflow has an image input, the image alone is enough.
  (Since v0.7.3 an empty text remained after stripping the
  <attached_files> block, and the pipe showed the help instead.)
- Error output: long tracebacks are now clipped in the middle instead of
  at the end - the actual cause is at the very bottom.

v0.8.3
- Bug fix: image uploads were always named the same (owui_upload_1.png)
  and uploaded with overwrite=true. With several jobs queued, every new
  upload overwrote the file of the jobs still waiting - when executed,
  all of them read the most recently uploaded image. Every job now gets
  a unique file name (timestamp + random part); which one it was is
  shown in the info line as before (Bild: ...).

v0.9.0
- The system prompt of the workspace model (Open WebUI: edit model ->
  System Prompt) is prepended to the prompt permanently. Typed text
  extends it ("system prompt, typed text"); without typed text the
  system prompt is used on its own - for editing workflows the attached
  image is then enough. The combined text passes through translation
  and trigger words as usual.
- Flags (--...) inside the system prompt are not evaluated; they end up
  literally in the image prompt - persistent defaults still belong in a
  flags-only message.

v0.10.0
- Chats without a typed prompt (image only, possibly a system prompt)
  now get a title in the format "YYYYMMDD HH:MM model name". The pipe
  sets it itself via Open WebUI's internal chat storage, because the
  usual title fallback (first message = title) stays empty for empty
  text. Chats WITH a typed prompt are left untouched.
- The model name comes from the metadata (display name of the workspace
  model, so variants work too), falling back to the workflow name.
- If setting the title fails, the image job continues normally; the
  reason is shown in the info line (show_prompt on). The time comes from
  the container clock - if that runs on UTC, the title is off.

v0.10.1
- The automatic title is only set if the chat has none yet. Empty
  string and Open WebUI's placeholders "New Chat" / "Neuer Chat" count
  as "no title". Custom titles and previously set timestamps are kept
  (v0.10.0 overwrote on every job without a typed prompt).
- The info line now distinguishes "Titel gesetzt" (set), "Titel
  behalten" (kept) and "Titel nicht gesetzt (reason)". If the title
  field cannot be read, nothing is set when in doubt.

v0.11.0
- The stop button in Open WebUI now reaches ComfyUI: when Open WebUI
  cancels the pipe (CancelledError in the polling loop), the pipe
  queries ComfyUI's queue and withdraws its own job - pending: deleted
  from the queue (POST /queue delete), running: interrupted
  (POST /interrupt). /interrupt is only fired if it is really our own
  prompt_id that is running, because it would otherwise hit another
  user's job.
- The cleanup runs through asyncio.shield with its own short connection
  (5 s) so that it completes even on a second cancel. If it fails,
  ComfyUI keeps rendering as before - nothing breaks.
- Status line after stopping: "Abgebrochen - ..." with the cleanup
  result instead of the misleading "Fertig in ...".
- Cancelling BEFORE the job is submitted (upload, translation) needs
  nothing on the ComfyUI side and stays as it was.

v0.11.1
- Comments, docstrings and version history translated to English for
  publication; MIT license notice added to the header. No functional
  change. User-facing texts (help, manual, status and error messages)
  remain in German.

v0.12.0
- Automatic aspect ratio from the attached image: for workflows with an
  image input (PIPE_IMAGE / LoadImage) the pipe reads the dimensions of
  the attached image and picks the aspect ratio closest to it - from the
  ResolutionSelector's option list if the workflow has one, otherwise
  directly as width:height for plain width/height nodes. Only applies
  when no --ar was given (message or saved defaults); an explicit --ar
  always wins, and so does the image over the aspect_ratio user valve.
  Switchable: admin valve auto_ar_from_image (global), user valve
  auto_ar, flag --arauto 0/1 (message or saved default). The info line
  marks the result with "(aus Bild WxH)".
- Image dimensions are read from the file header (PNG, JPEG, WebP) with
  Pillow as the first choice if available; no new dependency.

v0.12.1
- Open WebUI's memory feature appends a <memory_context>...</memory_context>
  block to the system message (utils/memory.py, present since 0.11.0).
  The pipe prepends the system message to the image prompt, so the
  memories ended up in the prompt unless memory was switched off per
  model. The block is now stripped like the other wrapper blocks; the
  info line reports it ("Gedächtnis-Block aus dem Systemprompt entfernt").

v0.12.2
- New marker PIPE_INTERNAL: a node with this title prefix is removed
  from the job before it is sent to ComfyUI. Meant for preview/debug
  outputs (e.g. a depth-map preview) that belong in the ComfyUI canvas
  but not in the chat - ComfyUI does not even compute them. Only nodes
  no other node depends on may be marked; otherwise the node stays in
  the job and --help shows a warning. --help lists the removed nodes.

v0.12.3
- Fix: --help failed with a KeyError (e.g. '30:62') on workflows with a
  PIPE_INTERNAL node. The node is removed from the job right after the
  analysis, but the help text looked it up in the job again. The class
  type is now recorded during the analysis instead.

v0.12.4
- Open WebUI's Context Compaction (Admin Settings -> Interface, since
  0.10.2) writes the chat summary into the system message, prefixed
  with "[CONVERSATION SUMMARY]" - either replacing the model's system
  prompt or appended to it (open-webui issue #26710). The pipe treated
  it as a system prompt and prepended the whole summary to the image
  prompt. Everything from the marker to the end of the system message
  is now discarded; text before it (the real system prompt, in the
  "appended" case) survives. If nothing is left, the next system
  message is checked. The info line reports it ("Chat-Zusammenfassung
  (Context Compaction) aus dem Systemprompt entfernt").
- Image rendering itself was never affected: the pipe only reads the
  last user message, and compaction only summarises older ones.

v0.13.0
- GPU slot client for the Alpaka Ollama Log Proxy (v5.3+), per the slot
  specification: before the translation step the pipe acquires the GPU
  slot at POST /proxy/acquire (blocking long-poll, label = workflow
  name, tag = chat id) and holds it across translation, ComfyUI job and
  rendering; released in every end path (success, error, timeout, stop
  button) from the pipe() wrapper, so no path can leak a slot. While
  waiting, the pipe polls /proxy/status and shows its queue position
  ("wartet auf freie GPU — Position N"); a user abort simply cancels
  the acquire request and Alpaka's socket peek removes the entry.
  Waiting does NOT count against timeout_seconds. A background task
  sends a heartbeat every 10 s from grant to release; if the lease is
  reported unknown (e.g. Alpaka restart), the job continues and the
  info line notes it - no re-acquire. Uploads and option queries run
  BEFORE the slot is taken (they need no GPU).
- Translation requests carry the smuggled marker x_owui_slot with the
  slot id, so Alpaka forwards them immediately although the slot holder
  is the pipe itself.
- New admin valves: proxy_url (Alpaka base URL), use_alpaka_proxy
  (off = behave like v0.12.4, e.g. environments without Alpaka;
  Alpaka unreachable while ON gives a clear error instead of silently
  rendering without the gate) and unload_ollama_before_job (after the
  grant, POST /proxy/unload evicts all loaded Ollama models before the
  image job - costs the reload of the chat model afterwards, saves the
  driver's VRAM eviction; default off).
- Admin clean-up flags --kill-ollama-tasks and --unload-ollama [name]:
  thin remote controls for Alpaka's admin endpoints, handled locally
  like --help (no slot, no translation, no ComfyUI job - the emergency
  broom must not wait in the very queue it is meant to sweep). They
  only need proxy_url and work with use_alpaka_proxy off; restricted to
  the OWUI role "admin" and listed in --help/--anleitung for admins
  only. Flag names may contain hyphens now (FLAG_RE extended).

v0.13.1
- timeout_seconds is now a pure compute cap and 0 disables it: the
  history loop stops capping, mirroring the removal of Alpaka's queue
  timeout — the user sees the elapsed time and has the stop button.
  Transport timeouts are hard-coded instead of riding on the valve
  (connect 10 s, sock_read 120 s): they detect a dead socket, they do
  not give up on a long render, and they stay active at 0.
- New valve unload_comfy_after_job (default off): after a finished
  image job — success, ComfyUI error or user abort, but not on a
  compute-cap timeout, where the job may still be running — the pipe
  POSTs ComfyUI's native /free with unload_models + free_memory, so
  the GPU is handed back clean BEFORE the slot is released and the
  returning chat model does not trigger the reverse VRAM eviction.
  Costs the checkpoint reload on the next image job.
- New admin flag --unload-comfy: manual counterpart, same /free call,
  handled pipe-locally like the other clean-up flags (admin role only,
  needs only comfy_url). The broom cupboard is now complete:
  --kill-ollama-tasks (running Ollama work), --unload-ollama (Ollama
  VRAM), --unload-comfy (ComfyUI VRAM).

v0.13.2
- The automatic VRAM clean-up moves to Alpaka v5.4 ("clean handover"):
  freeing the other side's memory belongs right BEFORE the task that
  needs it, not after the one that used it — an image series would
  otherwise evict its own checkpoint between two renders, and only the
  proxy sees chats coming. The valves unload_ollama_before_job and
  unload_comfy_after_job are removed; configure CLEAN_HANDOVER
  ("off"/"on"/"custom" with two per-direction sub-switches) in the
  proxy instead. The manual admin flags (--kill-ollama-tasks,
  --unload-ollama, --unload-comfy) stay in the pipe unchanged.
- New admin flags for Alpaka's clean handover (switch it from the
  chat, no proxy restart): --handover shows the current state,
  --handover on|off|custom sets the mode, --handover-comfy 0/1 and
  --handover-ollama 0/1 set the per-direction switches (which flips
  the mode to "custom" automatically, proxy-side). Handled
  pipe-locally like the other admin flags; the proxy persists changes
  in alpaka_settings.json.

v0.13.3
- A job that ends abnormally is now withdrawn from ComfyUI before the
  GPU slot is released. Until now only the stop button did that: when
  the compute cap (timeout_seconds) struck, or the connection to
  ComfyUI broke while waiting for the result, the pipe returned, its
  finally block released the slot - and ComfyUI kept rendering while
  Alpaka already handed the GPU to the next chat. Both paths now call
  the same clean-up as the stop button (_abort_job: pending -> deleted
  from the queue, running -> /interrupt, only if it is our own
  prompt_id) and append its result to the message. If the clean-up
  fails as well (ComfyUI unreachable), the message says so and the
  behaviour is as before. Errors before submission and after the
  result has arrived need no clean-up and are unchanged.
- Default of the admin valve ollama_url is now the Alpaka port
  (http://host.docker.internal:11435), matching use_alpaka_proxy = on;
  saved valve values are not affected. The valve description names
  both cases (Alpaka or Ollama directly).
- Stored and inline images carry the MIME type of their file name
  (PNG, JPEG, WebP, GIF) instead of always image/png - relevant for
  SaveAnimatedWEBP outputs.
- Fix: --triggers 0/1 now works. It was documented in the manual and
  accepted as a known flag, but never evaluated - matching trigger
  words were always appended. Default stays on; --triggers 0 switches
  them off for one message or as a saved default, a bare --triggers
  resets as usual. The info line lists the suppressed trigger words.
- The description in the header is a single line now. Open WebUI's
  header parser reads "key: value" line by line, so only the first line
  of the old multi-line description reached the function list. It now
  also names the Alpaka versions (slot v5.3+, --handover v5.4+).
- Small fixes: author line in the header per the publishing format,
  admin manual ("Alle laufen pipe-lokal" - there are five clean-up
  commands now; the run-time note names Alpaka's file-head constants
  explicitly), dead statement removed from the --help builder.

v0.14.0
- Image series. "brief --serie N" lets an Ollama model (admin valve
  series_model) write N English image prompts as a numbered list in the
  chat; "--los" renders the latest list, "--los 1,3,7" a selection,
  "--serie N --nowait" renders right away. The list can be edited with
  Open WebUI's edit function before "--los" - the visible text is read
  back from the chat history (header "**Prompt-Serie**", one line per
  prompt, "N. [ratio] text"). N defaults to 10, capped by series_max
  (default 20, counts prompts, not images).
- Prompt list request: /api/generate via ollama_url WITHOUT a GPU slot
  (a normal Alpaka request), streamed, with a JSON schema in "format";
  the status line counts words while it arrives ("~3.200 Wörter") or
  shows "denkt nach". Same fallback chain as the translation (think
  off, no think field, instruction inside the prompt). No read timeout
  (the request may wait in Alpaka's queue); done_reason "length" or
  cut-off JSON gives a clear "Antwort abgeschnitten" message. New admin
  valves series_model, series_keep_alive (default "0"), series_num_ctx
  (0 = Ollama/model setting), series_system (instruction text, without
  a fixed word range), series_max, series_ar_options.
- Prompt length: user valve series_words (default 60, 0 = no target,
  max 500) and flag --words N (message > saved default > user valve);
  the list header shows target and achieved average.
- Format of a series: --ar (message or saved default) > input image >
  aspect_ratio user valve > the LLM per prompt (enum of the workflow's
  ResolutionSelector entries, or series_ar_options for plain width/height
  workflows) > workflow file. A fixed format is named once in the header
  ("Format: 16:9, fixiert über User-Valve") and the LLM is not asked.
- All other flags are taken 1:1 from the user for every image; flags on
  the --los message override those of the --serie message, which
  override saved defaults. An image attached to --los replaces the one
  of the --serie message (Open WebUI resends older images as base64). A
  fixed seed applies to every image, otherwise each gets a new one;
  --batch applies per prompt; translation is off in series mode; the
  model's system prompt goes to the prompt LLM as fixed requirements.
- Rendering: one GPU slot for the whole series (label "<workflow>
  (Serie N)"). _run returns an async generator for --los/--nowait, which
  Open WebUI streams, so every image appears as soon as it is done. The
  generator owns slot release and the closing status line, since
  pipe()'s finally block runs before it starts. A failed image (ComfyUI
  error, compute cap, no image, rejection) is reported and the series
  continues; 3 failures in a row or ComfyUI unreachable end it; the stop
  button ends it with the running job withdrawn. Finished images stay.
- Refactoring: the render core (submit, wait, retry, withdraw on compute
  cap or connection loss, fetch, store) moved from _run into
  _render_job, which returns a result instead of a finished message;
  preparation (_apply_static, _prepare_in_session), resolution
  (_apply_resolution) and trigger words (_active_triggers) are shared
  helpers. The single-image path produces the same output as before.
- --help and --anleitung describe the series; serie, nowait, los and
  words are reserved flag names (no colliding marker lister).
- Fix (--help, admin part): --handover-comfy 0/1 and --handover-ollama
  0/1 are now in backticks like every other command, so they can be
  copied with a click.

v0.14.1
- Format ban: every prompt-list request ends with "Do not mention aspect
  ratio, image size or image format in the prompt text." - appended by
  the pipe, not part of the valve texts, so it also reaches saved older
  texts. (The live test showed "Aspect ratio 3:2." inside a prompt while
  the format was fixed by the user valve.) A format chosen by the LLM
  still goes into the JSON field "ar".
- Format label in the short form above AND below every image:
  "Format 1:1 (User-Valve)", "(--ar)", "(Vorgabe)", "(Bild-Input)",
  "(LLM)", or "Format wie Workflow". Fixes "Format Workflow-Format
  (Workflow)" and the nested brackets for the input image. The list
  header keeps the long form.
- "--serie N --los" works like "--serie N --nowait"; numbers after --los
  are ignored there with a note (a selection only makes sense for an
  existing list). Before, the combination was refused.
- Image workflows: the input image now goes to the prompt LLM.
  - Workflows with an image input need the image on the --serie message;
    without it the pipe stops right away with the single-image message,
    before any prompt is written (v0.14.0 wrote a list about nothing).
  - Vision check first: POST /api/show via ollama_url; no "vision" in
    capabilities -> clear message, no list; check not possible -> the
    image goes anyway, with a note. Same timeouts as the prompt request.
  - Images with a longest side above 1536 px are scaled down (JPEG 90,
    EXIF orientation applied, large JPEGs decoded at reduced scale);
    smaller ones go unchanged; without Pillow the original goes.
  - --bildart edit|control (value flag, storable per workflow, default
    edit) picks the instruction: new admin valves series_system_edit
    (short edit instructions - the edit model sees the photo) and
    series_system_control (describe the subject of the photo - structure
    workflows like depth only see its shape). The list header names it
    ("Bildart: edit") when an image went to the LLM. --bildart on a
    workflow without image input is ignored with a note; on --los it has
    no effect (note), on a single image it is noted in the info line.
- --words and --bildart are checked in the shared validation stage
  (_normalize), i.e. already when saved as defaults (principle since
  v0.6.0): --words must be a number from 0, --bildart edit or control.

v0.15.0
- Spoken commands (user valve voice_commands, default off): a dictated
  text (Whisper STT, often without punctuation) may end with commands
  after the signal word "Serie" - count (a number right after "Serie",
  or "zehn Bilder", "10 Prompts", "5 Stück"), length ("130 Worte"),
  "Querformat" (16:9), "Hochformat" (9:16), "quadratisch" (1:1),
  "sofort starten" / "sofort" (--nowait), "los" with optional numbers
  (--los 1,3,5). Digits or German number words up to 500; fillers (und,
  bitte, mit, je, von, im, in, als, jeweils, lang, Nummer) and
  punctuation are skipped. The last "Serie" directly followed by a
  command starts the command part; everything after it must be
  understood, otherwise the pipe stops with a message naming the unknown
  words (no LLM request, no slot). "Serie los" without a brief renders
  the latest list, with a brief it works like --nowait. Typed flags win
  (with a note). The generated flags behave exactly like typed ones and
  are shown as a note ("Sprachbefehle: ..."); --los re-reads the --serie
  message with the same recognition, so a dictated format still applies.
- Total length hint (planned as v0.14.2, merged into this version): with
  a target length, when prompts x words reaches the new admin valve
  series_total_hint (default 600, 0 = off), the list request adds "In
  total about 2,400 words are expected (20 prompts x about 120 words). A
  long answer is fine - do not shorten individual prompts to save
  space." Models tend to shorten the single prompts of long lists
  (gemma4: 20 x 120 words gave an average of 68). With show_prompt the
  info line notes that the hint was sent.
- Flags start with "--" or the em dash (U+2014, Open WebUI turns "--"
  into it) only; the en dash (U+2013) no longer starts a flag - it did
  so before, undocumented.

v0.15.1
- The JSON schema of the list request sets minItems and maxItems to the
  requested count. Models stopped early on long lists (gemma4: 50
  requested, 5 delivered; 46-49 gave 4); Ollama's structured output
  enforces the count (verified live: a prompt asking for 3 with a schema
  of 12 returned 12). The note "nur X von N Prompts geliefert" stays as
  a safeguard.

v0.16.0
- Several input images per request: workflows with an image input
  (PIPE_IMAGE / LoadImage) now process every attached image with the
  same prompt and flags, one ComfyUI job per image - the workflows stay
  unchanged. Before, only the first image was used and the rest noted
  as ignored. Verified live: Open WebUI sends all attached images in
  the last message.
- The jobs go out one after another, not all into ComfyUI's queue at
  once: the compute cap (timeout_seconds) counts from submission and
  would otherwise include the queue wait; the stop button withdraws the
  running job only. So the cap applies per image, as before per job.
- All images are uploaded to ComfyUI before the first job; a failed
  upload counts as a failure of that image only. If none can be
  uploaded, the request ends with one message.
- Format per image: without --ar every image gets the format of its own
  photo (same precedence as for one image: --ar > image > aspect_ratio
  user valve > workflow file).
- Seed: same rule as in series - a fixed seed (--seed or the seed user
  valve) applies to every image, otherwise each image gets a new one.
- Output is streamed like a series: one GPU slot for all images, every
  result appears as soon as it is done, headed "Bild 2/5". A failed
  image is reported and the next one follows; 3 failures in a row
  (SERIES_FAIL_STREAK) or ComfyUI unreachable end the request; the stop
  button withdraws the running job, finished images stay. Translation
  and trigger words run once for all images. A closing line counts the
  results.
- New admin valve max_images (default 8): more attached images than
  that are refused as a whole, nothing is rendered. --serie and --los
  take exactly one image on image workflows; two or more are refused
  (for --los this includes the image taken over from the --serie
  message).
- Refactoring: translation (_translate_step), format from one image
  (_ar_from_image, _auto_ar_on) and the defaults note of the info line
  (_defaults_note) are shared helpers; the single-image path behaves as
  before.

v0.16.1
- Queue info while the prompt list waits: the list request of --serie
  goes through Alpaka's normal queue (no GPU slot), and until its first
  word arrived the status line only said "Serie: Prompts werden erstellt
  ...". The Ollama-Status filter cannot help there - it skips pipe models
  on purpose and finds its requests by their x_owui_tag. Now the pipe
  puts its own x_owui_tag on the list request (top level; Alpaka strips
  it before Ollama sees it, also for /api/generate - checked in proxy
  v5.4) and polls /proxy/status every 1.5 s until the first word or the
  thinking phase arrives. The status line then shows the usual filter
  text with "Serie: " in front - "Serie: Warteschlange: noch 1 laufende
  und 2 wartende Anfragen vor deiner ...", "Serie: Deine Anfrage ist als
  Nächstes dran ...", "Serie: Modell wird geladen, das dauert ein paar
  Sekunden ...". Afterwards the word count takes over as before.
- Only with use_alpaka_proxy on (without Alpaka the request goes to
  Ollama directly and gets no tag).
- The texts are a copy of _queue_text/_phase_text of the Ollama-Status
  filter v0.13.2 (ALPAKA_* constants, _alpaka_queue_text,
  _alpaka_phase_text). If the filter's wording changes, update them here.

v0.16.2
- Small fixes ahead of the audio work, from a code review:
- Chat title: __metadata__["model"] is a dict in current Open WebUI
  (main.py passes the model entry); a plain model id (string) no longer
  raises AttributeError and fails the whole job - the title then uses
  the workflow name.
- _render_job: a malformed answer from /prompt or /history (broken JSON
  -> ValueError, missing prompt_id -> KeyError) is caught as well. An
  accepted job is withdrawn, as on connection errors (goal of v0.13.3);
  the chat shows "ComfyUI hat unerwartet geantwortet". Answers not
  marked as JSON already arrived as aiohttp.ClientError.
- --ar on workflows without ResolutionSelector (plain width/height
  nodes) is now validated in _normalize: an unreadable value is dropped
  with a note instead of silently falling back to the file's format.
  "16:9 (Panorama)" counts as 16:9.
- --seed must be a whole number (negative = random); "12a" or "1.5" is
  dropped with a note - when used and when saving defaults
  (_check_series_values, the shared validation stage).
- The attached images are read once per request (images_attached)
  instead of up to three times; each call decoded them again and minted
  new unique file names.

v0.17.0 (part 1: free audio mode)
- Audio workflows (ACE-Step 1.5 in ComfyUI). A workflow with an audio
  output (SaveAudio, SaveAudioMP3, SaveAudioOpus, SaveAudioAdvanced,
  PreviewAudio) and no image output takes its own path (_audio_run);
  before, the pipe refused it for lacking an image output.
- Message: tags as plain text, lyrics from the first line that starts
  with "[" up to the next flag (_split_lyrics). "--" and the em dash
  start a flag everywhere, inside the lyrics too. Placeholders like
  "(Text)" from a style template stop the job with a hint. No
  translation. The model's system prompt goes in front of the tags.
- New flags (field of TextEncodeAceStepAudio1.5): --bpm, --tonart
  (keyscale), --takt (timesignature), --sprache (language), --dauer
  (duration AND seconds of EmptyAceStep1.5LatentAudio), --temp
  (temperature), --lm-cfg (cfg_scale), --top-p (top_p). Choice fields
  are matched against ComfyUI's lists (/object_info), numbers against
  the node limits - when used and when saving defaults.
- --format flac|mp3|opus and --qualität for SaveAudioAdvanced; the
  quality lives in the input "format.quality" (checked against a mp3
  API export 2026-11-27) and is dropped for flac. --batch sets
  batch_size of the audio latent, capped by the new admin valve
  max_batch_audio (default 4). User valves for images (steps, batch)
  do not apply to audio workflows; --steps/--cfg still work.
- --start runs with the workflow's values when neither tags nor lyrics
  are typed (a message of flags only saves defaults, as for images).
- Seed: a seed field fed by another node (e.g. "Int (Seed)" that drives
  KSampler AND the ACE encoder) is now set at its source node. Before,
  the pipe wrote a number into the KSampler, cut the link and left the
  encoder on the old seed. Applies to image workflows too. A literal
  seed on the ACE encoder varies together with the sampler.
- Result: ComfyUI reports audio files under "audio" in the history.
  They always go to Open WebUI's file storage and show as a player plus
  download link: an audio tag inside a div, the address as text between
  the tags (Open WebUI's HTMLToken.svelte; src is not read, and without
  the div the tags show as text). A ComfyUI address would be refused
  with 403 (cross-site) when Open WebUI runs behind a proxy. MIME types
  for .flac/.mp3/.opus/.ogg/.wav/.m4a added (a FLAC was stored as
  image/png before).
- Info line: tags, number of lyric lines, BPM, key, time signature,
  language, duration, temperature, LM-cfg, format, seed.
- --help shows the audio levers and flags (_describe_audio).
- Flag names may contain umlauts (FLAG_RE), for --qualität.
- Refactoring: saving defaults (_defaults_reply), merging defaults
  (_merge_defaults) and the chat title (_auto_title) moved out of _run,
  unchanged, shared by both paths.

v0.17.0 (part 2: style templates)
- Style templates for audio workflows in STYLES_FILE
  (/app/backend/data/comfy_audio_styles.json), one file for all users
  and all audio workflows; first filling with the eleven templates of
  "ACE-Step Stilvorlagen v2" ships as a separate JSON file.
- --stil name: a unique start of the name is enough (also a part of the
  key or title). Layers, the last wins: workflow < saved defaults <
  style < message; a bare flag still means "workflow value". Without
  typed tags the template's tags apply. Without lyrics (and without
  --start) the template is shown instead of a run.
- --stile lists all templates, --stil-zeigen shows one: values and tags
  as click-to-copy strings (inline code), lyrics skeleton plus
  --stil name in one code block (inline code cannot hold line breaks).
  --stil-speichern name takes
  tags, lyrics and music flags of the message (with --stil other: a
  changed copy; --titel, --beschreibung); an existing name needs
  --überschreiben and the admin role. --stil-löschen name asks first
  and deletes with --ja, admins only. Values are validated as for
  defaults.
- Safe JSON writing (review point 6): defaults and style file are
  written into a temp file and swapped in with os.replace, under a
  thread lock plus an flock on "<file>.lock". Saving defaults only
  changes this user's entry inside the lock, so parallel saves are no
  longer lost. A broken defaults file is kept as ".defekt-<time>"
  instead of being overwritten; a broken style file is never written.
- Info line: "Stil: name (title)"; defaults replaced by the style are
  marked as overridden.

v0.17.1
- Several input images and series with an input image show the
  original again in every result block ("*Original*", then the
  result), so before and after can be compared directly. New user
  valve show_original (default on).
- No new copy: the original is linked to the file Open WebUI already
  stored on upload (/api/v1/files/<id>/content). The file ids come
  from __metadata__["user_message"]["files"], filtered to images like
  the frontend does when it builds the image parts - same list, same
  order as the images the pipe receives (Open WebUI v0.12.5 source,
  Chat.svelte). Pairing original and result never depends on that
  order anyway: the pipe keeps both in one list.
- --los with the image of the earlier --serie message: the file ids of
  that message come from the chat history
  (Chats.get_message_by_id_and_message_id).
- Fallback when no id fits (temporary chat, counts differ, lookup
  fails): the original is stored ONCE per request and that one address
  is reused for every block of a series. With store_images_as_files
  off or a failed store, the original is left out and the hint line
  says so.

v0.17.2
- Bug fix: chats without typed text could end up with an empty title.
  After the first answer in a new chat Open WebUI always sets the
  title itself (background_tasks_handler): with "current model" as the
  task model it asks this pipe, which answered "ComfyUI" - no JSON, so
  Open WebUI fell back to the text of the first message, which is
  empty. The title the pipe had set during the run was overwritten
  (seen with five images; info line said "Titel gesetzt").
- The pipe now answers the title task itself (_title_task): if the
  first user message holds no prompt (flags only or nothing), it
  returns {"title": ...} - the title it set during the run if the chat
  has one of the form "YYYYMMDD HH:MM ...", else a new one in that
  form. With a prompt it answers as before, so the prompt stays the
  title. Only works while the task model is "current model"; with
  another task model the pipe never sees the request.

v0.17.3
- Original and result side by side: with show_original the block is a
  markdown table (column "Original" left, "Ergebnis" right). Several
  result images (--batch) get one row each, the original repeated on
  the left. Open WebUI lets both images share the width of the chat
  column, in proportion to their real size (tested live 2026-11-28);
  equal halves cannot be set from markdown.
- New user valve compare_side_by_side (default on); off = stacked as
  in v0.17.1. A result block that is not a single line falls back to
  stacked.

v0.18.0
- Before/after slider: for every result image with an original (several
  input images, series with an input image) the pipe sends an embed - a
  small HTML page that Open WebUI shows in a sandboxed iframe with
  scripts allowed (event "embeds", FullHeightIframe; Open WebUI v0.12.5
  source). Drag the line (mouse, finger, arrow keys), switch it between
  vertical and horizontal, full screen button.
- The two images are embedded as JPEG previews (longest side
  slider_size, default 1024, EXIF orientation applied, Pillow): inside
  the sandbox the iframe has no origin of its own, so loading the files
  by address would most likely fail without the login cookie
  (assumption, not tested). No new files; the previews live in the
  chat entry (roughly 100-300 KB per slider).
- A full view in a new tab was dropped: popups from the embed inherit
  the sandbox (no allow-popups-to-escape-sandbox), with the same cookie
  problem. The full resolution stays one click away in the table.
- Embeds show collected below the message text (Open WebUI's layout),
  each with its label ("Bild 2/5", "Nr. 3", plus "Ergebnis k/n" with
  --batch). The list is sent complete with replace=true every time: the
  backend appends without it while the frontend replaces.
- Height: the page reports its height via postMessage
  (iframe:height); its size is capped at 60 % of the screen height
  (screen.availHeight - vh inside the iframe would be the iframe's own
  height).
- User valves compare_slider (default on) and slider_size. Without
  Pillow there is no slider and the info line says so.

v0.18.1
- Sliders in columns: Open WebUI stacks every embed at full width, so
  all sliders of an answer now live in ONE embed page with a CSS grid
  (left to right, then the next row). New user valve slider_columns
  (default 2, 1-4); never more columns than sliders, so a single slider
  keeps the full width; below 560 px width the page falls back to one
  column. Every slider keeps its own line, direction and full screen
  button; the height cap (60 % of the screen) applies per slider.

v0.18.2
- The single-image path (one input image, no series) gets the same
  comparison: table "Original | Ergebnis" (one row per result image
  with --batch) and the slider grid, under the same user valves
  (show_original, compare_side_by_side, compare_slider,
  slider_columns). Workflows without an image input are unchanged.

v0.19.0
- Edit series: --editserie sends the attached image(s) through a list
  of editors from the new user valve edit_series_models (comma
  separated, a unique part of the name is enough, an exact name wins).
  An editor is a workflow of this pipe or a workspace model built on
  one (own models only, admins: all); its system prompt is the edit
  instruction. The model the message goes to does not matter.
- Order: image 1 through every editor, then image 2 ... One GPU slot
  for everything, every result streamed as soon as it is there. Per
  image a table "Editor | Original | Ergebnis".
- Typed text is appended to every system prompt and translated once
  (the system prompts are expected to be English). Typed flags apply to
  every editor; saved defaults come from each editor's own workflow.
- Errors: an unknown or ambiguous list entry stops everything before
  the first job; a failed job only marks its cell; an editor that
  failed twice is skipped for the remaining images; three failures in
  a row end the series.
- New admin valve max_edit_jobs (default 24): images x editors above it
  are refused as a whole.

v0.19.1
- Fixed: in an edit series, workflows used directly as a model ran
  without their system prompt (empty prompt, the image came back
  unchanged). Normally Open WebUI sends that prompt with the message;
  for the editors of an edit series the pipe now reads the settings
  made directly on the workflow model itself (Models.get_base_models():
  system prompt and display name). The display name can be used in
  edit_series_models as well as the file name. Settings that are
  switched off are not used.

v0.20.0
- Several ComfyUI instances (Alpaka v5.5+, one image slot per
  instance). The pipe asks for its slot with "multi": true and renders
  on the instance Alpaka names in the answer (comfy_url, instance)
  instead of always on the one from the comfy_url valve. With one
  instance, an older Alpaka or use_alpaka_proxy off everything stays
  with the valve, as before.
- Series render in parallel. --serie/--los, --editserie and several
  input images ask for one slot per reachable instance (_SlotPool, one
  worker per slot). Every instance takes the next open job as soon as
  it is free, so the faster card renders more of them; at the end a
  free card leaves the last job(s) to the other one if that one will
  have them ready sooner (average job time of each card in this
  series). The output keeps the job order: a result that is ready
  early waits until the ones before it are shown. The first slot is waited for with the usual
  position display, the others join silently whenever Alpaka grants
  them (at once, later, or never - then the series runs on one
  instance exactly as before). --batch stays ONE job on one instance
  (seed behaviour), single images and audio are single jobs as before.
- Robustness in a series with several instances: a job that failed on
  one instance is tried once more on another one (message "zuerst auf
  ... gescheitert, dann auf ... wiederholt"). An instance that cannot
  be reached leaves the series at once, its job is repeated elsewhere;
  an instance on which POOL_BLAME_LIMIT (2) jobs failed that went
  through elsewhere is left out for the rest (covers instances whose
  custom nodes or models differ). Not repeated: the compute cap and a
  failed upload. The failure rules are unchanged (3 failures in a row
  end a series, an editor is skipped after 2 failures): while a job is
  in trouble - waiting for its second try, or failed for good and not
  yet shown - no later job is started. At most the one job the other
  instance had already taken runs past the point where a series ends;
  it is withdrawn, or its result is dropped.
- Notes about an instance that dropped out of a series are shown under
  the closing line even without the show_prompt user valve.
- Stop button in the very moment a job is handed to ComfyUI: the
  submission now runs shielded, its answer is awaited briefly and the
  job is withdrawn like any other. Before, such a job stayed in
  ComfyUI's queue and rendered on without a GPU slot (all paths,
  also with a single instance).
- New admin valve parallel_series (default on). Off: a series uses one
  slot only and the other instance stays free for further image jobs.
  On: while a series holds all slots, other image jobs wait until it is
  finished (before, they waited for the single slot just the same).
- Before the slot: uploads, option lists (model names, formats) and
  the vision check go to the instance from the comfy_url valve; if
  Alpaka reports that one as offline and another one answers (GET
  /proxy/comfy), to that one. Assumption: the instances share their
  input folder, so an image uploaded through one can be rendered on the
  other (true for Comfy Desktop duplicates with the shared folders; if
  not, the job fails there and is repeated on the first instance).
- Status line and info line name the card where Alpaka knows more than
  one instance: "... rechnet auf RTX 5070 Ti ... (12 s)", "Fertig in
  26 s · RTX 5070 Ti", "gerechnet auf RTX 5060 Ti"; the closing line of
  a series says who rendered how many ("5× RTX 5070 Ti, 3× RTX 5060
  Ti"). While two jobs render, the status line shows both, separated
  by " · ".
- --unload-comfy frees every instance Alpaka knows (plus the valve's
  one if it is not among them) and reports each of them.
- No instance reachable: Alpaka answers the slot request with HTTP 503;
  the chat shows "Keine ComfyUI-Instanz erreichbar" with the names.
- Queue text of the series list request: now a copy of the
  Ollama-Status filter v0.15.0 (image jobs as their own group, several
  running image jobs counted, loading hint before the helper-task
  text).
- Waiting behind a series. A series keeps its slots until its last
  image, so "noch 2 laufende Bildaufträge" said little to whoever
  waits behind it. The pipe now reports the size and the progress of
  a series to Alpaka (v5.6+): jobs_total / jobs_done with the slot
  request, with every heartbeat and right after every finished job.
  The wait texts (filter v0.15.0 and its copy here) count the slots of
  one series as one unit and say how many images are still to come:
  "Warteschlange: vor deiner Anfrage läuft noch eine Bildserie (noch 4
  von 10 Bildern) ...". An image job that waits for a card behind a
  series says so as well: "... wartet auf freie GPU hinter einer
  Bildserie (noch 4 von 10 Bildern) — Position 1 in der Warteschlange
  ...". With Alpaka v5.5 the series is named without the numbers.
- Comparison tables, two fixes for how Open WebUI lays them out
  (checked with the table markup and the style sheets of Open WebUI
  v0.12.5 in Firefox 161 and Chrome 158):
  - Edit series table: the editor name stands at the top of its row.
    Open WebUI lines the cells of a table row up on their first text
    line, and a cell that holds only an image has that line at the
    image's lower edge. The name therefore sat next to the bottom of
    the images, its wrapped lines hung out of the row, and Firefox
    (which does not grow the row for them) put a vertical scrollbar on
    every table. A zero-width space in front of the images (CELL_TOP)
    gives each image cell a first text line at its top.
  - Original and result are equally wide in every side-by-side table
    (single image, several images, series, edit series). The table
    width was shared in proportion to the pixel width of the images,
    so an original with fewer pixels than the result was shown
    smaller. A transparent spacer image behind each cell content
    (CELL_SPACER, 8192 x 1 pixels, inline) makes both columns ask for
    the same width. An image narrower than its column is still shown
    in its own size. The editor column of the edit series table gets
    narrower by this (the name wraps at every hyphen or space), and
    each row about 16 px higher.
- Prompt list of a series and translation: a failed attempt no longer
  switches thinking on. Both requests send "think": false; until now
  ANY failure of the first attempt led on to an attempt without the
  think field, and Ollama then lets a model that can think do so. Seen
  live: Ollama's runner crashed while loading (HTTP 500 after 38 s,
  "CUDA error: shared object initialization failed" - a known problem
  of Ollama on RTX 50 cards under Windows), the second attempt loaded
  again and thought. Now (_LlmAttempts):
  - a request that failed (HTTP error, error in the stream, broken
    connection) is repeated once, unchanged, after a second; a second
    failure ends it
  - the think field is left out only if Ollama says the model has no
    thinking ("... does not support thinking")
  - an answer that arrived but cannot be used (empty, no valid JSON) is
    asked for again with the instruction inside the prompt, thinking
    still off; only the very last attempt goes without the think field
  - the reason of a failed attempt is shown: for the list under
    "Hinweise" ("ein Anlauf an das Prompt-Modell ist gescheitert (...)
    und wurde wiederholt"), for the translation in the info line; while
    the repeat runs the status line says "Serie (2. Anlauf): ..."
  - error texts carry Ollama's own message (the "error" field of its
    answer), cut in the middle instead of at the end, because the cause
    of a crashed runner stands at the end. The translation used to
    report only "HTTP 500".
- File names per instance. ComfyUI's save nodes take the highest file
  number with the same prefix in the output folder plus one and then
  write the file, without a lock (checked in ComfyUI 0.47.2,
  folder_paths.get_save_image_path). Instances that share their output
  folder - duplicated Comfy Desktop installations do - can take the
  same number when they save at almost the same moment. Both then write
  the same file, and the pipe, which fetches its results by file name,
  got a half-written image or the image of the other instance. Where
  Alpaka knows more than one instance, the pipe now appends an addition
  to every text field "filename_prefix" of the workflow right before
  the job goes to its instance: "ComfyUI" becomes
  "ComfyUI_rtx-5070-ti". A job that is repeated on another instance
  gets that one's addition. New admin valve instance_file_suffix
  ("RTX 5070 Ti=a, RTX 5060 Ti=b") for additions of one's own; without
  an entry the instance name in lower case is used. Only letters,
  digits and hyphens; an addition that starts with a digit gets an "i"
  in front, because ComfyUI would read "ComfyUI_8189_00001_.png" as
  file number 8189 of the prefix "ComfyUI". The same addition for two
  instances is ignored for both. With one instance, an older Alpaka or
  without Alpaka the file names stay as they were. Not covered: a
  prefix that comes from another node (a link), save nodes that build
  their file name without a "filename_prefix" field, and jobs started
  directly in the ComfyUI windows of both instances.
- An instance that starts while a series runs is taken in. A series
  asked for its slots once, at its start, one per instance that
  answered then; an instance started afterwards stayed unused until the
  series was over. Now the pool looks again right before every new
  image job (GET /proxy/comfy - Alpaka probes on that request, nothing
  is polled in between), in the background, and only while the series
  uses fewer instances than Alpaka knows and a further job is open. If
  another instance answers, a slot is asked for and the new worker
  takes the next open job; the notes say "... kam während der Serie
  dazu". Consequence of looking before a job: an instance that comes up
  right after a job has started is noticed with the next one. An
  instance that dropped out with a lost connection may come back the
  same way ("... war zwischendurch nicht erreichbar und kam später
  wieder dazu"); when it is lost a second time in the same series
  (POOL_LOSS_LIMIT) it stays out ("... war erneut nicht erreichbar").
  An instance that was left out because its failures went through
  elsewhere stays out. A job never goes twice to the same instance,
  and the closing line adds up what an instance rendered before and
  after its return. A lost connection no longer counts towards
  POOL_BLAME_LIMIT, it has its own count. Alpaka is unchanged.
"""

import asyncio
import base64
import copy
import inspect
import json
import math
import os
import random
import re
import tempfile
import threading
import time
from contextlib import contextmanager
from html import escape as html_escape
from pathlib import Path
from typing import Any, Callable, Optional

import aiohttp
from pydantic import BaseModel, Field

try:  # file lock across worker processes (Linux container)
    import fcntl
except ImportError:  # pragma: no cover - Windows test runs
    fcntl = None

WORKFLOW_DIR = Path("/app/backend/data/comfy_workflows")
DEFAULTS_FILE = Path("/app/backend/data/comfy_pipe_defaults.json")
# v0.17.0: style templates for audio workflows, shared by all users
STYLES_FILE = Path("/app/backend/data/comfy_audio_styles.json")

# Node titles you assign in ComfyUI
TITLE_PROMPT = "PIPE_PROMPT"
TITLE_NEGATIVE = "PIPE_NEGATIVE"
TITLE_IMAGE = "PIPE_IMAGE"
TITLE_LOCK = "PIPE_LOCK"
TITLE_RESULT = "PIPE_PROMPT_RESULT"
TITLE_INTERNAL = "PIPE_INTERNAL"  # node is dropped from the job (dead ends only)
TITLE_PREFIX = "PIPE_"

DEFAULT_TRANSLATE_SYSTEM = (
    "You are a translator. The text you receive is an image generation prompt in any "
    "language. Always output an English version of it, even if parts are already "
    "English. Keep every subject, action, colour, material and spatial relation. Add "
    "nothing, remove nothing, explain nothing, do not comment. Leave any marker of the "
    "form <<0>>, <<1>> exactly as it is. Output only the English text, on one line."
)

# --- Image series (v0.14.0) ---
DEFAULT_SERIES_SYSTEM = (
    "You write prompts for the text-to-image model Krea 2. You receive a brief, a "
    "number N and optionally a target length, fixed requirements and a list of allowed "
    "aspect ratios. Write exactly N clearly different prompts that all fulfil the brief "
    "and vary it in subject detail, setting, composition, lighting and mood. Write "
    "every prompt in English as natural descriptive language: start with the overall "
    "style or medium (e.g. photo, oil painting), then the main subject, setting, "
    "composition and camera, lighting and mood. No keyword lists, no weights, no "
    "quality tags, no negative prompts. Never add trigger words, LoRA names or anything "
    "starting with --. If a target length is given, keep every prompt close to it. If "
    "fixed requirements are given, honour them in every prompt. If allowed aspect ratios "
    "are given, pick for every prompt the one that fits its composition best. Reply "
    "only with the JSON object."
)
SERIES_FLAGS = {"serie", "nowait", "los"}  # commands, never stored as defaults
SERIES_DEFAULT_COUNT = 10  # --serie without a number
SERIES_WORDS_MAX = 500  # upper bound for --words / series_words
SERIES_FAIL_STREAK = 3  # failed images in a row that end a series
EDIT_SERIES_SKIP_AFTER = 2  # v0.19.0: failures after which an editor is skipped
# v0.20.0: jobs of a series that failed on one ComfyUI instance and then
# went through on another one, after which the first is left out
POOL_BLAME_LIMIT = 2
# v0.20.0: lost connections to one instance within a series after which it
# is not taken in again (an instance that came up again may come back once)
POOL_LOSS_LIMIT = 2
# v0.20.0: start of the slot error text when Alpaka found no instance
SLOT_ERR_NO_INSTANCE = "keine ComfyUI-Instanz erreichbar"
# v0.20.0: put in front of an image in a table cell that stands next to a
# text cell. Open WebUI lines the cells of a row up on their first text
# line, and a cell that holds nothing but an image has that line at the
# image's lower edge - the editor name of the edit series table sat down
# there and its wrapped lines hung out of the row (Firefox does not grow
# the row for them: a scrollbar on every table). The zero-width space
# gives the image cell a first text line at its top, so the name stands
# at the top of the row and wraps into it.
CELL_TOP = "\u200b"
# v0.20.0: put behind the content of every cell in the image columns of
# a comparison table. Open WebUI shares the width of a table among its
# columns in proportion to the pixel width of the images in them, so an
# original with fewer pixels than the result was shown smaller than the
# result. This transparent PNG (8192 x 1 pixels, 109 bytes, inline - no
# file is stored) is wider than any image here, so both columns ask for
# the same width and get the same share. Scaled down to the column it
# is a fraction of a pixel high; with its margins it adds about 16 px
# to the row. Short enough to be left alone by Open WebUI, which turns
# inline images into files only above 1024 characters.
CELL_SPACER = (
    "![](data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAIAAAAAABCAYAAAB2SyBgAAAANElEQVR42u3B"
    "AQEAAACAkP6v7ggKAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAGiAAQABePuVsAAAAABJRU5ErkJggg==)"
)

# v0.16.1: queue texts of the Ollama-Status filter, copied so that the
# series list request shows the usual status line. Keep in sync with the
# filter (v0.20.0: copy of filter v0.15.0).
ALPAKA_TAG_FIELD = "x_owui_tag"
ALPAKA_TASK_LABELS = {
    "title_generation": "erzeugt gerade noch den Chat-Titel",
    "tags_generation": "erzeugt gerade noch Chat-Schlagwörter",
    "follow_up_generation": "erzeugt gerade noch Folgefragen",
    "query_generation": "erzeugt gerade noch eine Suchanfrage",
    "autocomplete_generation": "erzeugt gerade noch eine Vervollständigung",
}
ALPAKA_MSG_LOADING = "Modell wird geladen, das dauert ein paar Sekunden ..."
ALPAKA_MSG_THINKING = "Deine Antwort wird generiert (das Modell denkt nach) ..."
ALPAKA_MSG_GENERATING = "Deine Antwort wird generiert ..."
ALPAKA_MSG_DISPATCHED = "Anfrage zugestellt, warte auf das erste Token ..."
# v0.14.1: appended by the pipe to every list request (not part of the
# valve texts, so it also reaches installations with older saved texts)
SERIES_FORMAT_BAN = (
    "Do not mention aspect ratio, image size or image format in the prompt text."
)
# v0.18.0: before/after slider page sent as an embed. v0.18.1: one page
# holds all sliders of the answer in a grid (__COLS__, __ITEMS__); one
# SLIDER_ITEM per slider (__LABEL__, __W__, __H__, __ORIG__, __RES__)
SLIDER_HTML = r"""<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--fg:#1f2328;--btn:#f0f2f4;--btnb:#d0d7de;--line:#fff}
@media (prefers-color-scheme:dark){:root{--fg:#e6edf3;--btn:#262c36;--btnb:#3d444d}}
html,body{margin:0;padding:0;background:transparent;color:var(--fg);font:13px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif}
.grid{display:grid;grid-template-columns:repeat(__COLS__,minmax(0,1fr));gap:14px 12px;padding:2px 0 6px;align-items:start}
@media (max-width:560px){.grid{grid-template-columns:minmax(0,1fr)}}
.bar{display:flex;align-items:center;gap:6px;margin:0 0 6px;flex-wrap:wrap}
.bar b{font-weight:600}
.bar .sp{flex:1}
button{font:inherit;color:var(--fg);background:var(--btn);border:1px solid var(--btnb);border-radius:6px;padding:2px 8px;cursor:pointer}
.box{position:relative;width:100%;margin:0 auto;overflow:hidden;border-radius:10px;touch-action:none;user-select:none;-webkit-user-select:none;cursor:ew-resize}
.box.h{cursor:ns-resize}
.box img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;pointer-events:none}
.line{position:absolute;background:var(--line);box-shadow:0 0 0 1px #0006,0 0 6px #0008;pointer-events:none}
.v .line{top:0;bottom:0;width:2px;margin-left:-1px}
.h .line{left:0;right:0;height:2px;margin-top:-1px}
.knob{position:absolute;width:26px;height:26px;border-radius:50%;background:var(--line);box-shadow:0 0 0 1px #0006,0 1px 6px #0009;transform:translate(-50%,-50%);pointer-events:none;display:flex;align-items:center;justify-content:center;color:#333;font-size:13px}
.tag{position:absolute;padding:1px 6px;border-radius:4px;background:#000a;color:#fff;font-size:11px;pointer-events:none}
.v .t1{left:6px;top:6px}.v .t2{right:6px;top:6px}
.h .t1{left:6px;top:6px}.h .t2{left:6px;bottom:6px}
.box:fullscreen{max-width:none!important;width:100vw;height:100vh;aspect-ratio:auto!important;border-radius:0;background:#000}
.box:-webkit-full-screen{max-width:none!important;width:100vw;height:100vh;aspect-ratio:auto!important;border-radius:0;background:#000}
</style></head><body>
<div class="grid">__ITEMS__</div>
<script>
(function(){
/* height cap from the screen, not from vh: inside the iframe vh is the iframe's own height */
var cap=Math.max(240,Math.round((screen.availHeight||800)*0.6));
function setup(el){
  var box=el.querySelector('.box'),res=el.querySelector('.res'),line=el.querySelector('.line'),knob=el.querySelector('.knob'),dirB=el.querySelector('.dir'),fsB=el.querySelector('.fs');
  var w=+box.getAttribute('data-w')||4,hh=+box.getAttribute('data-h')||3;
  box.style.aspectRatio=w+'/'+hh;box.style.maxWidth=Math.round(cap*w/hh)+'px';
  var pos=50,vert=true,drag=false;
  function draw(){
    if(vert){res.style.clipPath='inset(0 0 0 '+pos+'%)';line.style.left=pos+'%';line.style.top='';knob.style.left=pos+'%';knob.style.top='50%';knob.textContent='⇔';}
    else{res.style.clipPath='inset('+pos+'% 0 0 0)';line.style.top=pos+'%';line.style.left='';knob.style.top=pos+'%';knob.style.left='50%';knob.textContent='⇕';}
  }
  function at(e){var r=box.getBoundingClientRect();var p=vert?(e.clientX-r.left)/r.width:(e.clientY-r.top)/r.height;pos=Math.max(0,Math.min(100,p*100));draw();}
  box.addEventListener('pointerdown',function(e){drag=true;try{box.setPointerCapture(e.pointerId);}catch(_){}at(e);});
  box.addEventListener('pointermove',function(e){if(drag)at(e);});
  box.addEventListener('pointerup',function(){drag=false;});
  box.addEventListener('pointercancel',function(){drag=false;});
  box.addEventListener('keydown',function(e){var k=e.key,d=e.shiftKey?10:2;
    if(k==='ArrowLeft'||k==='ArrowUp'){pos=Math.max(0,pos-d);draw();e.preventDefault();}
    else if(k==='ArrowRight'||k==='ArrowDown'){pos=Math.min(100,pos+d);draw();e.preventDefault();}});
  dirB.addEventListener('click',function(){vert=!vert;box.classList.toggle('v',vert);box.classList.toggle('h',!vert);dirB.textContent=vert?'Linie waagrecht':'Linie senkrecht';draw();});
  fsB.addEventListener('click',function(){
    var fe=document.fullscreenElement||document.webkitFullscreenElement;
    if(fe){(document.exitFullscreen||document.webkitExitFullscreen).call(document);return;}
    var rq=box.requestFullscreen||box.webkitRequestFullscreen;
    if(rq){try{var p=rq.call(box);if(p&&p.catch)p.catch(function(){fsB.textContent='Vollbild nicht erlaubt';});}catch(_){fsB.textContent='Vollbild nicht erlaubt';}}
  });
  draw();
}
var els=document.querySelectorAll('.cmp');for(var i=0;i<els.length;i++)setup(els[i]);
function h(){try{parent.postMessage({type:'iframe:height',height:Math.ceil(document.documentElement.scrollHeight)},'*');}catch(_){}}
window.addEventListener('load',h);window.addEventListener('resize',h);
document.addEventListener('fullscreenchange',h);
h();
})();
</script></body></html>
"""

SLIDER_ITEM = r"""<div class="cmp"><div class="bar"><b>__LABEL__</b><span class="sp"></span><button class="dir" type="button" title="Trennlinie senkrecht/waagrecht">Linie waagrecht</button><button class="fs" type="button" title="Vollbild (Esc beendet)">Vollbild</button></div><div class="box v" tabindex="0" data-w="__W__" data-h="__H__" aria-label="Vorher/Nachher-Vergleich, mit Maus, Finger oder Pfeiltasten verschieben"><img src="__ORIG__" alt="Original"><img class="res" src="__RES__" alt="Ergebnis"><div class="line"></div><div class="knob">⇔</div><span class="tag t1">Original</span><span class="tag t2">Ergebnis</span></div></div>"""

SERIES_IMAGE_MAX = 1536  # longest side of the image sent to the prompt LLM
BILDART_VALUES = ("edit", "control")  # --bildart; first entry is the default
DEFAULT_SERIES_SYSTEM_EDIT = (
    "You write edit instructions for an image-editing model. An input image is "
    "attached; the editing model sees this image and applies one instruction at a "
    "time. You receive a brief, a number N and optionally a target length, fixed "
    "requirements and a list of allowed aspect ratios. Look at the image carefully. "
    "Write exactly N clearly different instructions that each fulfil the brief. Every "
    "instruction says precisely what to change and what must stay the same (for "
    "example: keep the subject, its pose and its identity unchanged), referring to "
    "elements that are visible in the image. Write in English as plain imperative "
    "sentences. No keyword lists, no weights, no quality tags. Never add trigger "
    "words, LoRA names or anything starting with --. If a target length is given, keep "
    "every instruction close to it. If fixed requirements are given, honour them in "
    "every instruction. If allowed aspect ratios are given, pick for every instruction "
    "the one that fits best. Reply only with the JSON object."
)
DEFAULT_SERIES_SYSTEM_CONTROL = (
    "You write prompts for the text-to-image model Krea 2. It is guided by the "
    "structure (depth or pose) of an attached input image but does not see its "
    "colours, textures or details. You receive a brief, a number N and optionally a "
    "target length, fixed requirements and a list of allowed aspect ratios. Look at "
    "the image carefully. Write exactly N clearly different prompts that all fulfil "
    "the brief. Every prompt describes the main subject of the image concretely - "
    "species or type, colours, markings, clothing, distinctive features - so that it "
    "stays recognisable, keeps its pose, and then applies the brief to setting, "
    "season, lighting, style and mood. Write every prompt in English as natural "
    "descriptive language: start with the overall style or medium, then the subject, "
    "setting, lighting and mood. No keyword lists, no weights, no quality tags, no "
    "negative prompts. Never add trigger words, LoRA names or anything starting with "
    "--. If a target length is given, keep every prompt close to it. If fixed "
    "requirements are given, honour them in every prompt. If allowed aspect ratios "
    "are given, pick for every prompt the one that fits its composition best. Reply "
    "only with the JSON object."
)
LIST_HEADER = "**Prompt-Serie**"  # first line of a prompt list in the chat
# One list entry: "3. [16:9] text" or "3. text" (also "3)")
LIST_LINE_RE = re.compile(r"^\s*(\d+)[.)]\s+(?:\[([^\]]*)\]\s*)?(.*\S)\s*$")
# v0.15.0: total length hint, appended when prompts x words >= series_total_hint
SERIES_TOTAL_HINT = (
    "In total about {total:,} words are expected ({n} {prompts} × about {words} "
    "words). A long answer is fine – do not shorten individual prompts to save space."
)

# --- Spoken commands (v0.15.0) ---
# A dictated text may end with "Serie" plus commands; see _voice_parse.
VOICE_SIGNAL = "serie"
VOICE_PUNCT = ".,;:!?"  # stripped from both ends of every word
VOICE_FILLERS = {
    "und", "bitte", "mit", "je", "von", "im", "in", "als", "jeweils", "lang",
    "nummer", "nummern",
}
VOICE_COUNT_UNITS = {"bilder", "bildern", "bild", "prompts", "prompt", "stück"}
VOICE_WORD_UNITS = {"worte", "wörter", "worten", "wörtern"}
VOICE_FORMATS = {"querformat": "16:9", "hochformat": "9:16", "quadratisch": "1:1"}
_DE_UNITS = {
    "ein": 1, "eins": 1, "zwei": 2, "zwo": 2, "drei": 3, "vier": 4, "fünf": 5,
    "sechs": 6, "sieben": 7, "acht": 8, "neun": 9,
}
_DE_TEENS = {
    "zehn": 10, "elf": 11, "zwölf": 12, "dreizehn": 13, "vierzehn": 14,
    "fünfzehn": 15, "sechzehn": 16, "siebzehn": 17, "achtzehn": 18, "neunzehn": 19,
}
_DE_TENS = {
    "zwanzig": 20, "dreißig": 30, "dreissig": 30, "vierzig": 40, "fünfzig": 50,
    "sechzig": 60, "siebzig": 70, "achtzig": 80, "neunzig": 90,
}
_DE_COMPOUND_RE = re.compile(
    r"(ein|zwei|drei|vier|fünf|sechs|sieben|acht|neun)und("
    + "|".join(_DE_TENS)
    + r")"
)

# Nodes recognised by their class_type: class_type -> input field
SEED_FIELDS = {
    "RandomNoise": "noise_seed",
    "KSampler": "seed",
    "KSamplerAdvanced": "noise_seed",
    "SamplerCustom": "noise_seed",
}
STEP_FIELDS = {
    "BasicScheduler": "steps",
    "KSampler": "steps",
    "KSamplerAdvanced": "steps",
}
LATENT_TYPES = {"EmptyLatentImage", "EmptySD3LatentImage", "EmptyLatentImagePresets"}
LORA_TYPES = {"LoraLoader", "LoraLoaderModelOnly"}
MODEL_EXTS = (".safetensors", ".gguf", ".ckpt", ".pt", ".sft", ".bin")
IMAGE_OUTPUT_TYPES = {
    "SaveImage",
    "PreviewImage",
    "SaveImageWebsocket",
    "SaveAnimatedWEBP",
    "SaveAnimatedPNG",
    "Image Save",
    "SaveImageExtended",
}
CFG_FIELDS = {"CFGGuider": "cfg", "KSampler": "cfg", "KSamplerAdvanced": "cfg"}

# --- Audio workflows (v0.17.0) ---
AUDIO_OUTPUT_TYPES = {
    "SaveAudio",
    "SaveAudioMP3",
    "SaveAudioOpus",
    "SaveAudioAdvanced",
    "PreviewAudio",
}
# Text encoders of ACE-Step; the pipe finds tags/lyrics and the music
# parameters by field name, so the 1.0 encoder works for what it has.
AUDIO_ENCODER_PREFIX = "TextEncodeAceStepAudio"
AUDIO_LATENT_TYPES = {"EmptyAceStep1.5LatentAudio", "EmptyAceStepLatentAudio"}
# flag -> field of the encoder
AUDIO_ENCODER_FIELDS = {
    "bpm": "bpm",
    "tonart": "keyscale",
    "takt": "timesignature",
    "sprache": "language",
    "dauer": "duration",
    "temp": "temperature",
    "lm-cfg": "cfg_scale",
    "top-p": "top_p",
}
AUDIO_COMBO_FLAGS = ("takt", "sprache", "tonart")  # checked against ComfyUI's list
# flag -> (type, lowest, highest); bounds as in ComfyUI's node definitions
# (top-p narrowed to the meaningful 0..1)
AUDIO_NUMERIC_FLAGS = {
    "bpm": (int, 10, 300),
    "dauer": (float, 1, 1000),
    "temp": (float, 0, 2),
    "lm-cfg": (float, 0, 100),
    "top-p": (float, 0, 1),
    "batch": (int, 1, 1000),
}
AUDIO_FORMATS = ("flac", "mp3", "opus")
AUDIO_QUALITY = {  # options of SaveAudioAdvanced, first = default
    "mp3": ["V0", "128k", "320k"],
    "opus": ["128k", "64k", "96k", "192k", "320k"],
}
AUDIO_QUALITY_NODES = {"SaveAudioMP3": "mp3", "SaveAudioOpus": "opus"}
AUDIO_EXTS = (".flac", ".mp3", ".opus", ".ogg", ".wav", ".m4a")
AUDIO_INLINE_MAX = 20 * 1024 * 1024  # base64 fallback only below this size
# Style templates (v0.17.0 part 2). Flags a template may carry:
STYLE_VALUE_FLAGS = tuple(AUDIO_ENCODER_FIELDS) + ("format", "qualität")
# Commands around templates - never stored as defaults or in a template
STYLE_COMMAND_FLAGS = {
    "stil",
    "stile",
    "stil-zeigen",
    "stil-speichern",
    "stil-löschen",
    "überschreiben",
    "titel",
    "beschreibung",
    "ja",
}
STYLE_NAME_MAX = 40
# Nodes whose value can stand in for a linked seed field (v0.17.0)
SEED_SOURCE_FIELDS = ("value", "seed", "noise_seed", "int")

# Blocks that Open WebUI itself writes into the message text (for example
# the description of attached files). They do not belong in the prompt.
WRAPPER_TAGS = (
    "attached_files",
    "context",
    "source",
    "files",
    "file",
    "chat_history",
    "user_context",
    "memory_context",  # Open WebUI memory feature, appended to the system message
)
WRAPPER_RE = re.compile(
    r"<("
    + "|".join(WRAPPER_TAGS)
    + r")\b[^>]*>.*?</\1\s*>|<(?:"
    + "|".join(WRAPPER_TAGS)
    + r")\b[^>]*/?>",
    re.S | re.I,
)

# Open WebUI's Context Compaction puts the chat summary into the system
# message with this prefix. Not an XML block, so handled separately.
COMPACTION_MARKER = "[CONVERSATION SUMMARY]"


_JSON_LOCKS: dict = {}
_JSON_LOCKS_GUARD = threading.Lock()


@contextmanager
def _json_lock(path: Path):
    """Serialise read-modify-write of a JSON file (v0.17.0, review point 6):
    a thread lock inside this process plus an flock on "<file>.lock" for
    several worker processes. Held only for the short synchronous update."""
    with _JSON_LOCKS_GUARD:
        lock = _JSON_LOCKS.setdefault(str(path), threading.Lock())
    with lock:
        handle = None
        if fcntl is not None:
            try:
                handle = open(f"{path}.lock", "a")
                fcntl.flock(handle, fcntl.LOCK_EX)
            except OSError:
                handle = None  # read-only folder etc.: thread lock only
        try:
            yield
        finally:
            if handle is not None:
                try:
                    fcntl.flock(handle, fcntl.LOCK_UN)
                finally:
                    handle.close()


def _read_json(path: Path) -> tuple[dict, Optional[str]]:
    """(content, error). A missing file is an empty dict without error; a
    broken one returns ({}, reason) and stays untouched."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}, None
    except OSError as e:
        return {}, f"nicht lesbar ({e})"
    try:
        data = json.loads(text) if text.strip() else {}
    except ValueError as e:
        return {}, f"kein gültiges JSON ({e})"
    if not isinstance(data, dict):
        return {}, "kein JSON-Objekt"
    return data, None


def _write_json_atomic(path: Path, data: dict):
    """Write into a temp file next to the target, then os.replace: readers
    see the old or the new file, never half of it."""
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _update_json(path: Path, change: Callable[[dict], Any], keep_broken: bool):
    """Locked read-modify-write. change(data) edits data in place and
    returns a result; returning None (or raising) writes nothing.
    A broken file: keep_broken=True refuses (ValueError), otherwise it is
    renamed to "<file>.defekt-<time>" and the update starts empty."""
    with _json_lock(path):
        data, err = _read_json(path)
        if err:
            if keep_broken:
                raise ValueError(f"{path.name}: {err}")
            try:
                os.replace(path, path.with_name(f"{path.name}.defekt-{time.strftime('%Y%m%d-%H%M%S')}"))
            except OSError:
                pass
        result = change(data)
        if result is not None:
            _write_json_atomic(path, data)
        return result


def _style_key(text: str) -> str:
    """Style name as stored: lower case, umlauts spelled out, a-z0-9 and -."""
    text = str(text).strip().lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    return _slug(text)


def _split_lyrics(text: str) -> tuple[str, str]:
    """Audio messages (v0.17.0): the lyrics run from the first line that
    starts with "[" (e.g. "[Verse 1 - Lead Vocal]") up to the next flag or
    the end. Returns (everything else, lyrics). "--" and the em dash start
    a flag everywhere, inside the lyrics too (decision 2026-11-27)."""
    m = re.search(r"(?m)^[ \t]*\[", text)
    if not m:
        return text, ""
    start = m.start()
    flag = FLAG_RE.search(text, m.end())
    end = flag.start() if flag else len(text)
    return text[:start] + "\n" + text[end:], text[start:end].strip()


def _strip_wrappers(text: str) -> str:
    """Remove the XML blocks inserted by Open WebUI from the raw text."""
    cleaned = WRAPPER_RE.sub(" ", text)
    return re.sub(r"[ \t]*\n[ \t]*\n+", "\n\n", cleaned).strip()


def _de_below_100(word: str) -> Optional[int]:
    if word in _DE_UNITS:
        return _DE_UNITS[word]
    if word in _DE_TEENS:
        return _DE_TEENS[word]
    if word in _DE_TENS:
        return _DE_TENS[word]
    m = _DE_COMPOUND_RE.fullmatch(word)
    if m:
        return _DE_UNITS[m.group(1)] + _DE_TENS[m.group(2)]
    return None


def _de_number(word: str) -> Optional[int]:
    """A number given as digits or as a German number word below 1000
    ("zwölf", "dreiundzwanzig", "hundertzwanzig", "einhundertfünfzig").
    None if the word is no number. (v0.15.0)"""
    word = word.lower()
    if re.fullmatch(r"[0-9]+", word):
        return int(word)
    if "hundert" in word:
        pre, _sep, post = word.partition("hundert")
        if pre in ("", "ein"):
            hundreds = 1
        elif pre in _DE_UNITS and pre != "eins":
            hundreds = _DE_UNITS[pre]
        else:
            return None
        if post.startswith("und"):
            post = post[3:]  # "hundertundzwanzig"
        rest = _de_below_100(post) if post else 0
        if rest is None:
            return None
        return hundreds * 100 + rest
    return _de_below_100(word)


def _voice_parse(text: str) -> Optional[dict]:
    """Spoken commands at the end of a dictated text (v0.15.0).

    The command part starts at the last "Serie" that is directly followed
    (after fillers) by a command; everything after it must be a command or
    a filler. Case and punctuation at the words do not matter - Whisper
    often sets no punctuation at all. Returns None when there is no
    command part, otherwise a dict with
      prompt  - the text before the command part
      flags   - the generated flags (serie, los, words, ar, nowait)
      spoken  - flag -> spoken words, for notes
      unknown - words that were not understood (non-empty = stop)
      tail    - the command part as dictated
    """
    tokens = []
    for m in re.finditer(r"\S+", text):
        tokens.append((m.group(0).strip(VOICE_PUNCT).lower(), m.start(), m.group(0)))

    def is_command_start(word: str) -> bool:
        return (
            _de_number(word) is not None
            or word in VOICE_FORMATS
            or word in ("sofort", "los")
        )

    def skip_fillers(j: int) -> int:
        while j < len(tokens) and (not tokens[j][0] or tokens[j][0] in VOICE_FILLERS):
            j += 1
        return j

    start = None
    for i, (word, _pos, _orig) in enumerate(tokens):
        if word != VOICE_SIGNAL:
            continue
        j = skip_fillers(i + 1)
        if j < len(tokens) and is_command_start(tokens[j][0]):
            start = i

    if start is None:
        return None

    count = words = ar = None
    nowait = los = False
    selection: list = []
    spoken: dict = {}
    unknown: list = []
    first = True  # no command read yet: a bare number is the count
    in_selection = False  # numbers right after "los" select list entries
    k = start + 1
    while k < len(tokens):
        word, _pos, orig = tokens[k]
        shown = orig.strip(VOICE_PUNCT)
        if not word or word in VOICE_FILLERS:
            k += 1
            continue
        nxt = tokens[k + 1][0] if k + 1 < len(tokens) else ""
        number = _de_number(word)
        if number is not None and nxt in VOICE_COUNT_UNITS:
            count = number
            spoken["serie"] = f"{shown} {tokens[k + 1][2].strip(VOICE_PUNCT)}"
            in_selection = False
            k += 2
        elif number is not None and nxt in VOICE_WORD_UNITS:
            words = number
            spoken["words"] = f"{shown} {tokens[k + 1][2].strip(VOICE_PUNCT)}"
            in_selection = False
            k += 2
        elif number is not None and in_selection:
            selection.append(number)
            k += 1
        elif number is not None and first:
            count = number
            spoken["serie"] = f"Serie {shown}"
            k += 1
        elif in_selection and re.fullmatch(r"[0-9]+(?:,[0-9]+)+", word):
            selection.extend(int(x) for x in word.split(","))
            k += 1
        elif word in VOICE_FORMATS:
            ar = VOICE_FORMATS[word]
            spoken["ar"] = shown
            in_selection = False
            k += 1
        elif word == "sofort":
            nowait = True
            spoken["nowait"] = shown
            in_selection = False
            k += 1
            if k < len(tokens) and tokens[k][0] == "starten":
                spoken["nowait"] = f"{shown} {tokens[k][2].strip(VOICE_PUNCT)}"
                k += 1
        elif word == "los":
            los = True
            in_selection = True
            k += 1
        else:
            unknown.append(shown)
            in_selection = False
            k += 1
        first = False

    prompt = text[: tokens[start][1]].rstrip()
    while prompt and prompt[-1] in ",;:":
        prompt = prompt[:-1].rstrip()
    selection_text = ",".join(str(x) for x in selection)
    if los:
        spoken["los"] = ("los " + " ".join(str(x) for x in selection)).strip()

    flags: dict = {}
    if los and not prompt and count is None:
        # "Serie los": render the latest list; "sofort" means the same here
        flags["los"] = selection_text
        if words is not None:
            flags["words"] = str(words)
        if ar:
            flags["ar"] = ar
    else:
        flags["serie"] = str(count) if count is not None else ""
        if los:
            flags["los"] = selection_text
        if words is not None:
            flags["words"] = str(words)
        if ar:
            flags["ar"] = ar
        if nowait:
            flags["nowait"] = ""
    spoken.setdefault("serie", "Serie")
    return {
        "prompt": prompt,
        "flags": flags,
        "spoken": spoken,
        "unknown": unknown,
        "tail": text[tokens[start][1] :].strip(),
    }


# v0.15.0: "--" or the em dash Open WebUI makes of it; the en dash no
# longer starts a flag
# v0.17.0: umlauts allowed in flag names (--qualität)
FLAG_RE = re.compile(r"(?:--|\u2014)\s*([a-zA-ZäöüÄÖÜß][a-zA-Z0-9äöüÄÖÜß_-]*)")

# Flags that print something instead of rendering - they need no prompt
COMMAND_FLAGS = {
    "help",
    "loras",
    "reset",
    "anleitung",
    "kill-ollama-tasks",
    "unload-ollama",
    "unload-comfy",
    "handover",
    "handover-comfy",
    "handover-ollama",
    "serie",
    "nowait",
    "los",
    "editserie",
}  # admin clean-up + handover + image series (v0.14.0) + edit series (v0.19.0)

# Chat titles that count as "no title yet" (compared in lower case)
EMPTY_TITLES = {"", "new chat", "neuer chat"}


_RESET_HINT = (
    "\n\nHäufige Ursache sind gespeicherte Vorgaben, die nicht mehr zum Workflow "
    "passen — etwa LoRA-Slots nach einem Umbau. Zum Aufräumen abschicken: `--reset`"
)


def _clip_middle(text: str, limit: int = 2600) -> str:
    """Clip long output in the middle. In tracebacks the actual cause is at
    the very bottom - exactly the part that used to be cut off."""
    if len(text) <= limit:
        return text
    head = int(limit * 0.45)
    tail = limit - head
    return (
        text[:head]
        + f"\n\n… [{len(text) - limit} Zeichen ausgelassen] …\n\n"
        + text[-tail:]
    )


_MIME_BY_SUFFIX = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".flac": "audio/flac",  # v0.17.0: audio results
    ".mp3": "audio/mpeg",
    ".opus": "audio/ogg",
    ".ogg": "audio/ogg",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
}


def _mime_for(filename: str) -> str:
    """MIME type from the file name; unknown endings count as PNG. (v0.13.3)"""
    return _MIME_BY_SUFFIX.get(Path(filename or "").suffix.lower(), "image/png")


def _duration(seconds: float) -> str:
    """Make seconds readable: '8,4 s' or '2:05 min'."""
    if seconds < 60:
        return f"{seconds:.1f} s".replace(".", ",")
    minutes, rest = divmod(int(round(seconds)), 60)
    return f"{minutes}:{rest:02d} min"


def _combo_options(spec) -> list[str]:
    """Extract the selectable values from an object_info entry.

    ComfyUI returns two formats:
      old : [["16:9 (Widescreen)", "1:1 (Square)", ...], {...}]
      new : ["COMBO", {"options": ["16:9 (Widescreen)", ...]}]
    Without this distinction the type name "COMBO" is read as a list
    and falls apart into its letters.
    """
    if not isinstance(spec, (list, tuple)) or not spec:
        return []
    first = spec[0]
    if isinstance(first, (list, tuple)):
        return [str(o) for o in first]
    for part in spec[1:]:
        if isinstance(part, dict):
            opts = part.get("options")
            if isinstance(opts, (list, tuple)):
                return [str(o) for o in opts]
    return []


def _text_field(inputs: dict) -> str:
    """Find the input field the prompt text belongs in.

    Nodes name it differently (text, value, prompt, instruction ...), so try
    the known names first, then the first unconnected string input.
    """
    for candidate in ("text", "value", "prompt", "instruction", "string", "caption"):
        if isinstance(inputs.get(candidate), str):
            return candidate
    for key, value in inputs.items():
        if isinstance(value, str):
            return key
    return "text"


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _suffix_clean(text) -> str:
    """An addition to a file name: letters, digits and hyphens only.
    ComfyUI numbers its files by what stands between "<prefix>_" and the
    next "_"; an addition that starts with a digit ("ComfyUI_8189_...")
    would be read as that number by every job with the bare prefix and
    push its counter up, so it gets a letter in front."""
    out = re.sub(r"[^A-Za-z0-9]+", "-", str(text or "")).strip("-")
    if out[:1].isdigit():
        out = "i" + out
    return out


def _node_sort_key(node_id: str):
    """Sorts '30:3' before '49' and both before 'abc' - as close to graph order as possible."""
    parts = node_id.split(":")
    try:
        return (0, [int(p) for p in parts])
    except ValueError:
        return (1, [node_id])


def _ollama_error(body) -> str:
    """The message of an error answer from Ollama ({"error": "..."}),
    otherwise the text itself. One line, at most 1500 characters."""
    text = str(body or "").strip()
    try:
        obj = json.loads(text)
        if isinstance(obj, dict) and obj.get("error"):
            text = str(obj["error"])
    except Exception:
        pass
    return " ".join(text.split())[:1500]


def _short_reason(text, limit: int = 200) -> str:
    """One line for a note or an error message. Long texts are cut in the
    MIDDLE: when Ollama's runner crashes, the cause stands at the very end,
    after the exit status and Windows' explanation of it."""
    text = " ".join(str(text or "").split()).replace("`", "'")
    if len(text) <= limit:
        return text
    head = int(limit * 0.4)
    tail = limit - head - 3
    first, last = text[:head], text[-tail:]
    if " " in first:  # cut between words
        first = first.rsplit(" ", 1)[0]
    if " " in last:
        last = last.split(" ", 1)[1]
    return first.rstrip() + " … " + last.lstrip()


class _LlmAttempts:
    """v0.20.0: order of attempts for the pipe's own requests to Ollama
    (prompt list of a series, translation).

    Both switch thinking off ("think": false). Before, ANY failure of
    the first attempt led on to an attempt WITHOUT the think field, and
    Ollama then lets a model that can think do so. Seen live: Ollama's
    runner crashed while loading ("CUDA error: shared object
    initialization failed", HTTP 500 after 38 s), the second attempt
    loaded again, went through and thought - for a prompt list that is
    meant to come without thinking. Now:

    - A request that FAILED (HTTP error, error in the stream, broken
      connection) is repeated once, unchanged, after a short pause; the
      reason goes to the notes. A second failure ends the request.
    - Ollama says the model has no thinking ("... does not support
      thinking"): the think field is left out from then on. That is the
      normal way for such a model on older Ollama versions - no note,
      and it does not use up the repeat.
    - An answer that arrived but is of NO USE (empty, no valid JSON):
      next with the instruction inside the prompt instead of the system
      role (templates without one), thinking still off. Only as the very
      last resort without the think field, with a note.

    At most four requests; normally one.
    """

    PAUSE = 1.0  # seconds before a failed request is repeated

    def __init__(self, to: str, who: str):
        # for the notes: "ein Anlauf <to> ist gescheitert", "<who> hat ..."
        self.to = to  # "an das Prompt-Modell", "der Übersetzung"
        self.who = who  # "das Prompt-Modell", "das Übersetzungsmodell"
        self.inline = False  # instruction inside the prompt, no system role
        self.think_off = True  # send "think": false
        self.repeat_left = 1
        self.round = 1  # counts repeats and changed requests, for the status line
        self.notes: list = []
        self.last_err: Optional[str] = None

    def payload(self, base: dict, prompt: str, system: str) -> dict:
        out = dict(base)
        if self.inline:
            out["prompt"] = f"{system}\n\n{prompt}"
        else:
            out["prompt"] = prompt
            out["system"] = system
        if self.think_off:
            out["think"] = False
        return out

    def label(self, name: str) -> str:
        """Start of the status line: "Serie", later "Serie (2. Anlauf)"."""
        return name if self.round == 1 else f"{name} ({self.round}. Anlauf)"

    async def failed(self, reason) -> bool:
        """The request itself failed. True: send the next one."""
        reason = " ".join(str(reason or "").split()) or "unbekannter Fehler"
        self.last_err = reason
        low = reason.lower()
        if self.think_off and "think" in low and "support" in low:
            self.think_off = False
            return True
        if self.repeat_left > 0:
            self.repeat_left -= 1
            self.round += 1
            self.notes.append(
                f"ein Anlauf {self.to} ist gescheitert (`{_short_reason(reason)}`) "
                "und wurde wiederholt"
            )
            await asyncio.sleep(self.PAUSE)
            return True
        return False

    def unusable(self, reason: str) -> bool:
        """An answer arrived, but it is of no use. True: send the next one."""
        self.last_err = reason
        if not self.inline:
            self.inline = True
            self.round += 1
            return True
        if self.think_off:
            self.think_off = False
            self.round += 1
            self.notes.append(
                f"{self.who} hat nichts Brauchbares geliefert ({reason}), "
                "letzter Anlauf ohne abgeschaltetes Denken"
            )
            return True
        return False


class _SlotPool:
    """v0.20.0: the GPU slots of one series, one worker per slot.

    Alpaka (v5.5+) hands out one image slot per ComfyUI instance. A
    series hands its jobs to the pool; every worker takes the next open
    job as soon as its instance is free, so a faster card simply renders
    more of them (the last job is left to the faster card if that one
    will have it ready sooner, see _better_left). The series fetches the
    results in job order with result(i), so its output looks exactly as
    before.

    Robustness: a job that failed on one instance is tried once more on
    another one, if there is one. An instance that cannot be reached
    leaves the pool at once; an instance whose failures did not repeat
    elsewhere leaves it after POOL_BLAME_LIMIT of them. While a job is
    in trouble (waiting for its second try, or failed for good and not
    yet shown by the series), no later job starts (_hold_from). With one
    worker (one instance, an older
    Alpaka, no Alpaka, parallel_series off) the jobs run strictly one
    after another, as in earlier versions.

    Instances that become reachable while the series runs: the slots
    are asked for when the series starts, one per instance that answers
    at that moment - an instance started later used to stay unused until
    the series was over. Now the pool looks again right before a worker
    takes a job (_look_again), but only while it uses fewer instances
    than Alpaka knows and a further job is open: GET /proxy/comfy (Alpaka
    probes its instances on that request, nothing is polled in between),
    in the background - the job does not wait for it. For every instance
    that answers beyond the ones in use, a further slot is asked for
    (_more), and the new worker takes the next open job. An instance
    that dropped out with a lost connection may come back this way (as
    a new worker; a job never goes twice to the same instance, see
    _had); when it is lost again (POOL_LOSS_LIMIT) it stays out, so that
    an instance that keeps crashing cannot make every job fail first.
    An instance left out because its failures went through elsewhere
    stays out; that count belongs to the instance and survives its
    return."""

    def __init__(self, pipe, emitter, label, tag, status_label, comfy, jobs):
        self.pipe = pipe
        self.emitter = emitter
        self.label = label
        self.tag = tag
        self.status_label = status_label
        comfy = comfy or {}
        self.fallback = comfy.get("base") or pipe.valves.comfy_url.rstrip("/")
        self.count = int(comfy.get("count") or 0)  # instances Alpaka knows
        self.named = self.count > 1
        want = int(comfy.get("online") or 0)
        if not getattr(pipe.valves, "parallel_series", True):
            want = 1
        # further instances may join while the series runs (_look_again)
        self.grow = (
            self.named
            and bool(pipe.valves.use_alpaka_proxy)
            and bool(getattr(pipe.valves, "parallel_series", True))
        )
        self._looking: Optional[asyncio.Task] = None
        self._lost_count: dict = {}  # instance -> lost connections in this series
        self._loss_note: dict = {}  # instance -> its "nicht mehr erreichbar" note
        self._barred: set = set()  # instances that are not taken in again
        self.want = max(1, min(want, int(jobs)))
        self.total = int(jobs)
        self._beats: list = []
        self.workers: list = []
        self.notes: list = []
        self.abort_note: Optional[str] = None
        self.lost = False
        self.on_final: Optional[Callable] = None
        self._jobs: list = []
        self._pending: list = []
        self._results: dict = {}
        self._tasks: list = []
        self._extra: list = []
        self._aborts: list = []
        self._event = asyncio.Event()
        self._started = False
        self._closed = False
        self._asked = 0  # the series has looked at all results before this one

    # -- slots ---------------------------------------------------------

    @property
    def slot_id(self) -> Optional[str]:
        """The first slot: marks the translation request (pass-through)."""
        return self.workers[0]["slot_id"] if self.workers else None

    async def open(self) -> Optional[str]:
        """Get the first slot - waiting shows in the status line - and
        ask for the others in the background. Returns an error text or
        None. Without Alpaka there is one worker without a slot."""
        if not self.pipe.valves.use_alpaka_proxy:
            self._add_worker({"id": None, "base": "", "name": ""})
            return None
        slot, err = await self.pipe._acquire_slot(
            self.emitter, self.label, self.tag, self.status_label,
            jobs=self.progress(),
        )
        if err:
            return err
        self._add_worker(slot)
        for _ in range(self.want - 1):
            self._extra.append(asyncio.create_task(self._more()))
        return None

    async def _more(self, late: bool = False):
        """A further slot, waited for silently. It joins whenever Alpaka
        grants it - at once if the instance is free, later if somebody
        else is still rendering there, never if a chat request is next.
        late: asked for while the series was already running (see
        _look_again) - given back if no job is left for that instance."""
        slot, err = await self.pipe._acquire_slot(
            None, self.label, self.tag, self.status_label, quiet=True,
            jobs=self.progress(),
        )
        if err or not slot:
            return
        key = self._key(slot.get("name"), slot.get("base") or self.fallback)
        if (
            self._closed
            or self._all_final()
            or key in self._barred
            or (late and all(key in self._tried_keys(j) for j in self._pending))
        ):
            await asyncio.shield(self.pipe._release_slot(slot["id"]))
            return
        self._add_worker(slot, late=late)

    @staticmethod
    def _key(name, base) -> str:
        """What an instance is remembered by: its address as Alpaka
        gives it (the same text in a slot and in the overview), else its
        name - names need not be unique."""
        return str(base or name or "").strip().rstrip("/").lower()

    def _active(self) -> int:
        return sum(
            1 for w in self.workers if w["alive"] and not w["retire"] and not w["released"]
        )

    def _look_again(self):
        """Called right before a worker takes a job: has a further
        instance become reachable? Starts at most one look at a time, in
        the background, and only while the series uses fewer instances
        than Alpaka knows (and may still take in) and a job beyond the
        one being taken is open."""
        if not self.grow or self._closed:
            return
        if self._looking is not None and not self._looking.done():
            return
        if len(self._pending) < 2:
            return
        waiting = sum(1 for t in self._extra if not t.done())
        if self._active() + waiting >= self.count - len(self._barred):
            return
        self._looking = asyncio.create_task(self._look())

    async def _look(self):
        try:
            comfy = await self.pipe._comfy_overview()
            if self._closed:
                return
            usable = [
                i
                for i in ((comfy or {}).get("instances") or [])
                if i.get("online")
                and self._key(i.get("name"), i.get("url")) not in self._barred
            ]
            waiting = sum(1 for t in self._extra if not t.done())
            need = min(len(usable) - self._active() - waiting, len(self._pending))
            for _ in range(max(0, need)):
                self._extra.append(asyncio.create_task(self._more(late=True)))
        except asyncio.CancelledError:
            raise
        except Exception:
            pass  # looking again must never disturb the series

    def _joined(self, w: dict):
        """Note for an instance that came (back) while the series ran -
        written when it takes its first job."""
        name = w["name"] or "Eine weitere ComfyUI-Instanz"
        if w["key"] not in self._lost_count:
            self.notes.append(f"{name} kam während der Serie dazu")
            return
        back = f"{name} war zwischendurch nicht erreichbar und kam später wieder dazu"
        old = self._loss_note.pop(w["key"], None)
        if old and old in self.notes:
            self.notes[self.notes.index(old)] = back
        else:
            self.notes.append(back)

    def _add_worker(self, slot: dict, late: bool = False):
        name = slot.get("name") or ""
        base = slot.get("base") or self.fallback
        key = self._key(name, base)
        w = {
            "id": len(self.workers),
            "slot_id": slot.get("id"),
            "base": base,
            "name": name,
            "key": key,  # the instance - a returning one gets a new worker
            "late": late,  # joined while the series ran, no job taken yet
            "state": {"lost": False},
            "hb": None,
            "alive": True,
            "retire": False,
            "released": False,
            "busy": False,
            "status": "",
            "done": 0,
            # failures that went through elsewhere count per instance
            "blamed": max((v["blamed"] for v in self.workers if v["key"] == key), default=0),
            "t0": 0.0,  # start of the running job
            "spent": 0.0,  # seconds of the jobs that went through
            "avg": 0.0,  # ... per job (0 = none finished yet)
        }
        w["emit"] = self._emitter_for(w)
        if w["slot_id"]:
            w["hb"] = asyncio.create_task(
                self.pipe._heartbeat_loop(w["slot_id"], w["state"], self.progress)
            )
        self.workers.append(w)
        if self._started:
            self._tasks.append(asyncio.create_task(self._work(w)))
            self._beat()  # the new slot may carry older numbers
        self._notify()

    def progress(self) -> tuple:
        """(jobs of the series, settled so far) for Alpaka's status
        (v5.6+): whoever waits behind the series is told how many images
        are still to come."""
        return self.total, len(self._results)

    def _beat(self):
        """Tell Alpaka the progress right away (an extra heartbeat per
        slot) instead of with the next regular one up to 10 s later."""
        if self._closed:
            return
        total, done = self.progress()
        self._beats = [t for t in self._beats if not t.done()]
        for w in self.workers:
            if w["slot_id"] and w["alive"] and not w["released"]:
                self._beats.append(
                    asyncio.create_task(
                        self.pipe._proxy_post(
                            "/proxy/heartbeat",
                            {"slot_id": w["slot_id"], "jobs_total": total, "jobs_done": done},
                            timeout_s=8,
                        )
                    )
                )

    def where(self, w: dict) -> str:
        """Instance name for status and info lines - only where Alpaka
        knows more than one instance, otherwise it says nothing new."""
        return w["name"] if self.named else ""

    def _emitter_for(self, w: dict):
        """Status lines of all busy workers side by side in ONE line;
        everything else goes straight through."""

        async def emit(event):
            if isinstance(event, dict) and event.get("type") == "status":
                w["status"] = str((event.get("data") or {}).get("description") or "")
                texts = [v["status"] for v in self.workers if v["busy"] and v["status"]]
                await self.pipe._emit(self.emitter, " · ".join(texts))
            elif self.emitter:
                out = self.emitter(event)
                if inspect.isawaitable(out):
                    await out

        return emit

    # -- jobs ----------------------------------------------------------

    def start(self, runs: list, on_final: Optional[Callable] = None):
        """runs: one coroutine function per job, called as run(worker)
        and returning a _render_job result (or kind "skipped"; a result
        with "noretry" is never repeated elsewhere). on_final(idx, res)
        is called once per job when its result is settled."""
        self.on_final = on_final
        self._jobs = [
            {"idx": i, "run": run, "tried": [], "gone": [], "last": None}
            for i, run in enumerate(runs)
        ]
        self._pending = list(self._jobs)
        self._started = True
        for w in self.workers:
            self._tasks.append(asyncio.create_task(self._work(w)))

    async def result(self, idx: int) -> dict:
        """The settled result of job idx; waits for it. The series asks
        in job order - asking for idx says it has dealt with everything
        before it (see _hold_from)."""
        if idx > self._asked:
            self._asked = idx
            self._notify()
        while idx not in self._results:
            if self._tasks and all(t.done() for t in self._tasks):
                # no worker left (cannot happen after _leave, but a
                # series must never hang here)
                self._final(self._jobs[idx], self._nobody(), None)
                break
            await self._event.wait()
        return self._results[idx]

    def _notify(self):
        event, self._event = self._event, asyncio.Event()
        event.set()

    def _all_final(self) -> bool:
        return self._started and len(self._results) >= len(self._jobs)

    @staticmethod
    def _nobody() -> dict:
        return {
            "kind": "conn",
            "short": "keine ComfyUI-Instanz mehr verfügbar",
            "text": "Keine ComfyUI-Instanz mehr verfügbar.",
            "notes": [],
        }

    def _hold_from(self) -> Optional[int]:
        """Index of the first job in trouble, or None: a job that failed
        on one instance and still waits for its second try, or one that
        failed for good and that the series has not yet moved past.
        Jobs AFTER it do not start until that is settled: the series may
        be about to end (3 failures in a row) or to skip an editor, and
        it shows a failure before the next job goes out - as it did when
        the jobs ran one after another. It also keeps an instance that
        fails everything from burning through the rest of the series.
        Jobs before it (and the second try itself) still run; the series
        needs their results to get there."""
        held = [
            idx
            for idx, res in self._results.items()
            if idx >= self._asked and res.get("kind") not in ("ok", "skipped")
        ]
        held += [
            j["idx"] for j in self._jobs if j["tried"] and j["idx"] not in self._results
        ]
        return min(held) if held else None

    def _takeable(self, w: dict) -> list:
        """The open jobs worker w may start now, in queue order."""
        limit = self._hold_from()
        return [
            j
            for j in self._pending
            if not self._had(j, w) and (limit is None or j["idx"] <= limit)
        ]

    def _tried_keys(self, job: dict) -> set:
        """The instances on which job already failed."""
        return {v["key"] for v in self.workers if v["id"] in job["tried"]}

    def _had(self, job: dict, w: dict) -> bool:
        """Did job already fail on w's instance - on w itself or on an
        earlier worker of an instance that dropped out and came back?"""
        return w["key"] in self._tried_keys(job)

    def _others_for(self, job: dict) -> bool:
        return any(
            v["alive"] and not v["retire"] and not self._had(job, v)
            for v in self.workers
        )

    async def _work(self, w: dict):
        try:
            while not self._closed and w["alive"] and not w["retire"]:
                mine = self._takeable(w)
                if not mine:
                    if self._all_final():
                        break
                    await self._event.wait()
                    continue
                job = mine[0]
                pause = self._better_left(w, mine)
                if pause:
                    event = self._event
                    try:
                        await asyncio.wait_for(event.wait(), timeout=pause)
                    except asyncio.TimeoutError:
                        pass
                    continue
                self._look_again()  # a further instance reachable by now?
                self._pending.remove(job)
                if w["late"]:
                    w["late"] = False
                    self._joined(w)
                w["busy"] = True
                w["t0"] = time.monotonic()
                try:
                    res = await job["run"](w)
                except asyncio.CancelledError as e:
                    note = getattr(e, "comfy_note", None)
                    if note:
                        self._aborts.append(note)
                    raise
                except Exception as e:  # a bug must not hang the series
                    res = {
                        "kind": "error",
                        "short": f"interner Fehler ({type(e).__name__}: {e})",
                        "text": f"Interner Fehler: {type(e).__name__}: {e}",
                        "notes": [],
                        "noretry": True,
                    }
                finally:
                    w["busy"] = False
                    w["status"] = ""
                self._settle(w, job, res)
        finally:
            w["alive"] = False
            await self._leave(w)

    def _settle(self, w: dict, job: dict, res: dict):
        kind = res.get("kind")
        if kind in ("ok", "skipped") or res.get("noretry"):
            if kind == "ok":
                w["done"] += 1
                w["spent"] += time.monotonic() - w["t0"]
                w["avg"] = w["spent"] / w["done"]
                for v in self.workers:
                    # a lost connection has its own count (_lost_count)
                    if v["id"] in job["tried"] and v["id"] not in job["gone"]:
                        self._blame(v, w)
            self._final(job, res, w)
            return
        job["tried"].append(w["id"])
        job["last"] = (res, w)
        if kind == "conn":
            w["alive"] = False  # unreachable: this worker ends
            job["gone"].append(w["id"])
            key = w["key"]
            self._lost_count[key] = self._lost_count.get(key, 0) + 1
            again = self._lost_count[key] >= POOL_LOSS_LIMIT
            if again:
                self._barred.add(key)  # it is not taken in again
            if self._others_for(job):
                who = w["name"] or "Eine ComfyUI-Instanz"
                if again:
                    self.notes.append(
                        f"{who} war erneut nicht erreichbar – für den Rest "
                        "der Serie nicht mehr verwendet"
                    )
                else:
                    note = f"{who} war nicht mehr erreichbar – der Rest lief ohne sie"
                    self.notes.append(note)
                    self._loss_note[key] = note  # rewritten if it comes back
        if self._others_for(job):
            self._pending.insert(0, job)  # the next free worker repeats it
            self._notify()
        else:
            self._final(job, res, w)

    def _better_left(self, w: dict, mine: list) -> float:
        """Seconds worker w should wait instead of taking a job now, 0 =
        take it. It waits when another instance will have finished ALL
        open jobs before w could finish a single one - in practice the
        last job of a series and the slower card: 49 s there, while the
        faster one is free in 3 s and needs 26 s. Judged by the average
        job time of each instance in this series, so nothing is held
        back before both have finished a job. An instance whose job is
        clearly overdue is not waited for."""
        if not w["avg"]:
            return 0.0
        now = time.monotonic()
        for v in self.workers:
            if v is w or not v["alive"] or v["retire"] or not v["busy"] or not v["avg"]:
                continue
            if any(self._had(j, v) for j in mine):
                continue  # a job only w can still take
            elapsed = now - v["t0"]
            if elapsed > v["avg"] * 1.5 + 5:
                continue
            left = max(0.0, v["avg"] - elapsed)
            if left + len(mine) * v["avg"] < w["avg"]:
                return left + 1.0
        return 0.0

    def _blame(self, v: dict, by: dict):
        """A job failed on v and went through on another instance."""
        # the count belongs to the instance: if it dropped out and came
        # back since, its current worker carries it
        v = next((u for u in reversed(self.workers) if u["key"] == v["key"]), v)
        v["blamed"] += 1
        if (
            v["blamed"] >= POOL_BLAME_LIMIT
            and not v["retire"]
            and any(u is not v and u["alive"] and not u["retire"] for u in self.workers)
        ):
            v["retire"] = True
            self._barred.add(v["key"])  # and it is not taken in again
            self.notes.append(
                f"{v['name'] or 'Eine ComfyUI-Instanz'}: {v['blamed']} Aufträge "
                f"scheiterten dort und liefen auf "
                f"{by['name'] or 'der anderen Instanz'} durch – für den Rest "
                "nicht mehr verwendet"
            )
            self._notify()

    def _final(self, job: dict, res: dict, w: Optional[dict]):
        if job["idx"] in self._results:
            return
        res = dict(res)
        res["where"] = self.where(w) if w else ""
        if res.get("kind") != "ok" and len(job["tried"]) > 1 and self.named:
            # failed everywhere it was tried: name all of them
            res["where"] = " und ".join(
                v["name"] for v in self.workers if v["id"] in job["tried"] and v["name"]
            )
        if res.get("kind") == "ok" and job["tried"]:
            names = [
                v["name"] or "anderer Instanz"
                for v in self.workers
                if v["id"] in job["tried"]
            ]
            res["notes"] = list(res.get("notes") or []) + [
                f"zuerst auf {', '.join(names)} gescheitert, dann auf "
                f"{(w or {}).get('name') or 'der anderen Instanz'} wiederholt"
            ]
        self._results[job["idx"]] = res
        self._beat()
        if self.on_final:
            try:
                self.on_final(job["idx"], res)
            except Exception:
                pass
        self._notify()

    async def _leave(self, w: dict):
        """Worker ends: stop its heartbeat, give its slot back, settle
        the jobs nobody is left for."""
        if w["hb"] is not None:
            w["hb"].cancel()
        if w["state"].get("lost"):
            self.lost = True
        if w["slot_id"] and not w["released"]:
            w["released"] = True
            # shield: the release must go through even on a second stop
            await asyncio.shield(self.pipe._release_slot(w["slot_id"]))
        if not self._closed:
            for job in list(self._pending):
                if not self._others_for(job):
                    self._pending.remove(job)
                    last = job["last"]
                    if last:
                        self._final(job, last[0], last[1])
                    else:
                        self._final(job, self._nobody(), None)
        self._notify()

    async def close(self):
        """Stop everything: running jobs are withdrawn from ComfyUI (as
        with the stop button), waiting slot requests are cancelled, all
        slots are released. Safe to call more than once."""
        if self._closed:
            return
        self._closed = True
        for t in self._beats:  # progress reports that are still on their way
            t.cancel()
        tasks = self._tasks + self._extra
        if self._looking is not None:
            tasks = tasks + [self._looking]
        for t in tasks:
            t.cancel()
        for t in tasks:
            try:
                await t
            except asyncio.CancelledError as e:
                note = getattr(e, "comfy_note", None)
                if note and note not in self._aborts:
                    self._aborts.append(note)
            except Exception:
                pass
        for w in self.workers:  # workers that never got a task
            w["alive"] = False
            await self._leave(w)
        if self._aborts:
            self.abort_note = "; ".join(dict.fromkeys(self._aborts))
        self._notify()

    def share_text(self) -> str:
        """Who rendered how much, for the closing line: "5× RTX 5070 Ti,
        3× RTX 5060 Ti" - empty where Alpaka knows only one instance."""
        if not self.named:
            return ""
        shares: dict = {}  # an instance that came back has two workers
        for w in self.workers:
            if w["done"] and w["name"]:
                entry = shares.setdefault(w["key"], [w["name"], 0])
                entry[1] += w["done"]
        return ", ".join(f"{n}× {name}" for name, n in shares.values())


class Pipe:
    class Valves(BaseModel):
        comfy_url: str = Field(
            default="http://host.docker.internal:8189",
            description=(
                "Basis-URL der ComfyUI-Instanz, ohne abschließenden Schrägstrich. "
                "Mit Alpaka v5.5+ und mehreren Instanzen: die Instanz für Uploads "
                "und Auswahllisten; gerechnet wird dort, wo Alpaka den Slot zuteilt."
            ),
        )
        timeout_seconds: int = Field(
            default=900,
            description=(
                "Rechen-Deckel ab Auftragsübermittlung; bei Überschreitung "
                "wird der Auftrag bei ComfyUI zurückgezogen. 0 = kein Deckel "
                "(dann zählen nur Stopp-Knopf und die festen "
                "Transport-Timeouts)."
            ),
        )
        max_batch: int = Field(
            default=8, description="Obergrenze für --batch, schützt vor VRAM-Unfällen."
        )
        max_batch_audio: int = Field(
            default=4,
            description="Obergrenze für --batch bei Audio-Workflows (Songs pro Auftrag).",
        )
        max_images: int = Field(
            default=8,
            description=(
                "Höchstzahl angehängter Bilder pro Anfrage bei Workflows mit "
                "Bildeingang (je Bild ein Auftrag, gleicher Prompt). Mehr Bilder "
                "lehnt die Pipe komplett ab."
            ),
        )
        max_edit_jobs: int = Field(
            default=24,
            description=(
                "Edit-Serie (--editserie): Höchstzahl Aufträge pro Anfrage "
                "(Bilder × Editoren, --batch zählt nicht). Mehr lehnt die "
                "Pipe komplett ab."
            ),
        )
        retry_on_error: bool = Field(
            default=True,
            description=(
                "Bei einem Ausführungsfehler von ComfyUI den Auftrag genau einmal "
                "wiederholen. Hilft gegen sporadische Abbrüche im KSampler. Aus = "
                "Fehler sofort anzeigen."
            ),
        )
        store_images_as_files: bool = Field(
            default=True,
            description=(
                "Bilder in Open WebUIs Dateiablage speichern und nur verlinken, statt sie "
                "als Base64 in die Nachricht zu schreiben. Fällt bei Problemen automatisch "
                "auf Base64 zurück."
            ),
        )
        ollama_url: str = Field(
            default="http://host.docker.internal:11435",
            description=(
                "Basis-URL für die Prompt-Übersetzung und die Prompt-Liste der "
                "Bildserien: mit Alpaka die Proxy-URL (Standard, Port 11435), "
                "ohne Alpaka Ollama direkt (üblicherweise Port 11434)."
            ),
        )
        proxy_url: str = Field(
            default="http://host.docker.internal:11435",
            description=(
                "Basis-URL des Alpaka-Proxys (Slot- und Aufräum-Endpunkte), "
                "ohne abschließenden Schrägstrich."
            ),
        )
        use_alpaka_proxy: bool = Field(
            default=True,
            description=(
                "Vor jedem Bildauftrag einen GPU-Slot beim Alpaka-Proxy (v5.3+) "
                "ziehen, damit sich Bild- und Chat-Aufträge nicht um die GPU "
                "prügeln. Aus = Verhalten wie v0.12.4 (für Umgebungen ohne "
                "Alpaka). Ist Alpaka bei aktivem Schalter nicht erreichbar, "
                "gibt es eine klare Fehlermeldung statt stillem Direktbetrieb."
            ),
        )
        parallel_series: bool = Field(
            default=True,
            description=(
                "Serien (--serie/--los, --editserie, mehrere Eingabebilder) auf "
                "alle erreichbaren ComfyUI-Instanzen verteilen, die Alpaka "
                "(v5.5+) kennt. Aus = eine Serie belegt nur eine Instanz, "
                "die andere bleibt für weitere Bildaufträge frei."
            ),
        )
        instance_file_suffix: str = Field(
            default="",
            description=(
                "Namenszusatz der Ausgabedateien je ComfyUI-Instanz, wenn Alpaka "
                "mehrere kennt: Name=Zusatz, getrennt durch Komma oder "
                "Zeilenumbruch, z. B. RTX 5070 Ti=a, RTX 5060 Ti=b - aus "
                "ComfyUI_00012_.png wird ComfyUI_a_00012_.png. Ohne Eintrag gilt "
                "der Name der Instanz (ComfyUI_rtx-5070-ti_00012_.png). Nötig, "
                "weil Instanzen mit gemeinsamem Ausgabeordner sonst dieselbe "
                "Dateinummer ziehen und sich Dateien überschreiben. Erlaubt "
                "sind Buchstaben, Ziffern und Bindestrich; vor eine Ziffer am "
                "Anfang setzt die Pipe ein i. Derselbe Zusatz für zwei "
                "Instanzen gilt nicht - dort greift wieder der Name."
            ),
        )
        translate_model: str = Field(
            default="",
            description="Ollama-Modell für die Übersetzung. Leer = Übersetzung nicht verfügbar.",
        )
        translate_keep_alive: str = Field(
            default="5m",
            description="Wie lange das Übersetzungsmodell im VRAM bleibt. '0' lädt es sofort wieder aus.",
        )
        translate_system: str = Field(
            default=DEFAULT_TRANSLATE_SYSTEM,
            description="Systemanweisung für die Übersetzung.",
        )
        lora_triggers: str = Field(
            default="",
            description=(
                "Triggerwörter je LoRA, eine Zeile pro Eintrag im Format "
                "'teil_des_dateinamens | triggerwort'. Wird nach der Übersetzung angehängt, "
                "aber nur für LoRAs mit Stärke ungleich 0."
            ),
        )
        auto_ar_from_image: bool = Field(
            default=True,
            description=(
                "Bei Workflows mit Bildeingang das Seitenverhältnis automatisch aus dem "
                "angehängten Bild ableiten, wenn kein --ar angegeben ist. Aus = Funktion "
                "für alle Benutzer abgeschaltet."
            ),
        )
        # --- Image series (v0.14.0) ---
        series_model: str = Field(
            default="",
            description=(
                "Ollama-Modell, das bei --serie die Prompt-Liste schreibt. "
                "Leer = Serienmodus nicht verfügbar."
            ),
        )
        series_keep_alive: str = Field(
            default="0",
            description=(
                "Wie lange das Prompt-Modell nach der Liste im VRAM bleibt. "
                "'0' = sofort entladen (danach folgt ohnehin GPU-Arbeit)."
            ),
        )
        series_num_ctx: int = Field(
            default=0,
            description=(
                "Kontextgröße (num_ctx) der Prompt-Anfrage. 0 = Einstellung von "
                "Ollama bzw. des Modells."
            ),
        )
        series_system: str = Field(
            default=DEFAULT_SERIES_SYSTEM,
            description=(
                "Anweisung an das Prompt-Modell (Workflows ohne Bildeingang). Anzahl, "
                "Länge, Format-Verbot, feste Vorgaben und erlaubte Formate hängt die "
                "Pipe selbst an."
            ),
        )
        series_system_edit: str = Field(
            default=DEFAULT_SERIES_SYSTEM_EDIT,
            description=(
                "Anweisung an das Prompt-Modell bei Workflows mit Bildeingang und "
                "--bildart edit (Standard): kurze Änderungsanweisungen zum Foto."
            ),
        )
        series_system_control: str = Field(
            default=DEFAULT_SERIES_SYSTEM_CONTROL,
            description=(
                "Anweisung an das Prompt-Modell bei Workflows mit Bildeingang und "
                "--bildart control: das Motiv aus dem Foto beschreiben, Vorgabe umsetzen."
            ),
        )
        series_max: int = Field(
            default=20,
            description=(
                "Obergrenze für --serie N. Zählt Prompts, nicht Bilder "
                "(--batch gilt je Prompt)."
            ),
        )
        series_ar_options: str = Field(
            default="1:1, 4:3, 3:4, 3:2, 2:3, 16:9, 9:16",
            description=(
                "Formate, aus denen das Prompt-Modell bei Workflows ohne "
                "ResolutionSelector (nur Breite/Höhe) wählt; kommagetrennt."
            ),
        )
        series_total_hint: int = Field(
            default=600,
            description=(
                "Bildserien: ab dieser Gesamtlänge (Prompts × Wörter) bittet die Pipe "
                "das Prompt-Modell ausdrücklich, die einzelnen Prompts nicht zu "
                "kürzen. 0 = aus."
            ),
        )

    class UserValves(BaseModel):
        aspect_ratio: str = Field(
            default="",
            description="Standard-Seitenverhältnis, z.B. 16:9. Leer = wie im Workflow.",
        )
        megapixels: float = Field(
            default=0.0, description="Bildgröße in Megapixeln. 0 = wie im Workflow."
        )
        batch_size: int = Field(
            default=0, description="Bilder pro Anfrage. 0 = wie im Workflow."
        )
        steps: int = Field(
            default=0, description="Sampler-Schritte. 0 = wie im Workflow."
        )
        seed: int = Field(default=-1, description="Fester Seed. -1 = jedes Mal neu.")
        translate: bool = Field(
            default=False,
            description="Prompt vor dem Rendern ins Englische übersetzen lassen.",
        )
        show_prompt: bool = Field(
            default=False,
            description="Verwendete Einstellungen unter das Bild schreiben.",
        )
        auto_ar: bool = Field(
            default=True,
            description=(
                "Seitenverhältnis aus dem angehängten Bild übernehmen, wenn kein --ar "
                "angegeben ist (nur Workflows mit Bildeingang)."
            ),
        )
        series_words: int = Field(
            default=60,
            description=(
                "Bildserien: ungefähre Länge je Prompt in englischen Wörtern. "
                "0 = keine Vorgabe, höchstens 500. Einmalig per --words."
            ),
        )
        voice_commands: bool = Field(
            default=False,
            description=(
                "Gesprochene Befehle am Ende eines Diktats (Signalwort „Serie“) "
                "in Kürzel umsetzen."
            ),
        )
        show_original: bool = Field(
            default=True,
            description=(
                "Mehrere Eingabebilder und Serien mit Eingabebild: das Original "
                "vor jedem Ergebnis noch einmal zeigen (Verweis auf die schon "
                "hochgeladene Datei, keine neue Kopie)."
            ),
        )
        compare_slider: bool = Field(
            default=True,
            description=(
                "Mehrere Eingabebilder und Serien mit Eingabebild: unter der "
                "Antwort je Ergebnis einen Vorher/Nachher-Slider zeigen "
                "(verkleinerte Vorschau, im Chat gespeichert)."
            ),
        )
        slider_size: int = Field(
            default=1024,
            description="Slider: längste Seite der Vorschaubilder in Pixeln (256–2048).",
        )
        slider_columns: int = Field(
            default=2,
            description="Slider: Anzahl Spalten (1–4), nie mehr als Slider vorhanden sind.",
        )
        edit_series_models: str = Field(
            default="",
            description=(
                "Edit-Serie (--editserie): Editoren, durch die jedes Bild "
                "geschickt wird, kommagetrennt — eindeutige Teile von "
                "Workflow- oder eigenen Modellnamen (deren Systemprompt ist "
                "die Anweisung)."
            ),
        )
        compare_side_by_side: bool = Field(
            default=True,
            description=(
                "Mit show_original: Original und Ergebnis nebeneinander als "
                "Tabelle (je Ergebnisbild eine Zeile). Aus = untereinander."
            ),
        )

    def __init__(self):
        self.valves = self.Valves()
        self._cache: dict = {}

    # ------------------------------------------------------------------
    # Workflow directory
    # ------------------------------------------------------------------

    def _list_files(self) -> list[Path]:
        if not WORKFLOW_DIR.is_dir():
            return []
        return sorted(p for p in WORKFLOW_DIR.glob("*.json") if p.is_file())

    def pipes(self):
        files = self._list_files()
        if not files:
            return [
                {
                    "id": "no-workflows",
                    "name": f"ComfyUI (keine Workflows in {WORKFLOW_DIR})",
                }
            ]
        return [{"id": _slug(p.stem), "name": p.stem} for p in files]

    def _load(self, pipe_id: str) -> tuple[dict, str]:
        for path in self._list_files():
            if _slug(path.stem) == pipe_id:
                stat = path.stat().st_mtime
                cached = self._cache.get(pipe_id)
                if not cached or cached[0] != stat:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    if "nodes" in data and "links" in data:
                        raise ValueError(
                            f"'{path.name}' ist im UI-Format gespeichert. "
                            "In ComfyUI bitte über 'Workflow -> Export (API)' exportieren."
                        )
                    self._cache[pipe_id] = (stat, data)
                return json.loads(json.dumps(self._cache[pipe_id][1])), path.stem
        raise ValueError(f"Kein Workflow mit der Kennung '{pipe_id}' gefunden.")

    # ------------------------------------------------------------------
    # Finding nodes in the workflow
    # ------------------------------------------------------------------

    def _analyze(self, wf: dict) -> dict:
        h: dict = {"loras": [], "markers": {}, "internal": [], "internal_types": {}}

        # PIPE_INTERNAL first: such nodes must not register as outputs,
        # LoRA slots or markers below. A node that another node depends
        # on cannot be dropped - it stays, with a note for --help.
        for node_id in sorted(wf.keys(), key=_node_sort_key):
            title = (wf[node_id].get("_meta") or {}).get("title", "")
            if not title.startswith(TITLE_INTERNAL):
                continue
            dependants = [
                other_id
                for other_id, other in wf.items()
                if other_id != node_id
                and any(
                    isinstance(v, list) and v and str(v[0]) == str(node_id)
                    for v in other.get("inputs", {}).values()
                )
            ]
            if dependants:
                h.setdefault("marker_errors", []).append(
                    f"Knoten {node_id} ({wf[node_id].get('class_type', '?')}) ist als "
                    f"{TITLE_INTERNAL} markiert, aber Knoten "
                    f"{', '.join(dependants)} hängen davon ab — bleibt im Auftrag"
                )
            else:
                h["internal"].append(node_id)
                h["internal_types"][node_id] = wf[node_id].get("class_type", "?")

        for node_id in sorted(wf.keys(), key=_node_sort_key):
            if node_id in h["internal"]:
                continue
            node = wf[node_id]
            ctype = node.get("class_type", "")
            title = (node.get("_meta") or {}).get("title", "")
            inputs = node.get("inputs", {})

            if title == TITLE_PROMPT:
                h["prompt"] = (node_id, _text_field(inputs))
            elif title == TITLE_NEGATIVE:
                h["negative"] = (node_id, _text_field(inputs))
            elif title == TITLE_RESULT:
                h["prompt_result"] = node_id
            elif title == TITLE_IMAGE:
                h["image"] = (
                    node_id,
                    "image" if "image" in inputs else next(iter(inputs), "image"),
                )
            elif title.startswith(TITLE_LOCK):
                pass  # just a lock marker, no flag
            elif title.startswith(TITLE_PREFIX):
                # "PIPE_BOOST:ref_boost" addresses exactly that field,
                # "PIPE_REFINE" takes the first unconnected field of the node
                rest = title[len(TITLE_PREFIX) :].strip()
                name, _, wanted = rest.partition(":")
                name = name.strip().lower()
                wanted = wanted.strip()
                field = None
                if (
                    wanted
                    and not isinstance(inputs.get(wanted), list)
                    and wanted in inputs
                ):
                    field = wanted
                elif wanted:
                    field = (
                        None  # field does not exist: marker is dropped, note in --help
                    )
                    h.setdefault("marker_errors", []).append(
                        f"Knoten {node_id}: Feld '{wanted}' existiert nicht "
                        f"(vorhanden: {', '.join(k for k, v in inputs.items() if not isinstance(v, list)) or 'keine'})"
                    )
                elif "value" in inputs and not isinstance(inputs["value"], list):
                    field = "value"
                else:
                    for k, v in inputs.items():
                        if not isinstance(v, list):
                            field = k
                            break
                if name and field:
                    h["markers"][name] = (node_id, field)

            if ctype in SEED_FIELDS and "seed" not in h:
                field = SEED_FIELDS[ctype]
                if field in inputs:
                    h["seed"] = (node_id, field)
            if ctype in STEP_FIELDS and "steps" not in h:
                if STEP_FIELDS[ctype] in inputs:
                    h["steps"] = (node_id, STEP_FIELDS[ctype])
            if ctype in LATENT_TYPES and "latent" not in h:
                h["latent"] = node_id
            if (
                not isinstance(inputs.get("width"), list)
                and not isinstance(inputs.get("height"), list)
                and isinstance(inputs.get("width"), (int, float))
                and isinstance(inputs.get("height"), (int, float))
            ):
                # Width/height can have several consumers - e.g. the latent AND
                # ModelSamplingFlux, which derives its shift from them.
                h.setdefault("dimension_nodes", []).append(node_id)
            if ctype == "ResolutionSelector" and "resolution" not in h:
                h["resolution"] = node_id
            if ctype == "FluxGuidance" and "guidance" not in h:
                h["guidance"] = (node_id, "guidance")
            if ctype in CFG_FIELDS and "cfg" not in h:
                if CFG_FIELDS[ctype] in inputs:
                    h["cfg"] = (node_id, CFG_FIELDS[ctype])
            if ctype in LORA_TYPES:
                if title.startswith(TITLE_LOCK):
                    h.setdefault("locked_loras", []).append(node_id)
                else:
                    h["loras"].append(node_id)
            if ctype == "LoadImage" and "image" not in h:
                h["image"] = (node_id, "image")
            if ctype in IMAGE_OUTPUT_TYPES:
                h.setdefault("outputs", []).append(node_id)
            # v0.17.0: audio workflows
            if ctype in AUDIO_OUTPUT_TYPES:
                h.setdefault("audio_outputs", []).append(node_id)
            if ctype.startswith(AUDIO_ENCODER_PREFIX) and "audio_encoder" not in h:
                h["audio_encoder"] = node_id
            if ctype in AUDIO_LATENT_TYPES and "audio_latent" not in h:
                h["audio_latent"] = node_id

        # v0.17.0: a workflow with an audio output and no image output
        # takes the audio path; the encoder's tags field is the prompt
        h["audio"] = bool(h.get("audio_outputs")) and not h.get("outputs")
        enc = h.get("audio_encoder")
        if enc:
            enc_inputs = wf[enc].get("inputs", {})
            if "prompt" not in h and isinstance(enc_inputs.get("tags"), str):
                h["prompt"] = (enc, "tags")
            if isinstance(enc_inputs.get("lyrics"), str):
                h["lyrics"] = (enc, "lyrics")

        # v0.17.0: a seed field fed by another node (e.g. "Int (Seed)" that
        # drives the sampler AND the ACE encoder) is set at its source.
        # Writing a number into the sampler would cut the link and leave
        # the other consumers on the old value.
        if h.get("seed"):
            sid, sfield = h["seed"]
            link = wf[sid].get("inputs", {}).get(sfield)
            if isinstance(link, list) and link:
                src = str(link[0])
                src_inputs = wf.get(src, {}).get("inputs", {})
                for cand in SEED_SOURCE_FIELDS:
                    val = src_inputs.get(cand)
                    if isinstance(val, int) and not isinstance(val, bool):
                        h["seed"] = (src, cand)
                        break
        # A literal seed on the ACE encoder varies together with the sampler
        if enc:
            enc_seed = wf[enc].get("inputs", {}).get("seed")
            if isinstance(enc_seed, int) and not isinstance(enc_seed, bool):
                h["seed_extra"] = [(enc, "seed")]

        # Fallback: locate the positive prompt via the guider/sampler
        if "prompt" not in h:
            for node in wf.values():
                pos = node.get("inputs", {}).get("positive")
                if isinstance(pos, list) and pos:
                    target = wf.get(str(pos[0]), {})
                    if target.get("class_type") == "CLIPTextEncode" and isinstance(
                        target.get("inputs", {}).get("text"), str
                    ):
                        h["prompt"] = (str(pos[0]), "text")
                    break
        return h

    # ------------------------------------------------------------------
    # Flags from the chat
    # ------------------------------------------------------------------

    def _parse_flags(self, text: str) -> tuple[str, dict]:
        matches = list(FLAG_RE.finditer(text))
        if not matches:
            return text.strip(), {}
        prompt = text[: matches[0].start()].strip()
        flags: dict = {}
        for i, m in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            flags[m.group(1).lower()] = text[m.end() : end].strip()
        return prompt, flags

    def _aspect(self, value: str) -> Optional[float]:
        m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*[:x/]\s*(\d+(?:\.\d+)?)\s*$", value)
        if not m:
            return None
        w, hh = float(m.group(1)), float(m.group(2))
        return w / hh if hh else None

    async def _resolution_options(self, session, base: str) -> list[str]:
        try:
            async with session.get(f"{base}/object_info/ResolutionSelector") as r:
                info = await r.json()
            spec = info["ResolutionSelector"]["input"]["required"]["aspect_ratio"]
            return _combo_options(spec)
        except Exception:
            return []

    def _image_size(self, raw: bytes) -> Optional[tuple[int, int]]:
        """Pixel dimensions of an image file. Pillow first (present in Open
        WebUI), otherwise a minimal header parser for PNG, JPEG and WebP."""
        try:
            from PIL import Image as _Image
            import io as _io

            with _Image.open(_io.BytesIO(raw)) as im:
                w, hh = im.size
                # EXIF orientation 5-8 = rotated by 90 degrees: swap
                try:
                    if im.getexif().get(0x0112, 1) in (5, 6, 7, 8):
                        w, hh = hh, w
                except Exception:
                    pass
                return (int(w), int(hh)) if w and hh else None
        except Exception:
            pass
        try:
            if raw[:8] == b"\x89PNG\r\n\x1a\n" and raw[12:16] == b"IHDR":
                return int.from_bytes(raw[16:20], "big"), int.from_bytes(
                    raw[20:24], "big"
                )
            if raw[:2] == b"\xff\xd8":
                i = 2
                while i + 9 < len(raw):
                    if raw[i] != 0xFF:
                        i += 1
                        continue
                    marker = raw[i + 1]
                    if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                        i += 2
                        continue
                    length = int.from_bytes(raw[i + 2 : i + 4], "big")
                    if marker in (
                        0xC0,
                        0xC1,
                        0xC2,
                        0xC3,
                        0xC5,
                        0xC6,
                        0xC7,
                        0xC9,
                        0xCA,
                        0xCB,
                        0xCD,
                        0xCE,
                        0xCF,
                    ):
                        hh = int.from_bytes(raw[i + 5 : i + 7], "big")
                        w = int.from_bytes(raw[i + 7 : i + 9], "big")
                        return (w, hh) if w and hh else None
                    i += 2 + length
            if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
                chunk = raw[12:16]
                if chunk == b"VP8X":
                    w = 1 + int.from_bytes(raw[24:27], "little")
                    hh = 1 + int.from_bytes(raw[27:30], "little")
                    return w, hh
                if chunk == b"VP8L":
                    b = raw[21:25]
                    w = 1 + (b[0] | ((b[1] & 0x3F) << 8))
                    hh = 1 + ((b[1] >> 6) | (b[2] << 2) | ((b[3] & 0x0F) << 10))
                    return w, hh
                if chunk == b"VP8 ":
                    w = int.from_bytes(raw[26:28], "little") & 0x3FFF
                    hh = int.from_bytes(raw[28:30], "little") & 0x3FFF
                    return (w, hh) if w and hh else None
        except Exception:
            pass
        return None

    def _nearest_ratio_option(
        self, options: list[str], width: int, height: int
    ) -> Optional[str]:
        """The ResolutionSelector entry whose ratio is closest to
        width:height (compared on a log scale, so 2:1 and 1:2 are equally
        far from 1:1)."""
        target = math.log(width / height)
        best, best_d = None, None
        for opt in options:
            ratio = self._aspect(opt.split(" ")[0])
            if not ratio:
                continue
            d = abs(math.log(ratio) - target)
            if best_d is None or d < best_d:
                best, best_d = opt, d
        return best

    # ------------------------------------------------------------------
    # Setting values
    # ------------------------------------------------------------------

    def _coerce(self, text: str, current):
        raw = text.strip()
        low = raw.lower()
        if isinstance(current, bool):
            return low in ("1", "true", "on", "an", "ja", "yes", "y")
        if isinstance(current, int):
            try:
                return int(float(low.replace(",", ".")))
            except ValueError:
                return current
        if isinstance(current, float):
            try:
                return float(low.replace(",", "."))
            except ValueError:
                return current
        return raw

    async def _translate(
        self,
        session,
        text: str,
        slot_id: Optional[str] = None,
        notes: Optional[list] = None,
    ) -> tuple[Optional[str], Optional[str]]:
        """Returns (English text, error). notes (the list behind the info
        line) receives what happened on the way - a failed attempt that
        was repeated (v0.20.0)."""
        v = self.valves
        url = v.ollama_url.rstrip("/") + "/api/generate"
        base = {
            "model": v.translate_model,
            "stream": False,
            "keep_alive": v.translate_keep_alive,
            "options": {"temperature": 0.2},
        }
        if slot_id:
            # v0.13.0: mark the request as belonging to the slot holder -
            # Alpaka forwards it immediately despite the held slot and
            # strips the marker before Ollama sees it.
            base["x_owui_slot"] = slot_id
        # Anchor format: small models otherwise tend to echo the input back
        anchored = f"Text:\n{text}\n\nEnglish:"
        # Thinking stays off (saves a lot of time on reasoning models);
        # what happens when an attempt fails: see _LlmAttempts (v0.20.0).
        plan = _LlmAttempts("der Übersetzung", "das Übersetzungsmodell")
        for _ in range(6):  # the plan ends earlier, the bound is a safety net
            payload = plan.payload(base, anchored, v.translate_system)
            reason = None
            data: Any = None
            try:
                async with session.post(url, json=payload) as resp:
                    if resp.status != 200:
                        detail = _ollama_error(await resp.text())
                        reason = f"HTTP {resp.status} {detail}".strip()
                    else:
                        data = await resp.json()
            except Exception as e:
                reason = f"{type(e).__name__}: {e}".rstrip(": ")
            if reason is None and not isinstance(data, dict):
                reason = "Antwort ist kein JSON-Objekt"
            if reason is None and data.get("error"):
                reason = _ollama_error(data["error"])
            if reason is not None:
                if await plan.failed(reason):
                    continue
                break
            out = str(data.get("response") or "")
            out = re.sub(r"<think>.*?</think>", "", out, flags=re.S)
            out = out.strip().strip('"').strip()
            if out:
                if notes is not None:
                    notes.extend(plan.notes)
                return out, None
            if not plan.unusable("leere Antwort"):
                break
        return None, _short_reason(plan.last_err or "unbekannter Fehler")

    def _protect(self, text: str) -> tuple[str, list[str]]:
        """Keep text in double quotes out of the translation."""
        for ch in ("\u201c", "\u201d", "\u201e", "\u00ab", "\u00bb"):
            text = text.replace(ch, '"')
        kept: list[str] = []

        def swap(m):
            kept.append(m.group(1))
            return f"<<{len(kept) - 1}>>"

        return re.sub(r'"([^"]+)"', swap, text), kept

    def _restore(self, text: str, kept: list[str]) -> str:
        for i, original in enumerate(kept):
            token = f"<<{i}>>"
            if token in text:
                text = text.replace(token, f'"{original}"')
            else:
                # The placeholder does not always survive - then append at the end
                text = f'{text}, "{original}"'
        return re.sub(r"<<\d+>>", "", text).strip()

    def _triggers_for(self, wf: dict, h: dict) -> list[str]:
        mapping = []
        for line in self.valves.lora_triggers.splitlines():
            if "|" in line:
                frag, trig = line.split("|", 1)
                frag, trig = frag.strip().lower(), trig.strip()
                if frag and trig:
                    mapping.append((frag, trig))
        if not mapping:
            return []
        out: list[str] = []
        for nid in h["loras"]:
            inputs = wf[nid]["inputs"]
            if not inputs.get("strength_model"):
                continue
            name = str(inputs.get("lora_name", "")).lower()
            for frag, trig in mapping:
                if frag in name and trig not in out:
                    out.append(trig)
        return out

    async def _lora_options(self, session, base: str) -> list[str]:
        """Query the available LoRA files from ComfyUI."""
        found: list[str] = []
        for node_type in ("LoraLoader", "LoraLoaderModelOnly"):
            try:
                async with session.get(f"{base}/object_info/{node_type}") as resp:
                    info = await resp.json()
                spec = info[node_type]["input"]["required"]["lora_name"]
            except Exception:
                continue
            for entry in _combo_options(spec):
                if entry not in found:
                    found.append(entry)
        return sorted(found)

    def _parse_lora_value(self, value: str) -> tuple[Optional[str], Optional[float]]:
        """'0.4' -> (None, 0.4) | 'cat_v1' -> ('cat_v1', None) | 'cat_v1:0.8' -> both."""
        raw = value.strip()
        if not raw:
            return None, None
        name, sep, tail = raw.rpartition(":")
        if sep:
            try:
                return (name.strip() or None), float(tail.replace(",", "."))
            except ValueError:
                pass
        try:
            return None, float(raw.replace(",", "."))
        except ValueError:
            return raw, None

    def _extract_images(self, body: dict) -> list:
        """Collect attached images as (bytes, file name) from the last message."""
        messages = body.get("messages") or []
        if not messages:
            return []
        return self._images_from_message(messages[-1])

    def _images_from_message(self, message: dict) -> list:
        """Collect attached images as (bytes, file name) from one message.
        v0.14.0: split out of _extract_images so that --los can take the
        image of the earlier --serie message (Open WebUI resends images of
        older user messages as base64 data URLs)."""
        import base64 as _b64

        content = (message or {}).get("content", "")
        found = []
        raw_urls = []
        if isinstance(content, list):
            for part in content:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "image_url":
                    url = part.get("image_url")
                    url = url.get("url") if isinstance(url, dict) else url
                    if url:
                        raw_urls.append(url)
        # Ollama style: list of base64 strings next to the text
        for entry in (message or {}).get("images") or []:
            if isinstance(entry, str):
                raw_urls.append(entry)

        # Unique name part per job (timestamp + random):
        # The file used to be called owui_upload_1.png every time and was
        # uploaded with overwrite=true. LoadImage only reads the file when
        # the job is executed, though - so jobs waiting in the queue all
        # ended up with the most recently uploaded image.
        uniq = time.strftime("%Y%m%d_%H%M%S") + f"_{random.randrange(16**4):04x}"

        for i, url in enumerate(raw_urls, start=1):
            if url.startswith("data:"):
                header, _, payload = url.partition(",")
                mime = header[5:].split(";")[0] or "image/png"
            else:
                continue  # external URLs are deliberately not fetched
            ext = {"image/jpeg": "jpg", "image/webp": "webp"}.get(mime, "png")
            try:
                found.append((_b64.b64decode(payload), f"owui_upload_{uniq}_{i}.{ext}"))
            except Exception:
                continue
        return found

    async def _message_files(
        self, metadata: dict, message: Optional[dict], current: bool
    ) -> Optional[list]:
        """v0.17.1: the file list Open WebUI keeps for a user message.
        current=True: the message of this request (__metadata__
        ["user_message"]). Otherwise the message is looked up by its id in
        the chat history (--los with the image of the --serie message).
        None if nothing can be read."""
        if current:
            files = (metadata.get("user_message") or {}).get("files")
            return files if isinstance(files, list) else None
        message_id = (message or {}).get("id")
        chat_id = metadata.get("chat_id")
        if not message_id or not chat_id:
            return None
        try:
            from open_webui.models.chats import Chats

            func = getattr(Chats, "get_message_by_id_and_message_id", None)
            if func is None:
                return None
            found = func(chat_id, message_id)
            if inspect.isawaitable(found):
                found = await found
        except Exception:
            return None
        files = found.get("files") if isinstance(found, dict) else None
        return files if isinstance(files, list) else None

    @staticmethod
    def _image_file_urls(files: list) -> list:
        """v0.17.1: one address per image file, in list order - filtered
        like the frontend filters message.files when it builds the image
        parts (type "image" or an image content type). None where an
        entry has no usable file id (e.g. a data URL in a temporary
        chat)."""
        urls: list = []
        for f in files:
            if not isinstance(f, dict):
                continue
            ctype = str(
                f.get("content_type")
                or ((f.get("file") or {}).get("meta") or {}).get("content_type")
                or ""
            ).lower()
            if f.get("type") != "image" and not (
                ctype.startswith("image/") and "svg" not in ctype
            ):
                continue
            url = str(f.get("url") or "")
            m = re.match(r"^/api/v1/files/([^/?#]+)/content", url)
            fid = m.group(1) if m else ("" if url.startswith("data:") else f.get("id"))
            if isinstance(fid, str) and re.fullmatch(r"[A-Za-z0-9_-]+", fid):
                urls.append(f"/api/v1/files/{fid}/content")
            else:
                urls.append(None)
        return urls

    async def _originals(
        self,
        metadata: dict,
        images: list,
        user_id,
        user_valves,
        notes: list,
        message: Optional[dict] = None,
        current: bool = True,
    ) -> list:
        """v0.17.1: a markdown image per input image that shows the
        original again ("" where it cannot be shown). Links the file Open
        WebUI stored on upload; only if no id fits, the image is stored
        once here (the caller reuses the address for a whole series).
        Notes go to the hint/info line."""
        if not images or not getattr(user_valves, "show_original", True):
            return []
        files = await self._message_files(metadata or {}, message, current)
        urls = self._image_file_urls(files) if files is not None else []
        if len(urls) != len(images):
            urls = [None] * len(images)
        out: list[str] = []
        stored = 0
        missing = 0
        for (raw, fname), url in zip(images, urls):
            if not url and self.valves.store_images_as_files:
                url, _err = await self._store_image(raw, "original_" + fname, user_id)
                if url:
                    stored += 1
            if url:
                out.append(f"![Original]({url})")
            else:
                out.append("")
                missing += 1
        if stored:
            notes.append(
                f"Original {stored}× neu abgelegt (keine passende Datei-ID von Open WebUI)"
            )
        if missing:
            notes.append(
                "Original nicht angezeigt (keine Datei-ID, Ablegen nicht möglich)"
            )
        return out

    @staticmethod
    def _slider_image(raw: bytes, size: int):
        """v0.18.0: (data URL, width, height) of a JPEG preview whose
        longest side is at most size, EXIF orientation applied. None
        without Pillow or for an unreadable image."""
        try:
            import io as _io

            from PIL import Image as _Image
            from PIL import ImageOps as _ImageOps
        except Exception:
            return None
        try:
            with _Image.open(_io.BytesIO(raw)) as src:
                im = _ImageOps.exif_transpose(src)
                if im.mode in ("RGBA", "LA") or (
                    im.mode == "P" and "transparency" in im.info
                ):
                    rgba = im.convert("RGBA")
                    im = _Image.new("RGB", rgba.size, (255, 255, 255))
                    im.paste(rgba, mask=rgba.split()[-1])
                else:
                    im = im.convert("RGB")
                im.thumbnail((size, size))
                buf = _io.BytesIO()
                im.save(buf, "JPEG", quality=82, optimize=True)
                w, hh = im.size
            return (
                "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode(),
                w,
                hh,
            )
        except Exception:
            return None

    def _slider_settings(self, user_valves) -> int:
        """v0.18.0: preview size for the slider, 0 = no slider."""
        if not getattr(user_valves, "compare_slider", True):
            return 0
        try:
            size = int(getattr(user_valves, "slider_size", 1024) or 1024)
        except (TypeError, ValueError):
            size = 1024
        return max(256, min(2048, size))

    @staticmethod
    def _slider_columns(user_valves) -> int:
        """v0.18.1: columns of the slider grid, 1-4."""
        try:
            cols = int(getattr(user_valves, "slider_columns", 2) or 2)
        except (TypeError, ValueError):
            cols = 2
        return max(1, min(4, cols))

    async def _slider_add(
        self,
        state: dict,
        emitter,
        size: int,
        label: str,
        original_raw: Optional[bytes],
        results_raw: list,
    ):
        """v0.18.0: build one slider per result image and send the embed
        again (replace=true). v0.18.1: all sliders in one page with a
        grid of state["cols"] columns. state keeps the sliders, the
        preview of the current original and notes across calls."""
        if not size or not original_raw or not results_raw or emitter is None:
            return
        if state.get("orig_src") is not original_raw:
            state["orig_src"] = original_raw
            state["orig"] = await asyncio.to_thread(
                self._slider_image, original_raw, size
            )
        orig = state["orig"]
        if orig is None:
            state["note"] = "Slider: Original nicht lesbar oder Pillow fehlt"
            return
        n = len(results_raw)
        added = False
        for k, data in enumerate(results_raw, start=1):
            res = await asyncio.to_thread(self._slider_image, data, size)
            if res is None:
                state["note"] = "Slider: Ergebnisbild nicht lesbar oder Pillow fehlt"
                continue
            text = label + (f" · Ergebnis {k}/{n}" if n > 1 else "")
            state.setdefault("items", []).append(
                SLIDER_ITEM.replace("__LABEL__", html_escape(text))
                .replace("__W__", str(res[1]))
                .replace("__H__", str(res[2]))
                .replace("__ORIG__", orig[0])
                .replace("__RES__", res[0])
            )
            added = True
        if added:
            items = state["items"]
            cols = max(1, min(int(state.get("cols") or 2), len(items)))
            page = SLIDER_HTML.replace("__COLS__", str(cols)).replace(
                "__ITEMS__", "".join(items)
            )
            try:
                await emitter(
                    {
                        "type": "embeds",
                        "data": {"embeds": [page], "replace": True},
                    }
                )
            except Exception as e:
                state["note"] = f"Slider nicht gesendet ({type(e).__name__})"

    @staticmethod
    def _compare_block(original: str, blocks: list, side_by_side: bool) -> str:
        """v0.17.3: the result images of one job, with the original if
        there is one. Side by side: a table, one row per result image,
        the original repeated on the left. Stacked (valve off, or a
        block that does not fit into a table cell): "*Original*", the
        original, then the results."""
        if not original:
            return "\n\n".join(blocks)
        if side_by_side and blocks and all("\n" not in b for b in blocks):
            # v0.20.0: images start at the top of their cells (CELL_TOP)
            # and both columns are equally wide (CELL_SPACER)
            left = CELL_TOP + original + CELL_SPACER
            rows = "\n".join(f"| {left} | {CELL_TOP}{b}{CELL_SPACER} |" for b in blocks)
            return "| Original | Ergebnis |\n|---|---|\n" + rows
        return "*Original*\n\n" + original + "\n\n" + "\n\n".join(blocks)

    def _system_prompt(self, body: dict) -> tuple[str, bool, bool]:
        """Fetch the workspace model's system prompt from the messages.

        Assumption (Open WebUI default behaviour): the system prompt stored
        in the model is passed as a message with role 'system' at the start
        of the messages array. The first system message that still has
        content after cleaning is used.

        Two things Open WebUI itself puts into the system message are
        removed:
        - the <memory_context> block of the memory feature (wrapper tag)
        - the chat summary of Context Compaction, prefixed with
          "[CONVERSATION SUMMARY]": everything from the marker to the end
          of the message goes. It either REPLACES the model's system prompt
          (nothing is left, the next system message is tried) or is APPENDED
          to it (the real prompt before the marker survives).

        Returns: (system prompt without those parts, whether the memory
        block was present, whether a compaction summary was present).
        """
        had_memory = False
        had_summary = False
        for msg in body.get("messages") or []:
            if msg.get("role") != "system":
                continue
            content = msg.get("content", "")
            if isinstance(content, list):
                content = "\n".join(
                    p.get("text", "") for p in content if p.get("type") == "text"
                )
            content = str(content)
            if "<memory_context" in content:
                had_memory = True
            idx = content.lower().find(COMPACTION_MARKER.lower())
            if idx >= 0:
                had_summary = True
                content = content[:idx]
            cleaned = _strip_wrappers(content)
            if cleaned:
                return cleaned, had_memory, had_summary
        return "", had_memory, had_summary

    async def _upload_image(self, session, base: str, raw: bytes, filename: str):
        """Upload an image to ComfyUI. Returns: (reference, error text)."""
        import io as _io

        data = aiohttp.FormData()
        data.add_field(
            "image",
            _io.BytesIO(raw),
            filename=filename,
            content_type="application/octet-stream",
        )
        data.add_field("overwrite", "true")
        try:
            async with session.post(f"{base}/upload/image", data=data) as resp:
                if resp.status != 200:
                    return None, f"HTTP {resp.status}"
                info = await resp.json()
        except Exception as e:
            return None, str(e)
        name = info.get("name") or filename
        subfolder = info.get("subfolder") or ""
        return (f"{subfolder}/{name}" if subfolder else name), None

    async def _normalize(self, session, base: str, wf: dict, h: dict, values: dict):
        """Validate values against ComfyUI's option lists and bring them into
        their final form. Runs both when saving defaults AND when rendering, so
        there are no values that are accepted in one place and rejected in the
        other. Returns: (validated values, notes)."""
        out = dict(values)
        notes: list[str] = []

        # --- LoRA slots: name fragment -> full file name ---
        lora_options: Optional[list[str]] = None
        for i, nid in enumerate(h["loras"], start=1):
            key = f"lora{i}"
            if key not in out:
                continue
            fragment, strength = self._parse_lora_value(out[key])
            if fragment:
                if lora_options is None:
                    lora_options = await self._lora_options(session, base)
                if not lora_options:
                    notes.append(
                        f"--{key}: ComfyUI nicht erreichbar, '{fragment}' ungeprüft übernommen"
                    )
                else:
                    match, err = self._match_lora(fragment, lora_options)
                    if err:
                        notes.append(f"--{key}: {err} — Name nicht übernommen")
                        fragment = None
                    else:
                        fragment = match
            if fragment and strength is not None:
                out[key] = f"{fragment}:{strength}"
            elif fragment:
                out[key] = fragment
            elif strength is not None:
                out[key] = str(strength)
            else:
                out.pop(key)
                notes.append(f"--{key}: kein verwertbarer Wert")

        # --- Markers that point at a model file ---
        for marker_name, handle in h["markers"].items():
            if marker_name not in out:
                continue
            node_id, field = handle
            current = wf[node_id]["inputs"][field]
            if not (isinstance(current, str) and current.lower().endswith(MODEL_EXTS)):
                continue
            fragment = str(out[marker_name]).strip()
            if not fragment:
                out.pop(marker_name)
                continue
            options = await self._field_options(
                session, base, wf[node_id].get("class_type", ""), field
            )
            if not options:
                notes.append(
                    f"--{marker_name}: '{fragment}' ungeprüft übernommen "
                    "(keine Liste von ComfyUI)"
                )
                continue
            match, err = self._match_option(fragment, options, "Datei")
            if err:
                notes.append(f"--{marker_name}: {err} — nicht übernommen")
                out.pop(marker_name)
            else:
                out[marker_name] = match

        # --- Aspect ratio against the ResolutionSelector ---
        if "ar" in out and h.get("resolution"):
            wanted = str(out["ar"]).strip()
            if wanted:
                options = await self._resolution_options(session, base)
                if options:
                    match = next(
                        (
                            o
                            for o in options
                            if o == wanted or o.split(" ")[0] == wanted
                        ),
                        None,
                    )
                    if match:
                        out["ar"] = match
                    else:
                        notes.append(
                            f"--ar: Format {wanted} unbekannt — möglich wären: "
                            + ", ".join(o.split(" ")[0] for o in options)
                        )
                        out.pop("ar")
        elif "ar" in out and h.get("dimension_nodes"):
            # v0.16.2: workflows with literal width/height take a plain
            # ratio. An unreadable value used to fall back to the file's
            # format without a word. "16:9 (Panorama)" counts as 16:9.
            wanted = str(out["ar"]).strip()
            if wanted:
                first = wanted.split(" ")[0]
                if self._aspect(first):
                    out["ar"] = first
                else:
                    notes.append(
                        f"--ar: Format {wanted} nicht lesbar (erwartet z. B. 16:9 "
                        "oder 3x2) — Format aus dem Workflow bleibt"
                    )
                    out.pop("ar")

        # --- Audio values (v0.17.0): same check when saving and using ---
        if h.get("audio"):
            more = await self._normalize_audio(session, base, wf, h, out)
            notes += more

        # --- Series values (v0.14.1): same check when saving and using ---
        out, more = self._check_series_values(out)
        notes += more
        return out, notes

    async def _normalize_audio(self, session, base: str, wf: dict, h: dict, out: dict):
        """Check the audio flags in place (v0.17.0): choice fields against
        ComfyUI's lists, numbers against the node limits, --format against
        flac/mp3/opus. Invalid values are dropped with a note."""
        notes: list[str] = []
        enc = h.get("audio_encoder")
        ctype = wf[enc].get("class_type", "") if enc else ""
        for flag in AUDIO_COMBO_FLAGS:
            text = str(out.get(flag, "")).strip()
            if not text or not enc:
                continue
            options = (
                await self._field_options(
                    session, base, ctype, AUDIO_ENCODER_FIELDS[flag]
                )
                if session is not None
                else []
            )
            if not options:
                continue  # no list from ComfyUI: ComfyUI itself will check
            match, err = self._match_option(text, options, "Option")
            if err:
                notes.append(f"--{flag}: {err} — nicht übernommen")
                out.pop(flag)
            else:
                out[flag] = match
        for flag, (kind, low, high) in AUDIO_NUMERIC_FLAGS.items():
            text = str(out.get(flag, "")).strip()
            if not text:
                continue
            try:
                value = float(text.replace(",", "."))
                if kind is int:
                    value = int(round(value))
            except ValueError:
                value = None
            if value is None or not (low <= value <= high):
                notes.append(
                    f"--{flag} {text}: erlaubt sind Zahlen von {low} bis {high} "
                    "— nicht übernommen"
                )
                out.pop(flag)
            else:
                out[flag] = f"{value:g}" if isinstance(value, float) else str(value)
        text = str(out.get("format", "")).strip().lower()
        if text:
            if text in AUDIO_FORMATS:
                out["format"] = text
            else:
                notes.append(
                    f"--format {out['format']}: erlaubt sind "
                    + ", ".join(AUDIO_FORMATS)
                    + " — nicht übernommen"
                )
                out.pop("format")
        return notes

    @staticmethod
    def _check_series_values(values: dict):
        """--words must be a number from 0, --bildart edit or control, --seed
        a whole number (v0.16.2). Invalid values are dropped with a note. Part of the shared
        validation stage (saving defaults AND using them, see v0.6.0); also
        called directly by the series list phase. (v0.14.1)"""
        out = dict(values)
        notes: list[str] = []
        # v0.16.2: --seed must be a whole number (negative = random); a typo
        # like "12a" used to be dropped without a word
        if "seed" in out and str(out["seed"]).strip():
            text = str(out["seed"]).strip()
            if re.fullmatch(r"-?\d+", text):
                out["seed"] = text
            else:
                out.pop("seed")
                notes.append(
                    f"--seed {text}: keine ganze Zahl — nicht übernommen, "
                    "es gilt der Seed aus den Einstellungen"
                )
        if "words" in out and str(out["words"]).strip():
            text = str(out["words"]).strip()
            try:
                number = int(float(text.replace(",", ".")))
            except ValueError:
                number = -1
            if number < 0:
                out.pop("words")
                notes.append(f"--words {text}: keine Zahl ab 0 — nicht übernommen")
            else:
                out["words"] = str(number)
        if "bildart" in out and str(out["bildart"]).strip():
            text = str(out["bildart"]).strip()
            if text.lower() in BILDART_VALUES:
                out["bildart"] = text.lower()
            else:
                out.pop("bildart")
                notes.append(
                    f"--bildart {text}: unbekannt — erlaubt: "
                    + ", ".join(BILDART_VALUES)
                )
        return out, notes

    async def _normalize_standalone(self, wf: dict, h: dict, values: dict):
        """Like _normalize, but opens its own short connection."""
        base = (await self._comfy_overview())["base"]
        try:
            timeout = aiohttp.ClientTimeout(total=20)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                return await self._normalize(session, base, wf, h, values)
        except Exception as e:
            # v0.14.1: the series values need no ComfyUI - check them anyway
            checked, more = self._check_series_values(values)
            return checked, [
                f"ComfyUI nicht erreichbar ({e}) — ungeprüft gespeichert"
            ] + more

    def _merge_lora_value(self, old: str, new: str) -> str:
        """Merge name and strength separately: whatever the new value does not
        mention is kept from the old one."""
        old_name, old_strength = self._parse_lora_value(old or "")
        new_name, new_strength = self._parse_lora_value(new or "")
        name = new_name or old_name
        strength = new_strength if new_strength is not None else old_strength
        if name and strength is not None:
            return f"{name}:{strength}"
        if name:
            return name
        return str(strength) if strength is not None else ""

    def _match_option(self, fragment: str, options: list[str], was: str = "Datei"):
        """Map a fragment of a file name to exactly one entry of the option
        list. Returns: (match, error text)."""
        frag = fragment.lower()
        exact = [o for o in options if o.lower() == frag]
        if exact:
            return exact[0], None
        hits = [o for o in options if frag in o.lower()]
        if len(hits) == 1:
            return hits[0], None
        if not hits:
            return None, f"keine {was} passt auf '{fragment}'"
        shown = ", ".join(hits[:5])
        if len(hits) > 5:
            shown += f" … und {len(hits) - 5} weitere"
        return None, f"'{fragment}' passt auf mehrere ({len(hits)}): " + shown

    def _match_lora(self, fragment: str, options: list[str]):
        return self._match_option(fragment, options, "LoRA")

    async def _field_options(
        self, session, base: str, class_type: str, field: str
    ) -> list[str]:
        """Ask ComfyUI for the selectable values of an arbitrary node field."""
        try:
            async with session.get(f"{base}/object_info/{class_type}") as resp:
                info = await resp.json()
            spec = info[class_type]["input"]["required"][field]
        except Exception:
            return []
        return _combo_options(spec)

    async def _store_image(
        self, raw: bytes, filename: str, user_id: Optional[str]
    ) -> tuple[Optional[str], Optional[str]]:
        """Put an image into Open WebUI's file storage. Returns: (URL, error text)."""
        if not user_id:
            return None, "kein Benutzer bekannt"
        try:
            import io
            import uuid as _uuid

            from open_webui.models.files import FileForm, Files
            from open_webui.storage.provider import Storage
        except Exception as e:
            return None, f"interne Module nicht gefunden: {e}"
        try:
            file_id = str(_uuid.uuid4())
            safe = filename or "comfyui.png"
            _contents, path = Storage.upload_file(
                io.BytesIO(raw), f"{file_id}_{safe}", {}
            )
            await Files.insert_new_file(
                user_id,
                FileForm(
                    id=file_id,
                    filename=safe,
                    path=path,
                    meta={
                        "name": safe,
                        "content_type": _mime_for(safe),
                        "size": len(raw),
                    },
                ),
            )
            return f"/api/v1/files/{file_id}/content", None
        except Exception as e:
            return None, f"{type(e).__name__}: {e}"

    async def _set_chat_title(
        self, chat_id: Optional[str], title: str
    ) -> tuple[str, str]:
        """Set the chat title directly in Open WebUI's chat storage - but only
        if the chat has none yet (see EMPTY_TITLES).
        Returns: ("gesetzt", title) | ("behalten", existing title)
                 | ("fehler", reason)

        Assumptions (not verified against a running system): the module
        open_webui.models.chats provides a class Chats with get_chat_by_id
        and update_chat_title_by_id; older/other versions are covered via
        update_chat_by_id. Both sync and async variants are tolerated. If
        the existing title cannot be read, nothing is set when in doubt."""
        if not chat_id:
            return "fehler", "keine Chat-ID in den Metadaten"
        try:
            from open_webui.models.chats import Chats
        except Exception as e:
            return "fehler", f"interne Module nicht gefunden: {e}"

        async def _call(func, *args):
            result = func(*args)
            if inspect.isawaitable(result):
                result = await result
            return result

        missing = object()
        try:
            chat = await _call(Chats.get_chat_by_id, chat_id)
            if chat is None:
                return "fehler", "Chat nicht gefunden"
            existing = getattr(chat, "title", missing)
            if existing is missing and isinstance(chat, dict):
                existing = chat.get("title", missing)
            if existing is missing:
                return "fehler", "Titelfeld des Chats nicht gefunden - nichts geändert"
            existing = "" if existing is None else str(existing)
            if existing.strip().lower() not in EMPTY_TITLES:
                return "behalten", existing
            if hasattr(Chats, "update_chat_title_by_id"):
                await _call(Chats.update_chat_title_by_id, chat_id, title)
            else:
                # Fallback for versions without the direct title method
                data = dict(getattr(chat, "chat", None) or {})
                data["title"] = title
                await _call(Chats.update_chat_by_id, chat_id, data)
            return "gesetzt", title
        except Exception as e:
            return "fehler", f"{type(e).__name__}: {e}"

    def _defaults_key(self, user_id, pipe_id: str) -> str:
        return f"{user_id or 'anon'}::{pipe_id}"

    def _load_defaults(self, user_id, pipe_id: str) -> dict:
        data, _err = _read_json(DEFAULTS_FILE)
        entry = data.get(self._defaults_key(user_id, pipe_id), {})
        return dict(entry) if isinstance(entry, dict) else {}

    def _save_defaults(self, user_id, pipe_id: str, values: dict):
        """v0.17.0: locked and atomic (review point 6). Only this user's
        entry changes; parallel saves of other users are no longer lost.
        A broken file is kept as .defekt-<time> instead of being overwritten."""
        key = self._defaults_key(user_id, pipe_id)

        def change(data: dict):
            if values:
                data[key] = values
            else:
                data.pop(key, None)
            return True

        _update_json(DEFAULTS_FILE, change, keep_broken=False)

    def _listers(self, h: dict, wf: dict) -> dict:
        """Build a listing flag for every flag that has an option list:
        --vae -> --vaes. Returns: name -> ("kind", payload)."""
        out: dict = {"loras": ("loras", None)}
        # Not via _known_flags, because that already contains the listing flags
        taken = {
            "help",
            "no",
            "seed",
            "steps",
            "cfg",
            "guidance",
            "batch",
            "ar",
            "mp",
            "translate",
            "triggers",
            "loras",
            "reset",
            "anleitung",
            "arauto",
            # v0.14.0: image series - reserved, so that e.g. a PIPE_WORD
            # marker does not produce a colliding --words lister
            "serie",
            "nowait",
            "los",
            "words",
            "bildart",  # v0.14.1
        }
        taken |= {f"lora{i}" for i in range(1, len(h["loras"]) + 1)}
        taken |= set(h["markers"])
        for marker_name, handle in h["markers"].items():
            lister = marker_name + "s"
            if lister in taken or lister in out:
                continue  # name collision: no listing flag
            node_id, field = handle
            out[lister] = (
                "field",
                (wf[node_id].get("class_type", ""), field, marker_name),
            )
        if h.get("resolution") and "ars" not in taken:
            out["ars"] = ("resolution", None)
        return out

    def _known_flags(self, h: dict) -> set:
        if h.get("audio"):
            # v0.17.0: audio workflows have their own set; image flags such
            # as --ar or --no are reported as unknown there
            known = {
                "help",
                "seed",
                "steps",
                "cfg",
                "batch",
                "reset",
                "start",
                "format",
                "qualität",
                "kill-ollama-tasks",
                "unload-ollama",
                "unload-comfy",
                "handover",
                "handover-comfy",
                "handover-ollama",
            }
            known |= set(AUDIO_ENCODER_FIELDS)
            known |= STYLE_COMMAND_FLAGS
            known |= set(h["markers"])
            known |= {m + "s" for m in h["markers"]}
            return known
        known = {
            "help",
            "no",
            "seed",
            "steps",
            "cfg",
            "guidance",
            "batch",
            "ar",
            "mp",
            "translate",
            "triggers",
            "loras",
            "reset",
            "arauto",
            "kill-ollama-tasks",  # v0.13.0: admin clean-up
            "unload-ollama",  # v0.13.0: admin clean-up
            "unload-comfy",  # v0.13.1: admin clean-up
            "handover",  # v0.13.2: clean handover
            "handover-comfy",  # v0.13.2: clean handover
            "handover-ollama",  # v0.13.2: clean handover
            "serie",  # v0.14.0: image series
            "nowait",  # v0.14.0: image series
            "los",  # v0.14.0: image series
            "words",  # v0.14.0: image series (prompt length)
            "bildart",  # v0.14.1: image series (edit/control)
            "editserie",  # v0.19.0: edit series
        }
        known |= {f"lora{i}" for i in range(1, len(h["loras"]) + 1)}
        known |= set(h["markers"])
        known |= {m + "s" for m in h["markers"]}
        known |= {"loras", "ars"}
        return known

    # ------------------------------------------------------------------
    # GPU slot at the Alpaka proxy (v0.13.0)
    # ------------------------------------------------------------------

    def _proxy_base(self) -> str:
        return self.valves.proxy_url.rstrip("/")

    async def _proxy_post(self, path: str, payload: dict, timeout_s: float = 10):
        """One short POST to Alpaka over its own connection. Returns
        (data|None, err|None); on an HTTP error the parsed body is still
        returned when possible (unload sends details that way). Never
        raises."""
        try:
            timeout = aiohttp.ClientTimeout(total=timeout_s)
            async with aiohttp.ClientSession(timeout=timeout) as s:
                async with s.post(self._proxy_base() + path, json=payload) as resp:
                    data = None
                    try:
                        data = await resp.json()
                    except Exception:
                        pass
                    if resp.status != 200:
                        return data, f"HTTP {resp.status}"
                    return data if data is not None else {}, None
        except Exception as e:
            return None, f"{type(e).__name__}: {e}"

    async def _proxy_get(self, path: str, timeout_s: float = 10):
        """One short GET to Alpaka. Returns (data|None, err|None);
        never raises. (v0.13.2)"""
        try:
            timeout = aiohttp.ClientTimeout(total=timeout_s)
            async with aiohttp.ClientSession(timeout=timeout) as s:
                async with s.get(self._proxy_base() + path) as resp:
                    data = None
                    try:
                        data = await resp.json()
                    except Exception:
                        pass
                    if resp.status != 200:
                        return data, f"HTTP {resp.status}"
                    return data if data is not None else {}, None
        except Exception as e:
            return None, f"{type(e).__name__}: {e}"

    async def _slot_position(self, tag: str):
        """Own position among Alpaka's waiting entries (or None) and,
        v0.20.0, a hint if the cards are held by an image series:
        (position, " hinter einer Bildserie (noch 4 von 10 Bildern)")."""
        try:
            timeout = aiohttp.ClientTimeout(total=5)
            async with aiohttp.ClientSession(timeout=timeout) as s:
                async with s.get(self._proxy_base() + "/proxy/status") as resp:
                    st = await resp.json()
        except Exception:
            return None, ""
        position = None
        for entry in st.get("queue") or []:
            if entry.get("kind") == "image" and entry.get("tag") == tag:
                position = entry.get("position")
                break
        try:
            hint = self._alpaka_series_hint(st, tag)
        except Exception:
            hint = ""  # display only
        return position, hint

    @staticmethod
    def _alpaka_series_hint(st: dict, own_tag: str = "") -> str:
        """v0.20.0: what a waiting image job is waiting behind, if that
        is an image series - a series keeps its slots until its last
        image. Empty if a single image job holds one of the cards (that
        one may be free much sooner) or if the series is the own one."""
        slots = st.get("slots")
        if not isinstance(slots, list) or not slots:
            return ""
        if any(isinstance(sl, dict) and sl.get("tag") == own_tag for sl in slots):
            return ""
        run_img, run_series, _wi, _ws = Pipe._alpaka_image_units(st, [])
        if run_img or not run_series:
            return ""
        if len(run_series) > 1:
            return f" hinter {len(run_series)} Bildserien"
        left, total = run_series[0]
        if left is not None and left > 0:
            return f" hinter einer Bildserie (noch {left} von {total} Bildern)"
        return " hinter einer Bildserie"

    async def _acquire_slot(
        self,
        emitter,
        name: str,
        tag: str,
        status_label: Optional[str] = None,
        quiet: bool = False,
        jobs: Optional[tuple] = None,
    ):
        """Blocking acquire with position display. Returns (slot, err).
        A user abort cancels the request - Alpaka's socket peek then
        removes the waiting entry by itself. Waiting is deliberately NOT
        bounded by timeout_seconds (slot specification).
        name is the slot label at Alpaka; status_label (v0.14.0) replaces it
        in the status line, e.g. "Serie" for a series slot.

        v0.20.0: slot is a dict - "id" (slot_id), "base" (address of the
        ComfyUI instance Alpaka v5.5+ assigned, "" with older proxies or
        without configured instances: the caller then uses comfy_url) and
        "name" (label of that instance). The request opts in with
        "multi": true; older proxies ignore the field. quiet: no status
        line while waiting (further slots of a series). jobs: (total,
        done) of a series - Alpaka v5.6+ shows them to whoever waits
        behind it, older proxies ignore the fields."""
        shown = status_label or name
        body = {"label": name, "tag": tag, "multi": True}
        if jobs:
            body["jobs_total"], body["jobs_done"] = int(jobs[0]), int(jobs[1])
        timeout = aiohttp.ClientTimeout(total=None)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as s:
                post = asyncio.ensure_future(
                    s.post(
                        self._proxy_base() + "/proxy/acquire",
                        json=body,
                    )
                )
                try:
                    while True:
                        done, _ = await asyncio.wait(
                            {post}, timeout=None if quiet else 1.5
                        )
                        if post in done:
                            break
                        pos, behind = await self._slot_position(tag)
                        if pos:
                            await self._emit(
                                emitter,
                                f"{shown}: wartet auf freie GPU{behind} — "
                                f"Position {pos} in der Warteschlange ...",
                            )
                        else:
                            await self._emit(
                                emitter, f"{shown}: wartet auf freie GPU{behind} ..."
                            )
                    resp = post.result()
                except asyncio.CancelledError:
                    if post.done() and not post.cancelled() and not post.exception():
                        # granted in the very moment of the abort: give
                        # the slot back instead of letting its lease run out
                        try:
                            data = await asyncio.shield(post.result().json())
                            if data.get("slot_id"):
                                await asyncio.shield(
                                    self._release_slot(data["slot_id"])
                                )
                        except BaseException:
                            pass
                    post.cancel()
                    raise
                async with resp:
                    if resp.status == 503:
                        # v0.20.0: Alpaka v5.5 probed every instance, none answered
                        names: list = []
                        try:
                            info = await resp.json()
                            names = [
                                str(i.get("name") or i.get("url") or "?")
                                for i in (info.get("instances") or [])
                            ]
                        except Exception:
                            pass
                        return None, SLOT_ERR_NO_INSTANCE + (
                            ": " + ", ".join(names) if names else ""
                        )
                    if resp.status != 200:
                        return None, f"HTTP {resp.status}"
                    data = await resp.json()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            return None, f"{type(e).__name__}: {e}"
        slot_id = data.get("slot_id")
        if not slot_id:
            return None, "Antwort ohne slot_id"
        return {
            "id": slot_id,
            "base": str(data.get("comfy_url") or "").rstrip("/"),
            "name": str(data.get("instance") or ""),
        }, None

    async def _comfy_overview(self) -> dict:
        """v0.20.0: what Alpaka (v5.5+) knows about the ComfyUI instances.
        GET /proxy/comfy makes it probe all of them at that moment.
        Returns a dict:
          base      address for everything BEFORE the slot (uploads,
                    option lists): the comfy_url valve - unless that
                    instance is down while another one answers
          count     configured instances (0: unknown or none)
          online    how many of them answered
          instances Alpaka's list (name, url, online, busy ...)
          note      set when base is not the valve instance
        Without Alpaka, with an older Alpaka or without instances there
        everything stays with the valve. Never raises."""
        valve = self.valves.comfy_url.rstrip("/")
        out = {"base": valve, "count": 0, "online": 0, "instances": [], "note": ""}
        if not self.valves.use_alpaka_proxy:
            return out
        data, err = await self._proxy_get("/proxy/comfy", timeout_s=12)
        insts = (data or {}).get("instances") if not err else None
        if not isinstance(insts, list) or not insts:
            return out
        insts = [i for i in insts if isinstance(i, dict) and i.get("url")]
        online = [i for i in insts if i.get("online")]
        out.update(count=len(insts), online=len(online), instances=insts)

        def same(url) -> bool:
            return str(url or "").rstrip("/").lower() == valve.lower()

        mine = next((i for i in insts if same(i.get("url"))), None)
        if mine is not None and not mine.get("online") and online:
            out["base"] = str(online[0]["url"]).rstrip("/")
            out["note"] = (
                f"{mine.get('name') or 'Die ComfyUI-Instanz aus comfy_url'} nicht "
                f"erreichbar – Vorbereitung über {online[0].get('name') or out['base']}"
            )
        return out

    async def _heartbeat_loop(
        self, slot_id: str, state: dict, progress: Optional[Callable] = None
    ):
        """Background task from grant to release: one heartbeat every
        10 s. An 'unknown' answer means the lease expired (e.g. Alpaka
        restart) - noted in state, the job itself continues, no
        re-acquire (slot specification).
        v0.20.0: progress() -> (total, done) of a series rides along
        (Alpaka v5.6+ shows it in its status)."""
        while True:
            await asyncio.sleep(10)
            payload: dict = {"slot_id": slot_id}
            if progress:
                payload["jobs_total"], payload["jobs_done"] = progress()
            data, err = await self._proxy_post(
                "/proxy/heartbeat", payload, timeout_s=8
            )
            if err or not isinstance(data, dict):
                continue  # transient - the next round tries again
            if not data.get("ok"):
                state["lost"] = True
                return

    async def _release_slot(self, slot_id: str):
        """Give the slot back; idempotent on the proxy side, never raises."""
        await self._proxy_post("/proxy/release", {"slot_id": slot_id})

    async def _comfy_free(self) -> list:
        """POST ComfyUI's native /free: unload model weights and clear the
        execution cache, so the VRAM really goes back to the driver.
        (v0.13.1)

        v0.20.0: goes to EVERY instance Alpaka (v5.5+) knows, plus the
        one from the comfy_url valve if it is not among them. Returns a
        list of (label, ok, err); err "offline" = Alpaka found the
        instance not running, nothing was sent. Never raises."""
        valve = self.valves.comfy_url.rstrip("/")
        targets: list = []  # (label, url, online)
        data, err = await self._proxy_get("/proxy/comfy", timeout_s=12)
        insts = (data or {}).get("instances") if not err else None
        for inst in insts if isinstance(insts, list) else []:
            if isinstance(inst, dict) and inst.get("url"):
                url = str(inst["url"]).rstrip("/")
                targets.append((str(inst.get("name") or url), url, inst.get("online")))
        if not any(url.lower() == valve.lower() for _, url, _ in targets):
            targets.append((valve if targets else "", valve, True))

        async def one(label: str, url: str, online):
            if online is False:
                return label, False, "offline"
            try:
                timeout = aiohttp.ClientTimeout(total=30)
                async with aiohttp.ClientSession(timeout=timeout) as s:
                    async with s.post(
                        url + "/free",
                        json={"unload_models": True, "free_memory": True},
                    ) as resp:
                        if resp.status != 200:
                            return label, False, f"HTTP {resp.status}"
                        return label, True, None
            except Exception as e:
                return label, False, f"{type(e).__name__}: {e}"

        return list(await asyncio.gather(*(one(*t) for t in targets)))

    async def _queue_position(
        self, session, base: str, prompt_id: str
    ) -> Optional[int]:
        """0/None = running or unknown, n > 0 = waiting at position n."""
        try:
            async with session.get(f"{base}/queue") as resp:
                data = await resp.json()
        except Exception:
            return None
        for entry in data.get("queue_running", []) or []:
            if len(entry) > 1 and entry[1] == prompt_id:
                return 0
        for i, entry in enumerate(data.get("queue_pending", []) or [], start=1):
            if len(entry) > 1 and entry[1] == prompt_id:
                return i
        return None

    async def _abort_job(self, base: str, prompt_id: str) -> str:
        """Withdraw our own job from ComfyUI - after a stop in Open WebUI and,
        since v0.13.3, after the compute cap or a broken connection while
        waiting for the result (so the GPU slot is not released while
        ComfyUI keeps rendering). Runs over its own short connection because
        the main session is being torn down or broken. Returns: a short text
        for the status line or message - no exception ever escapes from here.

        Assumption (documented ComfyUI behaviour, not verified against a
        running system): POST /queue {"delete": [id]} removes pending jobs,
        POST /interrupt aborts the one currently running."""
        try:
            timeout = aiohttp.ClientTimeout(total=5)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(f"{base}/queue") as resp:
                    data = await resp.json()
                running = [
                    e[1] for e in (data.get("queue_running") or []) if len(e) > 1
                ]
                pending = [
                    e[1] for e in (data.get("queue_pending") or []) if len(e) > 1
                ]
                if prompt_id in pending:
                    async with session.post(
                        f"{base}/queue", json={"delete": [prompt_id]}
                    ) as resp:
                        if resp.status != 200:
                            return (
                                "Löschen aus der ComfyUI-Warteschlange fehlgeschlagen "
                                f"(HTTP {resp.status})"
                            )
                    return "ComfyUI-Auftrag aus der Warteschlange gelöscht"
                if prompt_id in running:
                    # Only then: /interrupt hits the running job, whoever it belongs to
                    async with session.post(f"{base}/interrupt") as resp:
                        if resp.status != 200:
                            return f"Unterbrechen bei ComfyUI fehlgeschlagen (HTTP {resp.status})"
                    return "laufender ComfyUI-Auftrag unterbrochen"
                return "ComfyUI-Auftrag war schon fertig"
        except Exception as e:
            return f"Aufräumen bei ComfyUI fehlgeschlagen ({type(e).__name__}: {e})"

    @staticmethod
    def _abort_suffix(note: str) -> str:
        """Turn an _abort_job result into a closing paragraph for the chat
        message; a failed clean-up says that ComfyUI may still be rendering.
        (v0.13.3)"""
        if not note:
            return ""
        text = note[:1].upper() + note[1:]
        if "fehlgeschlagen" in note:
            text += " — der Auftrag läuft bei ComfyUI womöglich weiter"
        return f"\n\n{text}."

    @staticmethod
    async def _submit_job(session, base: str, wf: dict):
        """POST /prompt. Returns (HTTP status, parsed answer or None,
        error text). Split out in v0.20.0 so that the submission can run
        shielded (see _render_job)."""
        async with session.post(f"{base}/prompt", json={"prompt": wf}) as resp:
            if resp.status != 200:
                return resp.status, None, await resp.text()
            return 200, await resp.json(), ""

    async def _withdraw_open_job(self, base: str, prompt_id: Optional[str]) -> str:
        """For the connection-error paths: withdraw a job that was accepted
        but whose result never arrived; returns the closing paragraph or ""
        if there is no such job. (v0.13.3)"""
        if not prompt_id:
            return ""
        note = await asyncio.shield(self._abort_job(base, prompt_id))
        return self._abort_suffix(note)

    def _set(self, wf: dict, handle, value):
        if not handle:
            return False
        node_id, field = handle
        wf[node_id]["inputs"][field] = value
        return True

    def _manual(self, is_admin: bool = False) -> str:
        text = """# Bildgenerierung -- vollständige Anleitung

**Grundprinzip:** Prompt eintippen (Deutsch ist ok), Kürzel dahinter.
Der Text kommt immer zuerst, die Kürzel danach. `--` und der lange
Gedankenstrich funktionieren beide.

`Eine Katze auf einer Wiese --ar 1:1 --batch 2 --seed 42`

## Kürzel

| Kürzel | Wirkung |
|---|---|
| `--ar 16:9` | Seitenverhältnis |
| `--mp 1.5` | Bildgröße in Megapixeln |
| `--batch 2` | Anzahl Bilder pro Anfrage |
| `--steps 25` | Sampler-Schritte |
| `--seed 42` | Fester Seed -- gleiches Bild reproduzierbar |
| `--no blurry, fog` | Negativ-Prompt (nur wirksam bei cfg > 1) |
| `--cfg 2` | CFG-Wert -- bei Turbo-Modellen auf 1 lassen! |
| `--guidance 2.5` | FluxGuidance (nur Flux) |
| `--translate 0/1` | Übersetzung für diese Nachricht aus/an |
| `--arauto 0/1` | Format aus dem angehängten Bild ableiten aus/an (nur Workflows mit Bildeingang) |
| `--triggers 0/1` | Automatische Triggerwörter aus/an |

Dazu je Workflow eigene Kürzel aus `PIPE_*`-Knoten (z.B. `--refine`,
`--enablelora`, `--trigger`) -- welche es gibt, zeigt `--help`.

## LoRAs

- `--lora1 0.4` -- Stärke setzen
- `--lora1 cat_v1` -- Datei tauschen (Namensfragment reicht)
- `--lora1 cat_v1:0.8` -- beides zugleich
- `--loras` -- alle verfügbaren Dateien, `--loras F_` filtert
- Kürzel + `s` zeigt die Auswahl (`--vaes`, `--models`), Kürzel ohne Wert
  setzt es zurück

Die Slot-Nummern stehen in `--help`.

## Dauerhafte Vorgaben

Eine Nachricht **nur aus Kürzeln** speichert sie als Vorgaben --
pro Benutzer und Workflow, in allen Chats gültig:

`--lora1 0.3 --refine 0 --ar 3:2`

Danach reicht der nackte Prompt. Ein Kürzel in einer normalen
Nachricht übersteuert die Vorgabe einmalig. `--reset` löscht alle
Vorgaben des Workflows.

**Rangfolge:** Nachricht > Vorgaben > Chat-Steuerung > Workflow-Datei.

## Mehrere Fotos auf einmal

Bei Workflows mit Bildeingang dürfen an einer Nachricht mehrere Fotos
hängen (wie viele, legt die Admin-Valve `max_images` fest, Standard 8).
Jedes Foto wird mit
demselben Prompt und denselben Kürzeln bearbeitet; die Ergebnisse
erscheinen in der Reihenfolge der Fotos, jedes sobald es fertig ist.

- **Format:** ohne `--ar` bekommt jedes Ergebnis das Format seines Fotos.
- **Seed:** ein fester Seed gilt für alle Fotos, sonst bekommt jedes
  einen neuen.
- Schlägt ein Foto fehl, geht es mit dem nächsten weiter; nach drei
  Fehlschlägen in Folge ist Schluss. Der Stopp-Knopf beendet alles,
  fertige Bilder bleiben stehen.
- Sind mehr Fotos angehängt als erlaubt, rendert die Pipe gar nichts.
- Bildserien (`--serie`, `--los`) nehmen genau ein Foto.

## Edit-Serie: Fotos durch mehrere Editoren

`--editserie` schickt die angehängten Fotos (eins oder mehrere) durch
die Editoren aus der Chat-Steuerung, Feld `edit_series_models`,
kommagetrennt, z. B. `Katze_zu_Shadow, Katze_zu_Poncho`. Ein Editor ist
ein Workflow oder ein eigenes Arbeitsbereichsmodell darauf (dessen
Systemprompt ist die Anweisung); ein eindeutiger Teil des Namens
genügt, ein exakter Name gewinnt. An welches Modell die Nachricht
geht, ist egal.

- Reihenfolge: Foto 1 durch alle Editoren, dann Foto 2 usw.; je Foto
  eine Tabelle Editor | Original | Ergebnis.
- Getippter Text wird an jeden Systemprompt angehängt und nur er wird
  übersetzt. Kürzel gelten für alle Editoren, gespeicherte Vorgaben je
  Workflow des Editors.
- Unbekannte oder mehrdeutige Einträge: es startet nichts. Ein
  Editor, der zweimal scheitert, wird für die übrigen Fotos
  übersprungen; nach drei Fehlschlägen in Folge ist Schluss.
- Höchstens `max_edit_jobs` Aufträge (Fotos × Editoren, Admin-Valve,
  Standard 24).

## Bildserien

Ein Sprachmodell schreibt aus einer Vorgabe mehrere englische
Bildprompts, danach werden sie der Reihe nach gerendert.

1. `Katze in vier Jahreszeiten, Fotostil --serie 10` -- erzeugt 10
   Prompts und zeigt sie als nummerierte Liste (ohne Zahl: 10).
2. Liste prüfen, bei Bedarf über die Bearbeiten-Funktion der Antwort
   ändern -- es gilt der bearbeitete Stand. Eine Zeile je Prompt.
3. `--los` rendert alle, `--los 1,3,7` nur die genannten Nummern.

| Kürzel | Wirkung |
|---|---|
| `--serie 5 --nowait` | Liste erzeugen und sofort rendern (`--serie 5 --los` wirkt genauso) |
| `--words 200` | ungefähre Länge je Prompt in englischen Wörtern (0 = keine Vorgabe, höchstens 500) |
| `--bildart edit` / `--bildart control` | nur Workflows mit Bildeingang: Änderungsanweisungen (Standard) bzw. Motivbeschreibung für Struktur-Workflows wie Depth -- am besten einmal pro Workflow als Vorgabe speichern |

- **Format:** `--ar` gilt für alle Bilder. Ohne `--ar` gilt das Format
  des angehängten Bildes, dann `aspect_ratio` aus der Chat-Steuerung --
  sonst wählt das Sprachmodell je Prompt eins (steht in der Liste in
  eckigen Klammern und lässt sich dort ändern).
- **Alle anderen Kürzel** (`--lora1`, `--seed`, `--batch` ...) gelten
  unverändert für jedes Bild. Kürzel an `--los` übersteuern die an
  `--serie`. Ein Bild an `--los` ersetzt das Bild der `--serie`-Nachricht.
- **Seed:** ein fester Seed gilt für alle Bilder der Serie, sonst bekommt
  jedes Bild einen neuen.
- **Übersetzung** entfällt -- das Sprachmodell schreibt gleich englisch.
- **Workflows mit Bildeingang:** das Foto gehört an die `--serie`-Nachricht
  (sonst bricht die Pipe gleich ab) und geht verkleinert an das
  Sprachmodell, das dafür Bilder verarbeiten können muss. `--los` nimmt
  dasselbe Foto, ein neues Foto an `--los` ersetzt es.
- Schlägt ein Bild fehl, geht es mit dem nächsten weiter; nach drei
  Fehlschlägen in Folge bricht die Serie ab. Der Stopp-Knopf beendet die
  Serie, fertige Bilder bleiben stehen.
- Die Grafikkarte bleibt für die ganze Serie belegt -- Chats warten so
  lange. Während die Liste nur angezeigt wird, ist nichts belegt.

### Sprachbefehle beim Diktat

Mit `voice_commands` in der Chat-Steuerung (Standard aus) setzt die
Pipe gesprochene Befehle am Ende eines Diktats in Kürzel um. Sie stehen
hinter dem Signalwort „Serie“:

| gesprochen | wird zu |
|---|---|
| „Serie zehn“, „zehn Bilder“, „10 Prompts“, „5 Stück“ | `--serie 10` usw. |
| „130 Worte“, „mit je 150 Wörtern“ | `--words 130` usw. |
| „Querformat“ / „Hochformat“ / „quadratisch“ | `--ar 16:9` / `--ar 9:16` / `--ar 1:1` |
| „sofort starten“, „sofort“ | `--nowait` |
| „Serie los“, „Serie los 1, 3 und 5“ | `--los`, `--los 1,3,5` |

- Beispiel: „Eine Katze läuft über eine Straße Serie 10 Bilder 130
  Worte quadratisch sofort starten“ -- die Vorgabe ist der Text davor.
- Zahlen als Ziffern oder Zahlwörter bis 500. Füllwörter („und“,
  „bitte“, „mit“, „je“, „jeweils“, „von“, „im“, „in“, „als“, „lang“,
  „Nummer“) und Satzzeichen werden übergangen.
- Es zählt das letzte „Serie“, dem direkt ein Befehl folgt; ab dort muss
  alles Befehl sein. Wird ein Teil nicht verstanden, hält die Pipe mit
  einer Meldung an. „Eine Serie von Leuchttürmen“ bleibt normaler Text.
- Steht vor „Serie los“ eine Vorgabe, wirkt „los“ wie „sofort starten“.
- Getippte Kürzel gehen vor. Die erkannten Befehle stehen als Hinweis
  bei der Liste und wirken genau wie getippte.

## Chat-Steuerung (Schieberegler-Symbol)

`translate` (Übersetzung dauerhaft an), `show_prompt` (Info-Zeile
unter dem Bild -- anfangs anschalten!), `auto_ar` (Format aus dem
angehängten Bild), `seed`, `steps`, `aspect_ratio`, `megapixels`,
`batch_size`, `series_words` (Promptlänge bei Bildserien),
`voice_commands` (Sprachbefehle beim Diktat), `edit_series_models`
(Editoren für `--editserie`).

## Gut zu wissen

- Text in Anführungszeichen wird nicht übersetzt -- für Schrift im
  Bild: `Ein Schild mit der Aufschrift "Katzencafe"`.
- Gleicher Seed ergibt nur bei gleichem Prompt-Weg das gleiche Bild:
  beim Krea2 dafür `--refine 0` und `--translate 0` setzen.
- Ein gelungenes Bild reproduzieren: Seed aus der Info-Zeile ablesen
  und per `--seed` wiederverwenden.
- Der Stopp-Knopf zieht den Auftrag auch bei ComfyUI zurück -- wartende
  Aufträge werden gelöscht, laufende unterbrochen.
- Bei Workflows mit Bildeingang folgt das Format dem angehängten Foto
  (nächstliegendes Seitenverhältnis), solange kein `--ar` gesetzt ist.
  `--ar` gewinnt immer; `--arauto 0` schaltet es ab.
- Bild- und Chat-Aufträge teilen sich die Grafikkarte: ist sie belegt,
  wartet der Bildauftrag — die Statuszeile zeigt die Position. Der
  Stopp-Knopf bricht auch das Warten ab.
- Laufen mehrere ComfyUI-Instanzen (je Grafikkarte eine), rechnen
  Serien, Edit-Serien und mehrere Fotos auf allen zugleich: jede Karte
  holt sich den nächsten offenen Auftrag, die Ausgabe bleibt in der
  gewohnten Reihenfolge. Statuszeile und Info-Zeile nennen die Karte.
  Scheitert ein Auftrag auf einer Karte, wird er einmal auf der anderen
  wiederholt."""

        if not is_admin:
            return text

        return text + """

---

# Für Admins

## Neuen Workflow anschließen

1. In ComfyUI den Knoten, der den Prompt-Text aufnimmt, in `PIPE_PROMPT`
   umbenennen. Optional: `PIPE_NEGATIVE`, `PIPE_IMAGE` (Bildeingang),
   `PIPE_LOCK …` (LoRA aus der Nummerierung nehmen), `PIPE_INTERNAL …`
   (Knoten wird vor dem Auftrag entfernt — für Vorschau-Knoten, die nur
   in ComfyUI sichtbar sein sollen; nur an Knoten ohne Abnehmer) und
   beliebige `PIPE_NAME`- bzw. `PIPE_NAME:feldname`-Marker, die zu
   Kürzeln werden.
2. Workflow einmal erfolgreich laufen lassen, dann
   **Workflow → Export (API)** — nicht das normale Speichern.
3. Datei ins Workflow-Verzeichnis legen (siehe Ablageorte unten).
   Der Dateiname wird zum Namen in der Modellauswahl.
4. `--help` im neuen Eintrag: prüfen, ob alles erkannt wurde.

Automatisch erkannt (per `class_type`): Seed (RandomNoise/KSampler),
Schritte (BasicScheduler/KSampler), cfg (CFGGuider/KSampler),
FluxGuidance, Auflösung (EmptyLatentImage/EmptySD3LatentImage/
ResolutionSelector), LoRAs (LoraLoader/LoraLoaderModelOnly),
Bildeingang (LoadImage). Nach jedem Re-Export einmal `--help` —
Knoten-IDs und damit die LoRA-Nummerierung können sich verschieben;
danach ggf. `--reset`.

## Admin-Valves (Zahnrad an der Funktion)

`comfy_url`, `timeout_seconds`, `max_batch` (Obergrenze für `--batch`),
`max_images` (Fotos pro Anfrage), `max_edit_jobs` (Aufträge einer
Edit-Serie),
`ollama_url`, `translate_model`, `translate_keep_alive`,
`translate_system` (verträgt ein Glossar), `lora_triggers`
(`fragment | triggerwort` je Zeile), `store_images_as_files`,
`auto_ar_from_image` (Format aus dem angehängten Bild, global an/aus),
`proxy_url` (Alpaka-Basis-URL), `use_alpaka_proxy` (GPU-Slot vor jedem
Bildauftrag; aus = Verhalten wie v0.12.4), `parallel_series` (Serien
auf alle ComfyUI-Instanzen verteilen, siehe unten),
`instance_file_suffix` (Namenszusatz der Ausgabedateien je Instanz,
siehe unten). Das automatische
VRAM-Freiräumen wohnt seit v0.13.2 im Alpaka-Proxy (Saubere Übergabe) —
zur Laufzeit schaltbar per `--handover`; Alpakas Dateikopf-Konstanten
sind nur die Erststart-Vorgaben.

Bildserien: `series_model` (Ollama-Modell für die Prompt-Liste; leer =
Serienmodus aus; für Workflows mit Bildeingang muss es Bilder verarbeiten
können -- die Pipe prüft das über `/api/show`), `series_keep_alive`
(Standard `0`), `series_num_ctx` (0 = Einstellung von Ollama bzw. des
Modells), `series_system` (Anweisung ans Prompt-Modell ohne Bild),
`series_system_edit` / `series_system_control` (Anweisungen mit Bild je
nach `--bildart`; Anzahl, Länge, Format-Verbot, feste Vorgaben und
Formate hängt die Pipe jeweils selbst an), `series_max` (Obergrenze für `--serie N`,
zählt Prompts), `series_ar_options` (Formatauswahl für Workflows ohne
ResolutionSelector), `series_total_hint` (ab dieser Gesamtlänge
Prompts × Wörter bittet die Pipe das Prompt-Modell ausdrücklich, die
einzelnen Prompts nicht zu kürzen; Standard 600, 0 = aus). Die
Prompt-Anfrage läuft ohne GPU-Slot als normale
Anfrage über `ollama_url`; der Slot wird erst zum Rendern gezogen und
dann für die ganze Serie gehalten. Ein Systemprompt am Workspace-Modell
geht bei Serien als feste Vorgabe an das Prompt-Modell.

## Mehrere ComfyUI-Instanzen (Alpaka v5.5+)

Kennt Alpaka mehrere Instanzen (seine `.env`, `ALPAKA_COMFY_<n>_…`),
vergibt es je Instanz einen Bild-Slot und nennt der Pipe die Adresse.
Ein einzelnes Bild rechnet auf der zugeteilten Instanz. Serien
(`--serie`/`--los`, `--editserie`, mehrere Fotos) holen sich je
erreichbarer Instanz einen Slot und verteilen ihre Aufträge: wer frei
ist, nimmt den nächsten. `--batch` bleibt ein Auftrag auf einer
Instanz.

- `comfy_url` ist dann die Instanz für alles vor dem Slot (Uploads,
  Auswahllisten); ist sie aus und eine andere läuft, nimmt die Pipe
  diese. Voraussetzung: die Instanzen teilen sich den Input-Ordner.
- Ein Auftrag, der auf einer Instanz scheitert, wird einmal auf einer
  anderen wiederholt. Eine nicht erreichbare Instanz scheidet sofort
  aus, eine mit zwei solchen Fehlschlägen für den Rest der Serie.
- Eine Instanz, die erst während einer Serie startet, rechnet mit: vor
  jedem neuen Bildauftrag sieht die Pipe einmal nach, solange die Serie
  weniger Instanzen nutzt, als Alpaka kennt. Auch eine ausgefallene
  Instanz darf so wiederkommen; fällt sie in derselben Serie ein
  zweites Mal aus, bleibt sie draußen.
- Solange eine Serie alle Slots hält, warten andere Bildaufträge bis
  zu ihrem Ende. `parallel_series` aus: eine Serie belegt nur eine
  Instanz, die andere bleibt für weitere Bildaufträge frei.
- Jede Instanz schreibt unter eigenen Dateinamen: die Pipe hängt an
  den Namensanfang der Speicherknoten (`filename_prefix`) einen Zusatz
  an, ohne Einstellung den Namen der Instanz
  (`ComfyUI_rtx-5070-ti_00012_.png`). Eigene Zusätze nimmt die
  Admin-Valve `instance_file_suffix` auf (`RTX 5070 Ti=a, RTX 5060
  Ti=b`). Grund: Instanzen mit gemeinsamem Ausgabeordner ziehen sonst
  gelegentlich dieselbe Dateinummer und überschreiben sich.
- Ohne Instanzliste in Alpaka, mit älterem Alpaka oder ohne Alpaka
  gilt allein `comfy_url`, alles läuft nacheinander wie bisher; die
  Dateinamen bleiben unverändert.

## Aufräum-Kommandos (nur Admins)

| Kürzel | Wirkung |
|---|---|
| `--kill-ollama-tasks` | bricht alle laufenden Ollama-Anfragen über den Alpaka-Proxy ab |
| `--unload-ollama [name]` | entlädt Ollama-Modelle per keep_alive 0 (ohne Name: alle) |
| `--unload-comfy` | gibt ComfyUIs Speicher frei (Modelle entladen, Cache leeren), bei mehreren Instanzen auf allen |
| `--handover [on/off/custom]` | zeigt (ohne Wert) oder setzt Alpakas Saubere Übergabe |
| `--handover-comfy 0/1`, `--handover-ollama 0/1` | Einzelschalter je Richtung (stellt automatisch auf custom) |

Alle laufen pipe-lokal: kein GPU-Slot, keine Übersetzung, kein
ComfyUI-Auftrag — sie funktionieren also auch, wenn alle Chat-Modelle
festhängen, und unabhängig von `use_alpaka_proxy`. Reihenfolge im
Störfall: erst kill (räumt Rechnendes), dann unload (räumt VRAM —
Ollama- und ComfyUI-Seite je nach Bedarf).

## Ablageorte

- Workflows: `/app/backend/data/comfy_workflows`
- Gespeicherte Vorgaben: `/app/backend/data/comfy_pipe_defaults.json`
- Bilder: Open-WebUI-Dateiablage, zusätzlich ComfyUI-Ausgabeordner

## Fester Prompt je Modell (Systemprompt)

In Open WebUI beim Workspace-Modell einen System Prompt hinterlegen —
er wird jedem Auftrag fest vorangestellt. Getippter Text ergänzt ihn
dahinter; bei Bearbeitungs-Workflows genügt dann das Bild allein.
Kürzel im Systemprompt werden nicht ausgewertet, sondern landen
wörtlich im Bild-Prompt. Chats ohne getippten Text bekommen
automatisch einen Titel aus Zeitstempel und Modellname.
Was Open WebUI selbst in die Systemnachricht schreibt (Gedächtnis-Block,
Chat-Zusammenfassung der Context Compaction), wird vorher entfernt und
in der Info-Zeile vermerkt.

## Stolperfallen

- „Kein Prompt angegeben" → Text muss *vor* den Kürzeln stehen.
- Immer dasselbe Bild → fester Seed als Vorgabe; `--reset`.
- Statusmeldungen fehlen → Capability „Status Updates" am Modell aus.
- Krea2-Bilder kaputt → cfg über 1 gedreht.
- LoRA wirkt nicht → Architektur passt nicht zum Bildmodell."""

    def _describe(
        self,
        name: str,
        h: dict,
        wf: dict,
        defaults: Optional[dict] = None,
        listers: Optional[dict] = None,
        is_admin: bool = False,
        voice: bool = False,
    ) -> str:
        listers = listers or {}
        lines = [f"**{name}** - erkannte Stellhebel:", ""]
        lines.append(
            f"- Prompt: {'Knoten ' + h['prompt'][0] if h.get('prompt') else 'NICHT GEFUNDEN (PIPE_PROMPT vergeben?)'}"
        )
        lines.append(
            f"- Negativ: {'Knoten ' + h['negative'][0] if h.get('negative') else 'keiner (--no wirkungslos)'}"
        )
        for key, label in (
            ("seed", "Seed"),
            ("steps", "Schritte"),
            ("cfg", "cfg"),
            ("guidance", "FluxGuidance"),
        ):
            lines.append(f"- {label}: {'Knoten ' + h[key][0] if h.get(key) else '-'}")
        if h.get("image"):
            lines.append(
                f"- Bildeingang: Knoten {h['image'][0]} (Foto an die Nachricht anhängen; "
                f"bis zu {self._max_images()} Fotos auf einmal, je Foto ein Auftrag mit "
                "demselben Prompt)"
            )
            if self.valves.auto_ar_from_image:
                lines.append(
                    "- `--arauto 1/0` : Seitenverhältnis automatisch aus dem angehängten Bild "
                    "(gilt nur, wenn kein `--ar` angegeben ist)"
                )
        if len(h.get("dimension_nodes", [])) > 1:
            lines.append(
                "- Größe wird gemeinsam gesetzt in: "
                + ", ".join(
                    f"{nid} ({wf[nid].get('class_type', '?')})"
                    for nid in h["dimension_nodes"]
                )
            )
        lines.append(
            f"- Auflösung: {'ResolutionSelector ' + h['resolution'] if h.get('resolution') else ('Latent ' + h['latent'] if h.get('latent') else '-')}"
        )
        for i, nid in enumerate(h["loras"], start=1):
            lname = wf[nid]["inputs"].get("lora_name", "?")
            strength = wf[nid]["inputs"].get("strength_model", "?")
            lines.append(f"- `--lora{i}` : {lname} (aktuell {strength})")
        for nid in h.get("locked_loras", []):
            lname = wf[nid]["inputs"].get("lora_name", "?")
            strength = wf[nid]["inputs"].get("strength_model", "?")
            lines.append(
                f"- (fest) {lname}, Stärke {strength} — für diesen Workflow nicht änderbar"
            )
        for name, (nid, field) in h["markers"].items():
            cur = wf[nid]["inputs"][field]
            if isinstance(cur, bool):
                hinweis = " — 0 oder 1"
            elif isinstance(cur, (int, float)):
                hinweis = " — Zahlenwert"
            elif isinstance(cur, str) and cur.lower().endswith(MODEL_EXTS):
                hinweis = " — Namensteil genügt"
            else:
                hinweis = ""
            lines.append(
                f"- `--{name}` : Knoten {nid}.{field} (aktuell {cur}){hinweis}"
            )
        if h.get("prompt_result"):
            lines.append(
                f"- Ergebnis-Prompt: Knoten {h['prompt_result']} "
                "(wird nach dem Lauf unter das Bild geschrieben)"
            )
        lines.append(
            "- Bildausgabe: "
            + (
                ", ".join(f"Knoten {n}" for n in h["outputs"])
                if h.get("outputs")
                else "⚠ KEINE — Workflow erzeugt so kein Bild"
            )
        )
        for nid in h.get("internal", []):
            ctype = h.get("internal_types", {}).get(nid, "?")
            lines.append(
                f"- (intern) Knoten {nid} ({ctype}) wird vor dem "
                "Auftrag entfernt — nur in ComfyUI sichtbar"
            )
        for problem in h.get("marker_errors", []):
            lines.append(f"- ⚠ {problem}")
        if self.valves.translate_model:
            lines.append(
                f"- `--translate 1/0` : Übersetzung per {self.valves.translate_model}"
            )
        lines += [
            "",
            "**Kürzel:** `--ar 16:9`, `--mp 1.5`, `--batch 2`, `--steps 25`, "
            "`--seed 1234`, `--cfg 2`, `--guidance 2`, `--no text`, `--help`",
            "",
            "**LoRAs:** `--lora1 0.4` setzt die Stärke, `--lora1 cat_v1` tauscht die Datei, "
            "`--lora1 cat_v1:0.8` beides.",
            "",
            "**Anzeigen:** Kürzel + `s` listet die möglichen Werte auf, ein Suchbegriff "
            "filtert — " + ", ".join(f"`--{l}`" for l in sorted(listers)) + ".",
            "",
            "**Zurücksetzen:** Kürzel ohne Wert (z. B. `--vae`) verwirft die gespeicherte "
            "Vorgabe und stellt den Wert aus dem Workflow wieder her. `--reset` verwirft alle.",
            "",
            "**Bildserien:** `Vorgabe --serie 10` lässt ein Sprachmodell eine Prompt-Liste "
            "schreiben (Länge je Prompt: `--words 200`), `--los` rendert sie, `--los 1,3,7` "
            "nur die genannten Nummern, `--serie 5 --nowait` (oder `--serie 5 --los`) sofort. "
            + (
                "Bei diesem Workflow mit Bildeingang sieht das Sprachmodell das Foto; "
                "`--bildart edit` (Standard) schreibt Änderungsanweisungen, "
                "`--bildart control` beschreibt das Motiv für Struktur-Workflows. "
                if h.get("image")
                else ""
            )
            + (
                f"Prompt-Modell: {self.valves.series_model.strip()}."
                if self.valves.series_model.strip()
                else "⚠ Derzeit nicht verfügbar — Admin-Valve `series_model` ist leer."
            ),
            "",
            "**Edit-Serie:** Fotos anhängen und `--editserie` schicken — jedes Foto "
            "geht durch die Editoren aus der Chat-Steuerung (`edit_series_models`, "
            "kommagetrennt, Workflows oder eigene Modelle). Einzelheiten in `--anleitung`.",
        ]
        if voice:  # v0.15.0
            lines += [
                "",
                "**Sprachbefehle (an):** ein diktierter Text kann mit Befehlen hinter "
                "„Serie“ enden, z. B. „… Serie zehn Bilder 130 Worte Querformat sofort "
                "starten“ oder „Serie los 1, 3 und 5“ — Einzelheiten in `--anleitung`.",
            ]
        lines += [
            "",
            "**Zum Kopieren:** "
            + " ".join(f"`--{l}`" for l in sorted(listers))
            + "  `--serie`  `--los`  `--editserie`  `--anleitung`  `--reset`",
        ]
        if defaults:
            lines += [
                "",
                "**Gespeicherte Vorgaben** (übersteuern die Datei-Werte oben, `--reset` löscht):",
            ] + [f"- `--{k} {v}`".rstrip() for k, v in defaults.items()]
        if is_admin:
            lines += [
                "",
                "**Aufräum-Kommandos (nur Admins):** `--kill-ollama-tasks` bricht "
                "laufende Ollama-Anfragen über den Alpaka-Proxy ab, "
                "`--unload-ollama [name]` entlädt Ollama-Modelle (ohne Name: alle), "
                "`--unload-comfy` gibt ComfyUIs Speicher frei, `--handover` "
                "zeigt/schaltet Alpakas Saubere Übergabe (on/off/custom, "
                "Einzelschalter `--handover-comfy 0/1` und `--handover-ollama 0/1`). "
                "Alle laufen pipe-lokal — kein GPU-Slot, keine Übersetzung.",
            ]
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    async def _emit(self, emitter, text, done=False):
        if not emitter:
            return
        try:
            result = emitter(
                {"type": "status", "data": {"description": text, "done": done}}
            )
            if inspect.isawaitable(result):
                await result
        except Exception:
            pass  # the status display must never make a run fail

    async def pipe(
        self,
        body: dict,
        __user__: Optional[dict] = None,
        __event_emitter__: Optional[Callable[[dict], Any]] = None,
        __task__: Optional[str] = None,
        __metadata__: Optional[dict] = None,
    ):
        """Wrapper around _run: makes sure the status display is cleared on
        every path - including early returns and errors.

        v0.14.0: for --los and --serie --nowait, _run returns an async
        generator that Open WebUI streams piece by piece. This finally block
        runs before the generator produces anything, so the generator owns
        its GPU slot and its closing status line itself."""
        started = time.monotonic()
        cancelled = False
        abort_note = None
        result = None
        # v0.13.0: slot bookkeeping lives here so that EVERY end path of
        # _run (return, error, stop button) releases the GPU slot.
        slot_ctx = {
            "slot_id": None,
            "hb_task": None,
            "state": {"lost": False},
            "where": "",  # v0.20.0: name of the instance that rendered
        }
        try:
            result = await self._run(
                body,
                __user__,
                __event_emitter__,
                __task__,
                __metadata__,
                slot_ctx,
            )
            return result
        except asyncio.CancelledError as e:
            # Stop button in Open WebUI. What _run cleaned up at ComfyUI is
            # attached to the exception as an attribute (see _render_job).
            cancelled = True
            abort_note = getattr(e, "comfy_note", None)
            raise
        finally:
            if slot_ctx["hb_task"] is not None:
                slot_ctx["hb_task"].cancel()
            if slot_ctx["slot_id"]:
                # shield: the release must go through even on a second stop
                await asyncio.shield(self._release_slot(slot_ctx["slot_id"]))
            if inspect.isasyncgen(result):
                pass  # v0.14.0: the series generator reports its own status
            else:
                elapsed = time.monotonic() - started
                if cancelled:
                    text = "Abgebrochen"
                    if abort_note:
                        text += f" — {abort_note}"
                    await self._emit(__event_emitter__, text, done=True)
                elif elapsed < 1.5:
                    # Pure text output (--help, --loras) needs no duration
                    await self._emit(__event_emitter__, "", done=True)
                else:
                    text = f"Fertig in {_duration(elapsed)}"
                    if slot_ctx.get("where"):
                        text += f" · {slot_ctx['where']}"
                    await self._emit(__event_emitter__, text, done=True)

    async def _run(
        self,
        body: dict,
        __user__: Optional[dict] = None,
        __event_emitter__: Optional[Callable[[dict], Any]] = None,
        __task__: Optional[str] = None,
        __metadata__: Optional[dict] = None,
        _slot_ctx: Optional[dict] = None,
    ):
        if __task__:
            # v0.17.2: answer the title task ourselves (see _title_task)
            if "title_generation" in str(__task__):
                return await self._title_task(body, __metadata__ or {})
            return "ComfyUI"
        _slot_ctx = (
            _slot_ctx
            if _slot_ctx is not None
            else {
                "slot_id": None,
                "hb_task": None,
                "state": {"lost": False},
                "where": "",
            }
        )

        pipe_id = str(body.get("model", "")).split(".")[-1]

        messages = body.get("messages") or []
        raw = self._message_text(messages[-1]) if messages else ""

        user_valves = (__user__ or {}).get("valves") or self.UserValves()

        try:
            wf, name = self._load(pipe_id)
        except Exception as e:
            return f"**Workflow konnte nicht geladen werden**\n\n{e}"

        h = self._analyze(wf)
        raw = _strip_wrappers(raw)
        prompt, flags = self._parse_flags(raw)

        # --- Spoken commands (v0.15.0) ---
        # Turned into flags before anything else looks at them, so they
        # behave exactly like typed ones; typed flags win.
        voice_hints: list[str] = []
        if getattr(user_valves, "voice_commands", False):
            voice = _voice_parse(prompt)
            if voice is not None:
                if voice["unknown"]:
                    return self._voice_halt_text(voice)
                prompt = voice["prompt"]
                applied: dict = {}
                for key, value in voice["flags"].items():
                    if key in flags:
                        typed = f"--{key} {flags[key]}".rstrip()
                        voice_hints.append(
                            f"Sprachbefehl „{voice['spoken'].get(key, key)}“ "
                            f"übergangen — getippt: `{typed}`"
                        )
                    else:
                        flags[key] = value
                        applied[key] = value
                if applied:
                    shown = " ".join(f"--{k} {v}".rstrip() for k, v in applied.items())
                    voice_hints.insert(0, f"Sprachbefehle: `{shown}`")
                    await self._emit(__event_emitter__, f"Sprachbefehle: {shown}")

        # PIPE_INTERNAL nodes leave the job here; wf is a fresh copy per
        # request, so the workflow file stays untouched. --help still
        # lists them (from h), the job itself never contains them.
        for nid in h.get("internal", []):
            wf.pop(nid, None)

        if "anleitung" in flags:
            is_admin = str((__user__ or {}).get("role", "")).lower() == "admin"
            return self._manual(is_admin)

        # --- Admin clean-up flags (v0.13.0) ---
        # Handled locally like --help: no slot, no translation, no ComfyUI
        # job - the emergency broom must not wait in the very queue it is
        # meant to sweep. Needs only proxy_url; works with
        # use_alpaka_proxy off.
        if (
            "kill-ollama-tasks" in flags
            or "unload-ollama" in flags
            or "unload-comfy" in flags
            or "handover" in flags
            or "handover-comfy" in flags
            or "handover-ollama" in flags
        ):
            if str((__user__ or {}).get("role", "")).lower() != "admin":
                return "Die Aufräum-Kommandos sind Administratoren vorbehalten."
            out: list[str] = []
            if "kill-ollama-tasks" in flags:
                data, err = await self._proxy_post("/proxy/kill-tasks", {})
                if err:
                    out.append(
                        f"**kill-tasks fehlgeschlagen** ({err}) — läuft der "
                        f"Alpaka-Proxy unter `{self._proxy_base()}`?"
                    )
                else:
                    victims = (data or {}).get("killed") or []
                    if victims:
                        out.append(
                            f"**{len(victims)} laufende Ollama-Anfrage(n) "
                            "abgebrochen:**\n"
                            + "\n".join(
                                f"- #{v.get('qid')} {v.get('model')}"
                                + (f" (Tag {v.get('tag')})" if v.get("tag") else "")
                                for v in victims
                            )
                        )
                    else:
                        out.append(
                            "Keine laufende Ollama-Anfrage — nichts abzubrechen."
                        )
            if "unload-ollama" in flags:
                frag = str(flags.get("unload-ollama") or "").strip()
                data, err = await self._proxy_post(
                    "/proxy/unload", {"model": frag} if frag else {}, timeout_s=90
                )
                data = data or {}
                if err and not data:
                    out.append(
                        f"**unload fehlgeschlagen** ({err}) — läuft der "
                        f"Alpaka-Proxy unter `{self._proxy_base()}`?"
                    )
                elif data.get("unloaded"):
                    out.append("**Entladen:** " + ", ".join(data["unloaded"]))
                elif data.get("ok"):
                    out.append("Kein Modell geladen — nichts zu entladen.")
                else:
                    detail = data.get("error") or err or "unbekannter Fehler"
                    if data.get("matches"):
                        detail += " — Treffer: " + ", ".join(data["matches"])
                    if data.get("loaded"):
                        detail += " — geladen: " + ", ".join(data["loaded"])
                    out.append(f"**unload abgelehnt:** {detail}")
            if "unload-comfy" in flags:
                # v0.20.0: every instance Alpaka knows, not only comfy_url
                freed = await self._comfy_free()
                done = [label for label, ok, _ in freed if ok]
                if done:
                    out.append(
                        "**ComfyUI-Speicher freigegeben** "
                        "(Modelle entladen, Cache geleert)"
                        + (": " + ", ".join(done) if len(freed) > 1 else "")
                        + "."
                    )
                for label, ok, err_free in freed:
                    if ok:
                        continue
                    if err_free == "offline":
                        out.append(
                            f"{label or 'ComfyUI'} läuft nicht — dort ist nichts "
                            "freizugeben."
                        )
                    elif len(freed) > 1:
                        out.append(
                            f"**ComfyUI-Freigabe fehlgeschlagen** bei {label} "
                            f"({err_free})."
                        )
                    else:
                        out.append(
                            f"**ComfyUI-Freigabe fehlgeschlagen** ({err_free}) — "
                            f"läuft ComfyUI unter `{self.valves.comfy_url}`?"
                        )
            if (
                "handover" in flags
                or "handover-comfy" in flags
                or "handover-ollama" in flags
            ):
                payload = {}
                errs = []
                if "handover" in flags:
                    mode = str(flags.get("handover") or "").strip().lower()
                    if mode and mode in ("on", "off", "custom"):
                        payload["mode"] = mode
                    elif mode:
                        errs.append(
                            f"unbekannter Modus `{mode}` — erlaubt: on, off, custom"
                        )
                for fname, key in (
                    ("handover-comfy", "free_comfy"),
                    ("handover-ollama", "unload_ollama"),
                ):
                    if fname in flags:
                        val = str(flags.get(fname) or "").strip()
                        if val in ("0", "1"):
                            payload[key] = val == "1"
                        else:
                            errs.append(f"`--{fname}` erwartet 0 oder 1")
                if errs:
                    out.append("**Saubere Übergabe:** " + "; ".join(errs))
                else:
                    if payload:
                        data, err = await self._proxy_post("/proxy/handover", payload)
                    else:
                        data, err = await self._proxy_get("/proxy/handover")
                    data = data or {}
                    if err and not data:
                        out.append(
                            f"**Saubere Übergabe nicht erreichbar** ({err}) — "
                            f"läuft der Alpaka-Proxy unter `{self._proxy_base()}`?"
                        )
                    elif not data.get("mode"):
                        out.append(
                            "**Saubere Übergabe:** unerwartete Antwort"
                            + (f" ({err})" if err else "")
                            + " — Alpaka v5.4 oder neuer nötig."
                        )
                    else:
                        eff = data.get("effective") or {}
                        txt = (
                            f"**Saubere Übergabe:** Modus **{data['mode']}** — "
                            f"Comfy-Freigabe vor Chats: "
                            f"{'an' if eff.get('free_comfy') else 'aus'}, "
                            f"Ollama-Entladen vor Bildjobs: "
                            f"{'an' if eff.get('unload_ollama') else 'aus'}"
                        )
                        if data.get("note"):
                            txt += f"\n⚠️ {data['note']}"
                        if data.get("save_error"):
                            txt += (
                                f"\n⚠️ Einstellung nicht gespeichert: "
                                f"{data['save_error']}"
                            )
                        out.append(txt)
            return "\n\n".join(out)

        # --- Edit series (v0.19.0): own path, the chosen model does not
        # matter (also audio or text-to-image workflows)
        if "editserie" in flags:
            return await self._editserie_entry(
                body,
                __user__,
                __event_emitter__,
                __metadata__,
                pipe_id,
                prompt,
                flags,
                user_valves,
            )

        # --- Audio workflows (v0.17.0): own path ---
        if h.get("audio"):
            return await self._audio_run(
                body,
                raw,
                __user__,
                __event_emitter__,
                __metadata__,
                pipe_id,
                wf,
                name,
                h,
                user_valves,
                _slot_ctx,
            )

        # --- Image series (v0.14.0) ---
        # Before help, saved defaults and the empty-prompt check: a bare
        # "--los" would otherwise be treated as a defaults message.
        if set(flags) & SERIES_FLAGS:
            return await self._series_entry(
                body,
                __user__,
                __event_emitter__,
                __metadata__,
                pipe_id,
                wf,
                name,
                h,
                prompt,
                flags,
                voice_hints,
            )

        # v0.16.2: read the attached images ONCE per request - each call
        # decodes them again and mints new unique file names
        images_attached = self._extract_images(body)
        images_all = images_attached if h.get("image") else []
        has_image_input = bool(images_all)
        if "help" in flags or (not raw.strip() and not has_image_input):
            help_defaults = self._load_defaults((__user__ or {}).get("id"), pipe_id)
            is_admin = str((__user__ or {}).get("role", "")).lower() == "admin"
            return self._describe(
                name,
                h,
                wf,
                help_defaults,
                self._listers(h, wf),
                is_admin,
                bool(getattr(user_valves, "voice_commands", False)),
            )

        # v0.16.0: several input images - more than max_images are refused
        # as a whole, before anything is saved, uploaded or rendered
        if len(images_all) > self._max_images():
            return self._too_many_images_text(len(images_all))
        multi = len(images_all) > 1

        if not h.get("prompt"):
            return self._no_prompt_node_text(name)
        user_id = (__user__ or {}).get("id")
        defaults = self._load_defaults(user_id, pipe_id)

        if "reset" in flags:
            self._save_defaults(user_id, pipe_id, {})
            return f"Gespeicherte Vorgaben für **{name}** gelöscht."

        listers = self._listers(h, wf)
        command_flags = COMMAND_FLAGS | set(listers)

        if not prompt and flags and not (set(flags) & command_flags):
            return await self._defaults_reply(
                user_id, pipe_id, name, wf, h, flags, defaults
            )

        if not prompt and not has_image_input and not (set(flags) & command_flags):
            return (
                "Kein Prompt angegeben. Der Text muss **vor** den Kürzeln stehen, "
                "zum Beispiel:\n\n`Eine getigerte Katze auf einer Wiese --lora1 0.3 --seed 42`"
            )

        msg_flags = dict(flags)
        flags = self._merge_defaults(flags, defaults, command_flags)

        # v0.20.0: uploads and option lists go to the instance from the
        # valve (or, if that one is down, to one that answers); the job
        # itself runs where Alpaka grants the slot
        comfy = await self._comfy_overview()
        base = comfy["base"]
        used: list[str] = []
        if comfy["note"]:
            used.append(comfy["note"])
        await self._emit(__event_emitter__, f"{name}: wird vorbereitet ...")

        # --- Set the chat title ourselves if no prompt was typed ---
        # Open WebUI's title fallback (first message = title) produces
        # nothing for empty text. Deliberately BEFORE the system prompt
        # block so that "empty" refers to the typed text only - chats with
        # their own prompt keep their usual title.
        if not prompt:
            await self._auto_title(__metadata__, name, pipe_id, used)

        # --- Prepend the model's system prompt permanently ---
        # Deliberately only here: the branches above (help, saving defaults,
        # "Kein Prompt angegeben") still depend on the typed text alone.
        system_prompt, had_memory, had_summary = self._system_prompt(body)
        if had_memory:
            used.append("Gedächtnis-Block aus dem Systemprompt entfernt")
        if had_summary:
            used.append(
                "Chat-Zusammenfassung (Context Compaction) aus dem Systemprompt entfernt"
            )
        if system_prompt:
            if prompt:
                prompt = f"{system_prompt.rstrip(' ,.')}, {prompt}"
                used.append("Systemprompt vorangestellt")
            else:
                prompt = system_prompt
                used.append("Systemprompt als Prompt verwendet")

        # --- Prompt and negative ---
        self._set(wf, h["prompt"], prompt)
        self._apply_negative(wf, h, flags, used)

        # --- Seed ---
        seed = user_valves.seed
        if "seed" in flags and flags["seed"].lstrip("-").isdigit():
            seed = int(flags["seed"])
        seed_fixed = seed  # v0.16.0: several images set their seed per job
        if not multi:
            if seed < 0:
                seed = random.randint(0, 2**53)
            if self._set(wf, h.get("seed"), seed):
                used.append(f"seed {seed}")

        # --- Steps, cfg/guidance, marker nodes, batch (v0.14.0: shared) ---
        file_markers = self._apply_static(wf, h, flags, user_valves, used)

        # v0.14.0: --words only steers the prompt list of a series
        if "words" in msg_flags:
            used.append("--words wirkt nur zusammen mit --serie")
        if "bildart" in msg_flags:  # v0.14.1
            used.append("--bildart wirkt nur zusammen mit --serie")

        # --- Report unknown flags instead of swallowing them silently ---
        unknown = [k for k in flags if k not in self._known_flags(h)]
        if unknown:
            used.append(
                "unbekannt und ignoriert: " + ", ".join("--" + u for u in unknown)
            )

        try:
            # v0.13.1: transport timeouts only — they detect a dead
            # socket, they do not give up on a long render. The compute
            # cap lives in the history loop (timeout_seconds, 0 = off).
            timeout = aiohttp.ClientTimeout(total=None, connect=10, sock_read=120)
            async with aiohttp.ClientSession(timeout=timeout) as session:

                for lister, (kind, payload) in listers.items():
                    if lister not in flags:
                        continue
                    needle = str(flags[lister]).strip()
                    if kind == "loras":
                        options = await self._lora_options(session, base)
                        titel = "Verfügbare LoRAs"
                    elif kind == "resolution":
                        options = await self._resolution_options(session, base)
                        titel = "Seitenverhältnisse"
                    else:
                        class_type, field, marker_name = payload
                        options = await self._field_options(
                            session, base, class_type, field
                        )
                        titel = f"Werte für `--{marker_name}`"
                    if not options:
                        return (
                            f"Für `--{lister}` liefert ComfyUI keine Auswahlliste. "
                            "Entweder hat das Feld keine, oder ComfyUI antwortet nicht."
                        )
                    if needle:
                        shown = [o for o in options if needle.lower() in o.lower()]
                        if not shown:
                            return (
                                f"Keiner der {len(options)} Einträge enthält '{needle}'. "
                                f"Ohne Filter listet `--{lister}` alle auf."
                            )
                        kopf = f"**{titel}** mit '{needle}' ({len(shown)} von {len(options)}):"
                    else:
                        shown = options
                        kopf = f"**{titel}** ({len(options)}):"
                    return kopf + "\n\n" + "\n".join(f"- `{o}`" for o in shown)

                # --- Several input images (v0.16.0): upload all, then
                # hand over to the streaming generator ---
                if multi:
                    if not h.get("outputs"):
                        return self._no_output_text(name)
                    return await self._multi_prepare(
                        session,
                        base,
                        {
                            "emitter": __event_emitter__,
                            "metadata": __metadata__ or {},
                            "user_id": user_id,
                            "user_valves": user_valves,
                            "name": name,
                            "h": h,
                            "wf": wf,
                            "flags": flags,
                            "prompt": prompt,
                            "images": images_all,
                            "used": used,
                            "file_markers": file_markers,
                            "seed_fixed": seed_fixed,
                            "defaults_note": self._defaults_note(
                                defaults, msg_flags, user_valves
                            ),
                            "comfy": comfy,
                        },
                    )

                # --- Image upload, format from image, validation, LoRAs,
                # file markers (v0.14.0: shared with the series path) ---
                images_in = images_attached
                flags, ar_from_image, prep_err = await self._prepare_in_session(
                    session,
                    base,
                    wf,
                    h,
                    flags,
                    user_valves,
                    images_in,
                    used,
                    file_markers,
                    name,
                    __event_emitter__,
                    handle_ar=True,
                )
                if prep_err:
                    return prep_err

                # --- GPU slot at Alpaka (v0.13.0) ---
                # Deliberately only here: uploads and option queries above
                # need no GPU. From this point on (translation -> ComfyUI
                # job -> rendering) the slot is held; pipe() releases it in
                # every end path.
                if self.valves.use_alpaka_proxy:
                    slot_tag = str(
                        (__metadata__ or {}).get("chat_id")
                        or f"comfy-{random.randint(10000, 99999)}"
                    )
                    slot, slot_err = await self._acquire_slot(
                        __event_emitter__, name, slot_tag
                    )
                    if slot_err:
                        return self._slot_error_text(slot_err)
                    _slot_ctx["slot_id"] = slot["id"]
                    _slot_ctx["hb_task"] = asyncio.create_task(
                        self._heartbeat_loop(slot["id"], _slot_ctx["state"])
                    )
                    # v0.20.0: render on the instance Alpaka assigned
                    base = slot["base"] or base
                    if comfy["count"] > 1:
                        _slot_ctx["where"] = slot["name"]

                # --- Translation ---
                final_prompt = await self._translate_step(
                    session,
                    prompt,
                    flags,
                    wf,
                    h,
                    user_valves,
                    _slot_ctx["slot_id"],
                    used,
                    __event_emitter__,
                )

                # --- Trigger words of the active LoRAs ---
                # v0.13.3: --triggers 0 (message or saved default) switches
                # them off; default on, as documented in the manual.
                triggers = self._active_triggers(wf, h, flags, used)
                if triggers:
                    final_prompt = (
                        final_prompt.rstrip(" ,.") + ", " + ", ".join(triggers)
                    )

                self._set(wf, h["prompt"], final_prompt)
                used.append(f"Prompt: {final_prompt}")

                # --- Resolution ---
                self._apply_resolution(
                    wf,
                    h,
                    flags.get("ar", ""),
                    self._megapixels(flags, user_valves),
                    ar_from_image,
                    used,
                )

                if not h.get("outputs"):
                    return self._no_output_text(name)

                # --- Submit, wait, fetch (v0.14.0: shared core) ---
                res = await self._render_job(
                    session,
                    base,
                    wf,
                    h,
                    f"{name}:",
                    __event_emitter__,
                    user_id,
                    where=_slot_ctx["where"],
                )
                used.extend(res["notes"])
                if res["kind"] != "ok":
                    return res["text"] + self._where_suffix(_slot_ctx["where"])
                if _slot_ctx["where"]:
                    used.append(f"gerechnet auf {_slot_ctx['where']}")

                if _slot_ctx["state"].get("lost"):
                    used.append(
                        "Hinweis: die GPU-Slot-Lease war zwischenzeitlich verfallen "
                        "(Alpaka neu gestartet?) — der Auftrag lief trotzdem weiter"
                    )

                # v0.18.2: original next to the result and the slider, as
                # for several images and series
                original_md = ""
                if h.get("image") and images_in:
                    originals = await self._originals(
                        __metadata__ or {}, images_in[:1], user_id, user_valves, used
                    )
                    original_md = originals[0] if originals else ""
                    slider: dict = {"cols": self._slider_columns(user_valves)}
                    await self._slider_add(
                        slider,
                        __event_emitter__,
                        self._slider_settings(user_valves),
                        name,
                        images_in[0][0],
                        res.get("images_raw") or [],
                    )
                    if slider.get("note"):
                        used.append(slider["note"])

                await self._emit(__event_emitter__, "Fertig", done=True)
                out = self._compare_block(
                    original_md,
                    res["blocks"],
                    getattr(user_valves, "compare_side_by_side", True),
                )
                if res["refined"]:
                    out += f"\n\n---\n\n**Verwendeter Prompt:**\n\n{res['refined']}"
                defaults_note = self._defaults_note(defaults, msg_flags, user_valves)
                if defaults_note:
                    used.append(defaults_note)
                if user_valves.show_prompt and used:
                    out += "\n\n---\n\n*" + " · ".join(used) + "*"
                return out

        # v0.14.0: connection errors after submission are handled (and the
        # job withdrawn) inside _render_job; these handlers only cover the
        # steps before it (option lists, upload, translation).
        except asyncio.TimeoutError:
            return "Zeitüberschreitung bei der Verbindung zu ComfyUI."
        except aiohttp.ClientError as e:
            return f"Verbindung zu ComfyUI fehlgeschlagen: {e}"

    # ------------------------------------------------------------------
    # Saved defaults and chat title, shared by image and audio (v0.17.0)
    # ------------------------------------------------------------------

    async def _defaults_reply(
        self, user_id, pipe_id: str, name: str, wf: dict, h: dict, flags: dict,
        defaults: dict,
    ) -> str:
        """A message of flags only saves them as defaults for this workflow.
        (Moved out of _run in v0.17.0, unchanged.)"""
        known = self._known_flags(h)
        unknown = [k for k in flags if k not in known]
        accepted = {k: v for k, v in flags.items() if k in known}

        # A flag without a value resets exactly that entry
        resets = [k for k, v in accepted.items() if not str(v).strip()]
        notes: list[str] = []
        for k in resets:
            accepted.pop(k)
            if defaults.pop(k, None) is not None:
                notes.append(
                    f"`--{k}` zurückgesetzt — es gilt wieder der Wert aus dem Workflow."
                )
            else:
                notes.append(f"`--{k}` war nicht gesetzt — nichts zu ändern.")

        # Validate the values so that errors show up when saving
        # and not only at the next image
        accepted, more = await self._normalize_standalone(wf, h, accepted)
        notes += more
        for k in list(accepted):
            if re.fullmatch(r"lora\d+", k):
                merged = self._merge_lora_value(defaults.get(k, ""), accepted[k])
                if merged:
                    accepted[k] = merged
                else:
                    accepted.pop(k)
        defaults.update(accepted)
        self._save_defaults(user_id, pipe_id, defaults)

        if defaults:
            lines = [
                f"Vorgaben für **{name}** (gelten in allen Chats, "
                "`--reset` löscht alle):",
                "",
            ]
            lines += [f"- `--{k} {v}`".rstrip() for k, v in defaults.items()]
        else:
            lines = [f"Für **{name}** sind keine Vorgaben gespeichert."]
        if notes:
            lines += [""] + notes
        if unknown:
            lines += [
                "",
                "Unbekannt und nicht gespeichert: "
                + ", ".join("--" + u for u in unknown),
            ]
        return "\n".join(lines)

    def _merge_defaults(self, flags: dict, defaults: dict, command_flags: set) -> dict:
        """Saved defaults under the message's flags; a bare flag (no value)
        means "value from the workflow file" for this one job.
        (Moved out of _run in v0.17.0, unchanged.)"""
        bare = {
            k
            for k, v in flags.items()
            if not str(v).strip() and k not in command_flags
        }
        if defaults:
            merged = {**defaults, **flags}
            for k in flags:
                if k in bare:
                    continue
                if re.fullmatch(r"lora\d+", k) and k in defaults:
                    merged[k] = self._merge_lora_value(defaults[k], flags[k])
            flags = merged
        flags = dict(flags)
        for k in bare:
            flags.pop(k, None)
        return flags

    async def _title_task(self, body: dict, metadata: dict) -> str:
        """v0.17.2: answer Open WebUI's title task. Open WebUI reads a JSON
        {"title": ...} from the answer; anything else makes it fall back to
        the text of the first message (routers/tasks.py, middleware.py in
        v0.12.5). Chats without a prompt get the date title - the one set
        during the run if the chat already has it; chats with a prompt
        get the fallback, i.e. the prompt."""
        task_body = metadata.get("task_body") or {}
        messages = task_body.get("messages") or []
        first = next(
            (m for m in messages if isinstance(m, dict) and m.get("role") == "user"),
            None,
        )
        if first is None:
            return "ComfyUI"
        prompt, _flags = self._parse_flags(_strip_wrappers(self._message_text(first)))
        if prompt.strip():
            return "ComfyUI"
        chat_id = task_body.get("chat_id") or metadata.get("chat_id")
        title = ""
        if chat_id:
            try:
                from open_webui.models.chats import Chats

                chat = Chats.get_chat_by_id(chat_id)
                if inspect.isawaitable(chat):
                    chat = await chat
                existing = getattr(chat, "title", None)
                if existing is None and isinstance(chat, dict):
                    existing = chat.get("title")
                existing = str(existing or "")
                if re.match(r"^\d{8} \d{2}:\d{2} \S", existing):
                    title = existing
            except Exception:
                pass
        if not title:
            pipe_id = str(body.get("model", "")).split(".")[-1]
            try:
                _wf, name = self._load(pipe_id)
            except Exception:
                name = ""
            model_meta = metadata.get("model")
            label = (
                (model_meta.get("name") if isinstance(model_meta, dict) else None)
                or name
                or pipe_id
                or "ComfyUI"
            )
            title = time.strftime("%Y%m%d %H:%M") + f" {label}"
        return json.dumps({"title": title}, ensure_ascii=False)

    async def _auto_title(self, metadata, name: str, pipe_id: str, used: list):
        """Title "YYYYMMDD HH:MM <model>" for chats without typed text.
        (Moved out of _run in v0.17.0, unchanged.)"""
        meta = metadata or {}
        # v0.16.2: OWUI passes the model entry as a dict today; tolerate
        # a plain model id (string) as well instead of failing the job.
        model_meta = meta.get("model")
        model_label = (
            (model_meta.get("name") if isinstance(model_meta, dict) else None)
            or name
            or pipe_id
        )
        title = time.strftime("%Y%m%d %H:%M") + f" {model_label}"
        outcome, detail = await self._set_chat_title(meta.get("chat_id"), title)
        if outcome == "gesetzt":
            used.append(f"Titel gesetzt: {detail}")
        elif outcome == "behalten":
            used.append(f"Titel behalten: {detail}")
        else:
            used.append(f"Titel nicht gesetzt ({detail})")

    # ------------------------------------------------------------------
    # Audio workflows (v0.17.0)
    # ------------------------------------------------------------------

    async def _audio_run(
        self,
        body: dict,
        raw: str,
        __user__,
        emitter,
        metadata,
        pipe_id: str,
        wf: dict,
        name: str,
        h: dict,
        user_valves,
        _slot_ctx: dict,
    ):
        """One song (or --batch songs) from an ACE-Step workflow. The
        message: tags as text, lyrics from the first line starting with
        "[", flags anywhere outside the lyrics. Free mode - every value
        comes from the workflow, saved defaults or the message."""
        tags_part, lyrics = _split_lyrics(raw)
        prompt, flags = self._parse_flags(tags_part)
        user_id = (__user__ or {}).get("id")

        if set(flags) & SERIES_FLAGS:
            return "Serien (`--serie`, `--los`) gibt es für Audio-Workflows nicht."

        defaults = self._load_defaults(user_id, pipe_id)
        if "help" in flags or not raw.strip():
            return self._describe_audio(name, h, wf, defaults)

        if "reset" in flags:
            self._save_defaults(user_id, pipe_id, {})
            return f"Gespeicherte Vorgaben für **{name}** gelöscht."

        listers = self._listers(h, wf)
        listers.pop("loras", None)  # no LoRA listing in the audio path
        wanted_lists = [k for k in flags if k in listers]
        if wanted_lists:
            return (
                "Auswahllisten (" + ", ".join("--" + k for k in wanted_lists)
                + ") gibt es für Audio-Workflows noch nicht."
            )
        command_flags = COMMAND_FLAGS | {"start"} | STYLE_COMMAND_FLAGS

        # --- Style templates (v0.17.0 part 2) ---
        is_admin = str((__user__ or {}).get("role", "")).lower() == "admin"
        if "stile" in flags:
            return self._style_list()
        if "stil-zeigen" in flags:
            return self._style_show(flags["stil-zeigen"] or flags.get("stil", ""))
        if "stil-löschen" in flags:
            return self._style_delete(
                flags["stil-löschen"], "ja" in flags, is_admin
            )
        if "stil-speichern" in flags:
            return await self._style_save(
                wf, h, prompt, lyrics, flags, __user__, is_admin
            )
        style_key, style = None, None
        if "stil" in flags:
            style_key, style, err = self._style_pick(flags["stil"])
            if err:
                return err
            if not lyrics and "start" not in flags:
                return self._style_show(style_key)

        stray = [k for k in ("überschreiben", "titel", "beschreibung", "ja") if k in flags]
        if stray and not prompt and not lyrics and "start" not in flags:
            return (
                ", ".join("--" + k for k in stray)
                + " gilt nur zusammen mit `--stil-speichern` oder `--stil-löschen` "
                "— nichts gespeichert."
            )
        if not prompt and not lyrics and flags and "start" not in flags:
            return await self._defaults_reply(
                user_id, pipe_id, name, wf, h, flags, defaults
            )
        if not prompt and not lyrics and "start" not in flags:
            return self._describe_audio(name, h, wf, defaults)

        if lyrics and re.search(r"\(Text\b", lyrics):
            return (
                "Die Lyrics enthalten noch Platzhalter wie `(Text)`. Bitte erst "
                "durch eigenen Text ersetzen — sonst singt das Modell die "
                "Platzhalter oder lässt Abschnitte aus."
            )

        msg_flags = dict(flags)
        # Layers, the last wins: workflow < saved defaults < style < message
        style_flags = self._style_flags(style)
        flags = self._merge_defaults(
            flags, {**defaults, **style_flags}, command_flags
        )
        for k in command_flags & set(flags):
            if k not in COMMAND_FLAGS:
                flags.pop(k, None)  # start and the style commands

        comfy = await self._comfy_overview()  # v0.20.0, as for images
        base = comfy["base"]
        used: list[str] = []
        if comfy["note"]:
            used.append(comfy["note"])
        await self._emit(emitter, f"{name}: wird vorbereitet ...")

        if not prompt:
            await self._auto_title(metadata, name, pipe_id, used)
        if style:
            used.append(f"Stil: {style_key} ({style.get('title') or style_key})")
            if not prompt and str(style.get("tags", "")).strip():
                prompt = str(style["tags"]).strip()
                tags_from_style = True
            else:
                tags_from_style = False
        else:
            tags_from_style = False

        # The model's system prompt goes in front of the tags (as for images)
        system_prompt, had_memory, had_summary = self._system_prompt(body)
        if had_memory:
            used.append("Gedächtnis-Block aus dem Systemprompt entfernt")
        if had_summary:
            used.append(
                "Chat-Zusammenfassung (Context Compaction) aus dem Systemprompt entfernt"
            )
        if system_prompt:
            prompt = (
                f"{system_prompt.rstrip(' ,.')}, {prompt}" if prompt else system_prompt
            )
            used.append("Systemprompt vor die Tags gesetzt")

        if prompt:
            self._set(wf, h.get("prompt"), prompt)
            used.append(
                "Tags aus dem Stil" if tags_from_style and not system_prompt
                else f"Tags: {_clip_middle(prompt, 160)}"
            )
        else:
            used.append("Tags aus dem Workflow")
        if lyrics:
            if h.get("lyrics"):
                self._set(wf, h["lyrics"], lyrics)
                used.append(f"Lyrics: {len(lyrics.splitlines())} Zeilen")
            else:
                used.append("Lyrics ignoriert: der Workflow hat kein lyrics-Feld")
        else:
            used.append("Lyrics aus dem Workflow")

        if self._extract_images(body):
            used.append("Angehängtes Bild ignoriert (Audio-Workflow)")

        # --- Seed: user valve or --seed; also the ACE encoder's own seed ---
        seed = user_valves.seed
        if "seed" in flags and str(flags["seed"]).lstrip("-").isdigit():
            seed = int(flags["seed"])
        if seed < 0:
            seed = random.randint(0, 2**53)
        has_seed = self._set(wf, h.get("seed"), seed)
        for handle in h.get("seed_extra", []):
            if handle != h.get("seed"):
                has_seed = self._set(wf, handle, seed) or has_seed
        if has_seed:
            used.append(f"seed {seed}")

        unknown = [k for k in flags if k not in self._known_flags(h)]
        if unknown:
            used.append(
                "unbekannt und ignoriert: "
                + ", ".join("--" + u for u in unknown)
                + (
                    " (ein „—“ oder „--“ in den Lyrics beginnt ein Kürzel und "
                    "beendet die Lyrics)"
                    if lyrics
                    and any(
                        u not in self._known_flags({**h, "audio": False})
                        for u in unknown
                    )
                    else ""
                )
            )

        try:
            timeout = aiohttp.ClientTimeout(total=None, connect=10, sock_read=120)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                flags, notes = await self._normalize(session, base, wf, h, flags)
                used.extend(notes)
                self._apply_audio(wf, h, flags, used)

                # --- GPU slot at Alpaka, as for images ---
                if self.valves.use_alpaka_proxy:
                    slot_tag = str(
                        (metadata or {}).get("chat_id")
                        or f"comfy-{random.randint(10000, 99999)}"
                    )
                    slot, slot_err = await self._acquire_slot(
                        emitter, name, slot_tag
                    )
                    if slot_err:
                        return self._slot_error_text(slot_err)
                    _slot_ctx["slot_id"] = slot["id"]
                    _slot_ctx["hb_task"] = asyncio.create_task(
                        self._heartbeat_loop(slot["id"], _slot_ctx["state"])
                    )
                    # v0.20.0: render on the instance Alpaka assigned
                    base = slot["base"] or base
                    if comfy["count"] > 1:
                        _slot_ctx["where"] = slot["name"]

                res = await self._render_job(
                    session,
                    base,
                    wf,
                    h,
                    f"{name}:",
                    emitter,
                    user_id,
                    fetch_status="Song wird abgeholt ...",
                    audio=True,
                    where=_slot_ctx["where"],
                )
                used.extend(res["notes"])
                if res["kind"] != "ok":
                    return res["text"] + self._where_suffix(_slot_ctx["where"])
                if _slot_ctx["where"]:
                    used.append(f"gerechnet auf {_slot_ctx['where']}")

                if _slot_ctx["state"].get("lost"):
                    used.append(
                        "Hinweis: die GPU-Slot-Lease war zwischenzeitlich verfallen "
                        "(Alpaka neu gestartet?) — der Auftrag lief trotzdem weiter"
                    )

                await self._emit(emitter, "Fertig", done=True)
                out = "\n\n".join(res["blocks"])
                used.extend(self._audio_summary(wf, h))
                # values the style replaced count as "overridden" as well
                defaults_note = self._defaults_note(
                    defaults, {**style_flags, **msg_flags}, user_valves
                )
                if defaults_note:
                    used.append(defaults_note)
                if user_valves.show_prompt and used:
                    out += "\n\n---\n\n*" + " · ".join(used) + "*"
                return out
        except asyncio.TimeoutError:
            return "Zeitüberschreitung bei der Verbindung zu ComfyUI."
        except aiohttp.ClientError as e:
            return f"Verbindung zu ComfyUI fehlgeschlagen: {e}"

    # ------------------------------------------------------------------
    # Style templates (v0.17.0 part 2)
    # ------------------------------------------------------------------

    @staticmethod
    def _styles() -> tuple[dict, Optional[str]]:
        """All templates from STYLES_FILE: (styles, error text)."""
        data, err = _read_json(STYLES_FILE)
        if err:
            return {}, (
                f"Die Stil-Datei `{STYLES_FILE}` ist fehlerhaft: {err}. Bitte die "
                "Datei reparieren — die Pipe schreibt nicht hinein, solange sie "
                "kaputt ist."
            )
        styles = data.get("styles", {})
        if not isinstance(styles, dict):
            return {}, f"Die Stil-Datei `{STYLES_FILE}` hat keinen Abschnitt \"styles\"."
        return {k: v for k, v in styles.items() if isinstance(v, dict)}, None

    def _style_pick(self, fragment: str):
        """Name -> (key, template, error). Exact key, otherwise a unique
        start of the key, otherwise a unique part of key or title."""
        styles, err = self._styles()
        if err:
            return None, None, err
        frag = _style_key(fragment)
        if not frag:
            return None, None, "Bitte einen Namen angeben, z. B. `--stil irish`. `--stile` listet alle."
        if not styles:
            return None, None, self._no_styles_text()
        if frag in styles:
            return frag, styles[frag], None
        hits = [k for k in styles if k.startswith(frag)]
        if not hits:
            hits = [
                k for k in styles
                if frag in k or frag in _style_key(styles[k].get("title", ""))
            ]
        if len(hits) == 1:
            return hits[0], styles[hits[0]], None
        if not hits:
            return None, None, (
                f"Keine Stilvorlage passt auf `{fragment}`. `--stile` listet alle."
            )
        return None, None, (
            f"`{fragment}` passt auf mehrere Stilvorlagen: "
            + ", ".join(f"`{k}`" for k in sorted(hits))
        )

    @staticmethod
    def _style_flags(style: Optional[dict]) -> dict:
        """The template's flags as message flags (strings, known names only)."""
        if not style or not isinstance(style.get("flags"), dict):
            return {}
        return {
            k: str(v)
            for k, v in style["flags"].items()
            if k in STYLE_VALUE_FLAGS and str(v).strip()
        }

    @staticmethod
    def _no_styles_text() -> str:
        return (
            f"Es gibt noch keine Stilvorlagen (`{STYLES_FILE}` fehlt oder ist leer). "
            "Mit `--stil-speichern name` lässt sich aus einer Nachricht eine anlegen."
        )

    def _style_list(self) -> str:
        styles, err = self._styles()
        if err:
            return err
        if not styles:
            return self._no_styles_text()
        lines = [
            f"**Stilvorlagen** ({len(styles)}):",
            "",
            "| Name | Titel | BPM | temperature |",
            "| --- | --- | --- | --- |",
        ]
        for key in sorted(styles):
            st = styles[key]
            fl = self._style_flags(st)
            title = str(st.get("title", "")).replace("|", "/")
            lines.append(
                f"| `{key}` | {title} | {fl.get('bpm', '–')} | {fl.get('temp', '–')} |"
            )
        lines += [
            "",
            "`--stil-zeigen name` zeigt eine Vorlage zum Kopieren, "
            "`--stil name` mit eigenen Lyrics rechnet damit. Ein eindeutiger "
            "Anfang des Namens genügt.",
        ]
        return "\n".join(lines)

    @staticmethod
    def _chip(text: str) -> str:
        """Click-to-copy string in Open WebUI (inline code, CodespanToken).
        Inline code cannot hold line breaks, so callers pass one line."""
        text = " ".join(str(text).split()).replace("`", "'")
        return f"`{text}`" if text else "–"

    def _style_show(self, fragment: str) -> str:
        """Template view: values and tags as click-to-copy strings, the
        multi-line skeleton in a code block (Wolfgang, 2026-11-27)."""
        key, st, err = self._style_pick(fragment)
        if err:
            return err
        fl = self._style_flags(st)
        lines = [f"**Stil {self._chip(key)}** – {st.get('title') or key}"]
        if st.get("description"):
            lines += ["", str(st["description"])]
        if fl:
            lines += [
                "",
                "**Werte** (gelten mit `--stil` automatisch): "
                + self._chip(" ".join(f"--{k} {v}" for k, v in fl.items())),
            ]
        lines += [
            "",
            "**Tags** (gelten automatisch, wenn du keine eigenen schreibst):",
            "",
            self._chip(st.get("tags", "")),
        ]
        # Skeleton plus --stil in ONE code block: inline code cannot hold
        # line breaks (marked turns them into spaces), and the skeleton
        # must be copyable in one go (Wolfgang, 2026-11-27)
        lyrics = str(st.get("lyrics", "")).strip() or "[Verse 1]\n(Text)"
        lines += [
            "",
            "**Zum Kopieren** — Platzhalter `(Text)` durch eigene Zeilen "
            "ersetzen und abschicken:",
            "",
            "```",
            f"{lyrics}\n\n--stil {key}",
            "```",
        ]
        changed = st.get("changed") or {}
        if changed:
            lines += [
                "",
                f"*Zuletzt geändert: {changed.get('at', '?')} von {changed.get('by', '?')}*",
            ]
        return "\n".join(lines)

    async def _style_save(
        self, wf: dict, h: dict, prompt: str, lyrics: str, flags: dict,
        user: Optional[dict], is_admin: bool,
    ) -> str:
        """--stil-speichern name: tags, lyrics and music flags of this
        message become a template. With --stil other the message only
        changes a copy of that template. Everyone may create; replacing
        needs --überschreiben and the admin role."""
        key = _style_key(flags.get("stil-speichern", ""))
        if not key:
            return "Bitte einen Namen angeben: `--stil-speichern mein-stil`"
        if len(key) > STYLE_NAME_MAX:
            return f"Der Name ist zu lang (höchstens {STYLE_NAME_MAX} Zeichen)."
        if key in STYLE_COMMAND_FLAGS:
            return f"`{key}` ist als Name nicht möglich."

        base: dict = {}
        base_key = None
        if str(flags.get("stil", "")).strip():
            base_key, base, err = self._style_pick(flags["stil"])
            if err:
                return err
        values = self._style_flags(base)
        for k in STYLE_VALUE_FLAGS:
            if k in flags:
                if str(flags[k]).strip():
                    values[k] = str(flags[k]).strip()
                else:
                    values.pop(k, None)  # bare flag: drop it from the copy
        tags = prompt.strip() or str(base.get("tags", "")).strip()
        if not tags:
            return (
                "Eine Stilvorlage braucht Tags: den Text vor den Lyrics, z. B.\n\n"
                "`Irish folk pub song, male tenor, fiddle --stil-speichern irish`"
            )
        lyrics = lyrics.strip() or str(base.get("lyrics", "")).strip()

        values, notes = await self._normalize_standalone(wf, h, values)
        values = {k: str(v) for k, v in values.items() if k in STYLE_VALUE_FLAGS}
        title = str(flags.get("titel", "")).strip() or str(base.get("title", "")).strip()
        description = (
            str(flags.get("beschreibung", "")).strip()
            or str(base.get("description", "")).strip()
        )
        who = (user or {}).get("name") or (user or {}).get("id") or "?"
        entry = {
            "title": title or key,
            "description": description,
            "tags": tags,
            "lyrics": lyrics,
            "flags": values,
            "changed": {"at": time.strftime("%Y-%m-%d %H:%M"), "by": who},
        }
        overwrite = "überschreiben" in flags
        outcome: dict = {}

        def change(data: dict):
            styles = data.setdefault("styles", {})
            data.setdefault("version", 1)
            if key in styles:
                if not overwrite:
                    outcome["state"] = "exists"
                    return None
                if not is_admin:
                    outcome["state"] = "forbidden"
                    return None
                outcome["state"] = "replaced"
            else:
                outcome["state"] = "created"
            styles[key] = entry
            return True

        try:
            _update_json(STYLES_FILE, change, keep_broken=True)
        except ValueError as e:
            return f"Nicht gespeichert — die Stil-Datei ist fehlerhaft: {e}"
        except OSError as e:
            return f"Nicht gespeichert — die Stil-Datei ist nicht beschreibbar: {e}"

        state = outcome.get("state")
        if state == "exists":
            return (
                f"Die Stilvorlage `{key}` gibt es schon. Ersetzen dürfen nur Admins, "
                f"mit `--stil-speichern {key} --überschreiben`. Sonst bitte einen "
                "anderen Namen wählen."
            )
        if state == "forbidden":
            return f"Die Stilvorlage `{key}` ersetzen dürfen nur Admins."
        lines = [
            f"Stilvorlage `{key}` "
            + ("ersetzt." if state == "replaced" else "angelegt.")
            + (f" (Kopie von `{base_key}`)" if base_key and base_key != key else "")
        ]
        lines.append(
            "Werte: " + (" ".join(f"`--{k} {v}`" for k, v in values.items()) or "keine")
        )
        lines.append(
            f"Lyrics: {len(lyrics.splitlines())} Zeilen" if lyrics else "Lyrics: keine"
        )
        if notes:
            lines += [""] + notes
        unknown = [
            k for k in flags
            if k not in STYLE_VALUE_FLAGS and k not in STYLE_COMMAND_FLAGS
        ]
        if unknown:
            lines += [
                "",
                "Nicht in die Vorlage übernommen: "
                + ", ".join("--" + u for u in unknown),
            ]
        lines += ["", f"Anschauen: `--stil-zeigen {key}`"]
        return "\n".join(lines)

    def _style_delete(self, fragment: str, confirmed: bool, is_admin: bool) -> str:
        if not is_admin:
            return "Stilvorlagen löschen dürfen nur Admins."
        key, st, err = self._style_pick(fragment)
        if err:
            return err
        if not confirmed:
            return (
                f"Stilvorlage `{key}` ({st.get('title') or key}) wirklich löschen? "
                f"Zur Bestätigung abschicken: `--stil-löschen {key} --ja`"
            )

        def change(data: dict):
            styles = data.get("styles", {})
            if key not in styles:
                return None
            del styles[key]
            return True

        try:
            done = _update_json(STYLES_FILE, change, keep_broken=True)
        except (ValueError, OSError) as e:
            return f"Nicht gelöscht: {e}"
        return f"Stilvorlage `{key}` gelöscht." if done else f"`{key}` war schon weg."

    def _apply_audio(self, wf: dict, h: dict, flags: dict, used: list):
        """Write the (validated) audio flags into the workflow: encoder
        fields, --dauer also into the latent, --batch, --format/--qualität,
        --steps/--cfg of the sampler and PIPE_ markers. User valves for
        images (steps, batch) deliberately do not apply here."""
        enc = h.get("audio_encoder")
        for flag, field in AUDIO_ENCODER_FIELDS.items():
            if flag not in flags:
                continue
            inputs = wf[enc]["inputs"] if enc else {}
            if field not in inputs or isinstance(inputs.get(field), list):
                used.append(
                    f"--{flag}: Feld `{field}` fehlt im Encoder oder ist verbunden "
                    "— ignoriert"
                )
                continue
            inputs[field] = self._coerce(str(flags[flag]), inputs[field])

        lat = wf[h["audio_latent"]]["inputs"] if h.get("audio_latent") else None
        if "dauer" in flags and lat is not None:
            if "seconds" in lat and not isinstance(lat["seconds"], list):
                lat["seconds"] = self._coerce(str(flags["dauer"]), lat["seconds"])
        if "batch" in flags:
            if lat is None or "batch_size" not in lat:
                used.append("--batch: der Workflow hat keinen Audio-Latent-Knoten")
            else:
                wanted = int(float(str(flags["batch"])))
                cap = max(1, self.valves.max_batch_audio)
                lat["batch_size"] = min(wanted, cap)
                if wanted > cap:
                    used.append(
                        f"--batch {wanted}: höchstens {cap} (Obergrenze "
                        "max_batch_audio in den Admin-Valves)"
                    )

        # --- --format / --qualität ---
        quality_text = str(flags.get("qualität", "")).strip()
        quality = quality_text
        if quality.lower() == "v0":
            quality = "V0"
        elif quality.isdigit():
            quality += "k"
        else:
            quality = quality.lower()
        outs = h.get("audio_outputs", [])
        advanced = [n for n in outs if wf[n].get("class_type") == "SaveAudioAdvanced"]
        if "format" in flags and not advanced:
            used.append(
                "--format wirkt nur mit dem Knoten SaveAudioAdvanced (Save Audio "
                "(Advanced)) — ignoriert"
            )
        for nid in advanced:
            inputs = wf[nid]["inputs"]
            if "format" in flags:
                inputs["format"] = flags["format"]
            if "format" not in flags and not quality_text:
                continue
            fmt = str(inputs.get("format", "flac"))
            if fmt not in AUDIO_QUALITY:
                inputs.pop("format.quality", None)
                if quality_text:
                    used.append(f"--qualität: bei {fmt} ohne Wirkung")
                continue
            allowed = AUDIO_QUALITY[fmt]
            current = inputs.get("format.quality")
            if quality_text and quality in allowed:
                inputs["format.quality"] = quality
            else:
                if quality_text:
                    used.append(
                        f"--qualität {quality_text}: bei {fmt} erlaubt sind "
                        + ", ".join(allowed)
                    )
                inputs["format.quality"] = current if current in allowed else allowed[0]
        for nid in outs:
            fmt = AUDIO_QUALITY_NODES.get(wf[nid].get("class_type", ""))
            if fmt and quality_text and "quality" in wf[nid]["inputs"]:
                if quality in AUDIO_QUALITY[fmt]:
                    wf[nid]["inputs"]["quality"] = quality
                else:
                    used.append(
                        f"--qualität {quality_text}: bei {fmt} erlaubt sind "
                        + ", ".join(AUDIO_QUALITY[fmt])
                    )

        # --- Sampler steps/cfg: only from flags ---
        if str(flags.get("steps", "")).isdigit() and int(flags["steps"]) > 0:
            if self._set(wf, h.get("steps"), int(flags["steps"])):
                used.append(f"{flags['steps']} Schritte")
        if "cfg" in flags:
            try:
                val = float(str(flags["cfg"]).replace(",", "."))
            except ValueError:
                val = None
            if val is not None and self._set(wf, h.get("cfg"), val):
                used.append(f"cfg {val}")

        # --- PIPE_ markers (file names were matched in _normalize) ---
        for marker_name, handle in h["markers"].items():
            if marker_name not in flags:
                continue
            current = wf[handle[0]]["inputs"][handle[1]]
            if isinstance(current, str) and current.lower().endswith(MODEL_EXTS):
                value = str(flags[marker_name]).strip()
            else:
                value = self._coerce(str(flags[marker_name]), current)
            self._set(wf, handle, value)
            used.append(f"{marker_name}: {value}")

    def _audio_summary(self, wf: dict, h: dict) -> list:
        """Effective music values for the info line."""
        parts: list[str] = []
        enc = h.get("audio_encoder")
        if enc:
            inp = wf[enc]["inputs"]
            for label, field in (
                ("BPM", "bpm"),
                ("Tonart", "keyscale"),
                ("Takt", "timesignature"),
                ("Sprache", "language"),
                ("Dauer", "duration"),
                ("temperature", "temperature"),
                ("LM-cfg", "cfg_scale"),
            ):
                val = inp.get(field)
                if val is None or isinstance(val, list):
                    continue
                if field == "duration":
                    parts.append(f"Dauer {val:g} s" if isinstance(val, (int, float)) else f"Dauer {val}")
                else:
                    parts.append(f"{label} {val}")
        lat = wf[h["audio_latent"]]["inputs"] if h.get("audio_latent") else {}
        if isinstance(lat.get("batch_size"), int) and lat["batch_size"] > 1:
            parts.append(f"{lat['batch_size']} Songs")
        for nid in h.get("audio_outputs", []):
            inp = wf[nid]["inputs"]
            ctype = wf[nid].get("class_type", "")
            fmt = inp.get("format") or {"SaveAudio": "flac", "SaveAudioMP3": "mp3", "SaveAudioOpus": "opus"}.get(ctype)
            qual = inp.get("format.quality") or inp.get("quality")
            if fmt:
                parts.append(f"Format {fmt}" + (f" {qual}" if qual else ""))
        return parts

    def _audio_block(self, filename: str, data: bytes, url: Optional[str]) -> str:
        """Player + download link. Open WebUI turns an audio tag inside an
        HTML block into a player and reads the address from the text
        BETWEEN the tags, not from src (HTMLToken.svelte; tested
        2026-11-26). Without the div the line counts as a paragraph and the
        tags show as text."""
        if url:
            return f"<div><audio>{url}</audio></div>\n\n[{filename}]({url})"
        if len(data) <= AUDIO_INLINE_MAX:
            b64 = base64.b64encode(data).decode()
            return f"<div><audio>data:{_mime_for(filename)};base64,{b64}</audio></div>"
        return (
            f"**{filename}** konnte nicht in der Dateiablage gespeichert werden und "
            f"ist zum Einbetten zu groß ({len(data) // (1024 * 1024)} MB). Die Datei "
            "liegt bei ComfyUI im Ausgabeordner."
        )

    def _describe_audio(self, name: str, h: dict, wf: dict, defaults: dict) -> str:
        """--help for audio workflows."""
        enc = h.get("audio_encoder")
        lines = [f"**{name}** – Audio-Workflow, erkannte Stellhebel:", ""]
        lines.append(
            f"- Tags: Knoten {h['prompt'][0]} (`{h['prompt'][1]}`)"
            if h.get("prompt")
            else "- Tags: NICHT GEFUNDEN"
        )
        lines.append(
            f"- Lyrics: Knoten {h['lyrics'][0]}" if h.get("lyrics") else "- Lyrics: -"
        )
        lines.append(f"- Seed: Knoten {h['seed'][0]}" if h.get("seed") else "- Seed: -")
        if h.get("audio_latent"):
            lines.append(f"- Länge/Anzahl: Latent Knoten {h['audio_latent']}")
        for nid in h.get("audio_outputs", []):
            inp = wf[nid]["inputs"]
            fmt = inp.get("format")
            lines.append(
                f"- Ausgabe: Knoten {nid} ({wf[nid].get('class_type', '?')}"
                + (f", {fmt}" if fmt else "")
                + ")"
            )
        lines += [
            "",
            "**Nachricht:** Tags als normaler Text, die Lyrics ab der ersten Zeile, "
            "die mit `[` beginnt (z. B. `[Verse 1 - Lead Vocal]`). Kürzel davor oder "
            "danach. `--` und „—“ beginnen überall ein Kürzel, auch in den Lyrics.",
            "Ohne Tags oder Lyrics gelten die Werte aus dem Workflow; `--start` "
            "rechnet dann mit diesen Werten (eine Nachricht nur aus Kürzeln "
            "speichert sie sonst als Vorgaben).",
            "",
            "| Kürzel | Wirkung |",
            "| --- | --- |",
        ]
        enc_inputs = wf[enc]["inputs"] if enc else {}
        rows = [
            ("bpm", "`--bpm 120`", "Tempo"),
            ("tonart", "`--tonart D major`", "Tonart (`keyscale`)"),
            ("takt", "`--takt 3`", "Takt (`timesignature`: 2, 3, 4, 6)"),
            ("sprache", "`--sprache de`", "Sprache der Lyrics"),
            ("dauer", "`--dauer 210`", "Länge in Sekunden (Encoder und Latent)"),
            ("temp", "`--temp 0.6`", "temperature des Sprachmodells"),
            ("lm-cfg", "`--lm-cfg 2`", "`cfg_scale` am Encoder"),
            ("top-p", "`--top-p 0.9`", "`top_p` am Encoder"),
        ]
        for flag, example, text in rows:
            field = AUDIO_ENCODER_FIELDS[flag]
            if field in enc_inputs and not isinstance(enc_inputs[field], list):
                lines.append(f"| {example} | {text}, im Workflow: {enc_inputs[field]} |")
        lines += [
            f"| `--batch 2` | mehrere Songs auf einmal (höchstens {self.valves.max_batch_audio}) |",
            "| `--format mp3` | flac, mp3 oder opus (nur SaveAudioAdvanced) |",
            "| `--qualität 320k` | mp3: V0, 128k, 320k · opus: 64k bis 320k |",
            "| `--seed 42` | fester Seed |",
            "| `--steps 10` / `--cfg 1` | Sampler |",
            "| `--start` | mit den Werten aus dem Workflow rechnen |",
            "| `--reset` | gespeicherte Vorgaben löschen |",
            "",
            "**Stilvorlagen** (gelten für alle Benutzer; Reihenfolge: Workflow < "
            "Vorgaben < Stil < Nachricht):",
            "",
            "| Kürzel | Wirkung |",
            "| --- | --- |",
            "| `--stile` | alle Vorlagen auflisten |",
            "| `--stil-zeigen irish` | Tags, Werte und Lyrics-Gerüst zum Kopieren |",
            "| `--stil irish` | mit eigenen Lyrics: rechnet mit der Vorlage; ohne Lyrics: zeigt sie |",
            "| `--stil irish --start` | ohne eigene Lyrics mit den Lyrics aus dem Workflow rechnen |",
            "| `--stil-speichern name` | Tags, Lyrics und Werte dieser Nachricht als Vorlage (mit `--stil x`: als geänderte Kopie); `--titel …`, `--beschreibung …` optional |",
            "| `--stil-speichern name --überschreiben` | vorhandene Vorlage ersetzen (nur Admins) |",
            "| `--stil-löschen name` | Vorlage löschen, mit Rückfrage `--ja` (nur Admins) |",
        ]
        for marker_name in h["markers"]:
            lines.append(f"| `--{marker_name}` | Marker-Knoten |")
        if defaults:
            lines += ["", "**Gespeicherte Vorgaben:** " + " ".join(
                f"`--{k} {v}`".replace(" `", "`") if not str(v).strip() else f"`--{k} {v}`"
                for k, v in defaults.items()
            )]
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Building blocks shared by single image and series (v0.14.0)
    # ------------------------------------------------------------------

    @staticmethod
    def _message_text(msg: dict) -> str:
        """Text of one chat message; list content is joined from its text parts."""
        content = (msg or {}).get("content", "")
        if isinstance(content, list):
            return "\n".join(
                p.get("text", "")
                for p in content
                if isinstance(p, dict) and p.get("type") == "text"
            )
        return str(content or "")

    @staticmethod
    def _no_prompt_node_text(name: str) -> str:
        return (
            f"Im Workflow **{name}** ist kein Knoten mit dem Titel `{TITLE_PROMPT}` markiert "
            "und es ließ sich auch keiner herleiten. Bitte in ComfyUI den Knoten umbenennen, "
            "der den Prompt-Text aufnimmt, und neu als API exportieren."
        )

    @staticmethod
    def _needs_image_text(name: str) -> str:
        """Message for a workflow with image input but no image attached
        (single image since v0.7.x; series list phase since v0.14.1)."""
        return (
            f"**{name}** ist ein Bearbeitungs-Workflow und braucht ein Bild.\n\n"
            "Häng ein Foto an die Nachricht an (Plus-Symbol neben dem "
            "Eingabefeld) und schreib dazu, was geändert werden soll — "
            "zum Beispiel „schönes Wetter“."
        )

    @staticmethod
    def _no_output_text(name: str) -> str:
        return (
            f"**{name}** enthält keinen Bild-Ausgabeknoten (SaveImage oder "
            "PreviewImage) — ComfyUI würde den Bildzweig gar nicht erst "
            "ausführen.\n\nMeist ist der Knoten beim Export stummgeschaltet "
            "oder überbrückt gewesen. In ComfyUI prüfen, dass er aktiv ist, "
            "und den Workflow neu als API exportieren."
        )

    @staticmethod
    def _where_suffix(where: str) -> str:
        """v0.20.0: closing paragraph of an error message that names the
        instance the job ran on - empty with a single instance."""
        return f"\n\n*Gerechnet auf {where}.*" if where else ""

    def _slot_error_text(self, slot_err: str) -> str:
        if slot_err.startswith(SLOT_ERR_NO_INSTANCE):
            # v0.20.0: Alpaka (v5.5+) is there, but no ComfyUI answers
            names = slot_err[len(SLOT_ERR_NO_INSTANCE) :].lstrip(": ")
            return (
                "**Keine ComfyUI-Instanz erreichbar.**\n\n"
                "Alpaka hat alle eingetragenen Instanzen geprüft"
                + (f" ({names})" if names else "")
                + ", keine antwortet. Läuft ComfyUI?"
            )
        return (
            f"**GPU-Slot bei Alpaka nicht erhalten** ({slot_err}).\n\n"
            f"Läuft der Proxy unter `{self._proxy_base()}`? Ohne ihn "
            "rendert die Pipe nur, wenn die Admin-Valve "
            "`use_alpaka_proxy` abgeschaltet wird."
        )

    def _apply_negative(self, wf: dict, h: dict, flags: dict, used: list):
        if "no" in flags:
            if h.get("negative"):
                self._set(wf, h["negative"], flags["no"])
                used.append(f"negativ: {flags['no']}")
            else:
                used.append("negativ: ignoriert (Workflow hat keinen Negativ-Zweig)")

    def _apply_static(self, wf: dict, h: dict, flags: dict, user_valves, used: list):
        """Steps, cfg/guidance, marker nodes and batch - the settings that
        are the same for every image of a job or series. Marker nodes that
        point at model files are returned for the in-session matching."""
        # --- Steps ---
        steps = (
            int(flags["steps"])
            if flags.get("steps", "").isdigit()
            else user_valves.steps
        )
        if steps > 0 and self._set(wf, h.get("steps"), steps):
            used.append(f"{steps} Schritte")

        # --- cfg / guidance ---
        for key in ("cfg", "guidance"):
            if key in flags:
                try:
                    val = float(flags[key].replace(",", "."))
                except ValueError:
                    continue
                if self._set(wf, h.get(key), val):
                    used.append(f"{key} {val}")

        # --- Marker nodes (PIPE_xxx) ---
        file_markers: dict = {}
        for marker_name, handle in h["markers"].items():
            if marker_name not in flags:
                continue
            current = wf[handle[0]]["inputs"][handle[1]]
            if isinstance(current, str) and current.lower().endswith(MODEL_EXTS):
                # File name: match against ComfyUI's option list first (inside the session)
                file_markers[marker_name] = handle
                continue
            value = self._coerce(flags[marker_name], current)
            self._set(wf, handle, value)
            used.append(f"{marker_name}: {value}")

        # --- Batch ---
        batch = (
            int(flags["batch"])
            if flags.get("batch", "").isdigit()
            else user_valves.batch_size
        )
        if batch > 0:
            if not h.get("latent"):
                used.append(
                    "Bildanzahl nicht änderbar: dieser Workflow hat keinen "
                    "Empty-Latent-Knoten"
                )
            else:
                wanted = batch
                batch = min(batch, self.valves.max_batch)
                wf[h["latent"]]["inputs"]["batch_size"] = batch
                if batch < wanted:
                    used.append(
                        f"{batch} Bilder (statt {wanted} — Obergrenze max_batch "
                        f"= {self.valves.max_batch} in den Admin-Valves)"
                    )
                else:
                    used.append(f"{batch} Bilder")
        return file_markers

    async def _prepare_in_session(
        self,
        session,
        base: str,
        wf: dict,
        h: dict,
        flags: dict,
        user_valves,
        images_in: list,
        used: list,
        file_markers: dict,
        name: str,
        emitter,
        handle_ar: bool = True,
        upload: bool = True,
    ):
        """Upload the input image, derive the format from it, validate all
        values against ComfyUI, apply LoRAs and file markers.
        Returns (flags, ar_from_image, error text or None). With
        handle_ar=False (series) the format is left to the series plan.
        With upload=False (several images, v0.16.0) the caller uploads the
        images and sets the format per image itself."""
        # --- Upload the attached image ---
        if not upload:
            pass
        elif h.get("image"):
            if images_in:
                raw_img, fname = images_in[0]
                await self._emit(emitter, "Bild wird hochgeladen ...")
                ref, err = await self._upload_image(session, base, raw_img, fname)
                if err:
                    return (
                        flags,
                        "",
                        f"Das Bild konnte nicht an ComfyUI uebergeben werden: {err}",
                    )
                self._set(wf, h["image"], ref)
                used.append(f"Bild: {ref}")
            else:
                return flags, "", self._needs_image_text(name)
        elif images_in:
            used.append(
                "Bild angehängt, aber dieser Workflow verarbeitet keins "
                "(kein PIPE_IMAGE- oder LoadImage-Knoten)"
            )

        # --- Aspect ratio from the attached image ---
        # Precedence: --ar (message/defaults) > image > aspect_ratio
        # user valve > workflow file. Only for workflows with an
        # image input, and only if switched on at every level.
        ar_from_image = ""
        if handle_ar:
            auto_ar = self._auto_ar_on(flags, user_valves)
            if auto_ar and h.get("image") and images_in and "ar" not in flags:
                value, label = await self._ar_from_image(
                    session, base, h, images_in[0][0], used
                )
                if value:
                    flags["ar"] = value
                    ar_from_image = label

            # --- Validate all values together once ---
            # The aspect ratio from the chat controls has to pass through
            # validation too - otherwise "1:1" instead of "1:1 (Square)"
            # goes to ComfyUI.
            if "ar" not in flags and user_valves.aspect_ratio:
                flags["ar"] = user_valves.aspect_ratio
        flags, notes = await self._normalize(session, base, wf, h, flags)
        used.extend(notes)

        # --- Apply LoRAs (names are already resolved) ---
        for i, nid in enumerate(h["loras"], start=1):
            key = f"lora{i}"
            if key not in flags:
                continue
            name_value, strength = self._parse_lora_value(flags[key])
            if name_value:
                wf[nid]["inputs"]["lora_name"] = name_value
                used.append(f"{key}: {name_value}")
            if strength is not None:
                wf[nid]["inputs"]["strength_model"] = strength
                used.append(f"{key} Stärke {strength}")

        # --- Markers that point at model files ---
        for marker_name, handle in file_markers.items():
            if marker_name not in flags:
                continue
            self._set(wf, handle, flags[marker_name])
            used.append(f"{marker_name}: {flags[marker_name]}")
        return flags, ar_from_image, None

    def _auto_ar_on(self, flags: dict, user_valves) -> bool:
        """Format from the input image switched on? Admin valve, user valve,
        --arauto (message or saved default). (v0.16.0: shared)"""
        auto_ar = self.valves.auto_ar_from_image and user_valves.auto_ar
        if "arauto" in flags:
            auto_ar = self._coerce(flags["arauto"], True)
        return bool(auto_ar)

    async def _ar_from_image(self, session, base: str, h: dict, raw: bytes, used: list):
        """Format derived from one input image: (value for --ar, label
        "WxH"), or ("", "") with a note in used. v0.16.0: split out of
        _prepare_in_session so that every image of a multi-image request
        gets its own format."""
        size = self._image_size(raw)
        if not size:
            used.append("Format aus Bild: Bildgröße nicht lesbar, Vorgabe bleibt")
            return "", ""
        if h.get("resolution"):
            options = await self._resolution_options(session, base)
            chosen = self._nearest_ratio_option(options, *size) if options else None
            if chosen:
                return chosen, f"{size[0]}x{size[1]}"
            used.append(
                "Format aus Bild: keine Auswahlliste vom ResolutionSelector, "
                "Vorgabe bleibt"
            )
            return "", ""
        if h.get("dimension_nodes"):
            return f"{size[0]}:{size[1]}", f"{size[0]}x{size[1]}"
        used.append("Format aus Bild: Workflow hat keine setzbare Größe")
        return "", ""

    async def _translate_step(
        self,
        session,
        prompt: str,
        flags: dict,
        wf: dict,
        h: dict,
        user_valves,
        slot_id: Optional[str],
        used: list,
        emitter,
    ) -> str:
        """Translate prompt (and --no) if switched on; returns the prompt to
        use. The negative is written into wf directly. (v0.16.0: shared by
        single image and several images)"""
        final_prompt = prompt
        do_translate = user_valves.translate
        if "translate" in flags:
            do_translate = self._coerce(flags["translate"], True)
        if do_translate and self.valves.translate_model:
            await self._emit(emitter, "Prompt wird übersetzt ...")
            masked, kept = self._protect(prompt)
            english, err = await self._translate(session, masked, slot_id, used)
            if err:
                used.append(f"Übersetzung fehlgeschlagen ({err}), Original verwendet")
            elif english:
                final_prompt = self._restore(english, kept)
                if final_prompt.strip() == prompt.strip():
                    used.append(
                        f"{self.valves.translate_model} hat den Text unverändert zurückgegeben"
                    )
                else:
                    used.append(f"übersetzt mit {self.valves.translate_model}")
            if h.get("negative") and flags.get("no"):
                neg_en, neg_err = await self._translate(
                    session, flags["no"], slot_id, used
                )
                if neg_en and not neg_err:
                    self._set(wf, h["negative"], neg_en)
        elif do_translate:
            used.append("Übersetzung angefordert, aber kein Modell in den Valves gesetzt")
        else:
            used.append("ohne Übersetzung")
        return final_prompt

    @staticmethod
    def _defaults_note(defaults: dict, msg_flags: dict, user_valves) -> str:
        """'Vorgaben: ...' for the info line (only with show_prompt), with
        overridden values marked. (v0.16.0: shared)"""
        if not defaults or not user_valves.show_prompt:
            return ""
        parts = []
        for k, v in defaults.items():
            if k in msg_flags and not str(msg_flags[k]).strip():
                parts.append(f"--{k} aus dem Workflow (Vorgabe {v} übersteuert)")
            elif k in msg_flags and str(msg_flags[k]) != str(v):
                parts.append(f"--{k} {msg_flags[k]} (Vorgabe {v} übersteuert)".rstrip())
            else:
                parts.append(f"--{k} {v}".rstrip())
        return "Vorgaben: " + ", ".join(parts)

    def _max_images(self) -> int:
        """Admin valve max_images, at least 1 (v0.16.0)."""
        try:
            return max(1, int(self.valves.max_images))
        except (TypeError, ValueError):
            return 8

    def _too_many_images_text(self, count: int) -> str:
        return (
            f"**Zu viele Bilder:** {count} angehängt, erlaubt sind höchstens "
            f"{self._max_images()} pro Anfrage (Admin-Valve `max_images`). "
            "Es wurde nichts gerendert — bitte auf mehrere Nachrichten verteilen."
        )

    def _series_one_image_text(self, count: int) -> str:
        return (
            f"**Eine Bildserie nimmt genau ein Foto** — angehängt sind {count}. "
            "Es wurde nichts gestartet.\n\nFür mehrere Fotos mit demselben Prompt "
            "die Nachricht ohne `--serie`/`--los` schicken (höchstens "
            f"{self._max_images()} Bilder)."
        )

    def _active_triggers(self, wf: dict, h: dict, flags: dict, used: list) -> list:
        """Trigger words of the active LoRAs, unless --triggers 0. (v0.13.3,
        shared since v0.14.0)"""
        triggers = self._triggers_for(wf, h)
        use_triggers = True
        if "triggers" in flags:
            use_triggers = self._coerce(flags["triggers"], True)
        if triggers and use_triggers:
            used.append("Trigger: " + ", ".join(triggers))
            return triggers
        if triggers:
            used.append("Trigger abgeschaltet (--triggers 0): " + ", ".join(triggers))
        return []

    @staticmethod
    def _megapixels(flags: dict, user_valves) -> float:
        megapixels = user_valves.megapixels
        if flags.get("mp"):
            try:
                megapixels = float(str(flags["mp"]).replace(",", "."))
            except ValueError:
                pass
        return megapixels

    def _apply_resolution(
        self,
        wf: dict,
        h: dict,
        ratio_text: str,
        megapixels: float,
        ar_from_image: str,
        used: list,
    ):
        """Write format and size into the ResolutionSelector or into all
        nodes with literal width/height fields."""
        if h.get("resolution"):
            node = wf[h["resolution"]]["inputs"]
            if ratio_text:
                node["aspect_ratio"] = ratio_text
                used.append(
                    f"Format {ratio_text}"
                    + (f" (aus Bild {ar_from_image})" if ar_from_image else "")
                )
            if megapixels > 0:
                node["megapixels"] = megapixels
                used.append(f"{megapixels} MP")
        elif h.get("dimension_nodes"):
            targets = h["dimension_nodes"]
            lead = wf[h.get("latent") or targets[0]]["inputs"]
            ratio = self._aspect(ratio_text) if ratio_text else None
            if ratio or megapixels > 0:
                cur_w = float(lead.get("width", 1024))
                cur_h = float(lead.get("height", 1024))
                ratio = ratio or (cur_w / cur_h)
                total = (megapixels or (cur_w * cur_h / 1_000_000)) * 1_000_000
                w = int(round(math.sqrt(total * ratio) / 16) * 16)
                hh = int(round((total / max(w, 1)) / 16) * 16)
                for nid in targets:
                    wf[nid]["inputs"]["width"] = w
                    wf[nid]["inputs"]["height"] = hh
                extra = f" (in {len(targets)} Knoten gesetzt)" if len(targets) > 1 else ""
                if ar_from_image:
                    extra += f" (Format aus Bild {ar_from_image})"
                used.append(f"{w}x{hh}{extra}")

    def _file_suffix(self, where: str, base: str = "") -> str:
        """v0.20.0: the addition to the file names of the instance Alpaka
        calls where; "" without a name (one instance, no Alpaka) - then
        nothing changes.

        ComfyUI's save nodes take the highest number with the same
        prefix in the output folder plus one and then write the file,
        without any lock (folder_paths.get_save_image_path). Instances
        that share their output folder (duplicated Comfy Desktop) can
        take the same number when they save at almost the same moment:
        both write the same file, and the pipe - which fetches results by
        file name - gets a half-written file or the other one's image.

        From the admin valve instance_file_suffix ("Name=addition, ...",
        names as Alpaka shows them, upper/lower case and blanks do not
        matter); without an entry the name itself in lower case. The
        same addition for two names is ignored for both (file names do
        not differ in case on Windows)."""
        if not where:
            return ""

        def norm(name) -> str:
            return " ".join(str(name).lower().split())

        table: dict = {}
        raw = str(getattr(self.valves, "instance_file_suffix", "") or "")
        for part in re.split(r"[,;\n]+", raw):
            name, sep, value = part.partition("=")
            if sep and name.strip():
                table[norm(name)] = _suffix_clean(value)
        me = norm(where)
        own = table.get(me, "")
        if own and any(v.lower() == own.lower() for k, v in table.items() if k != me):
            own = ""
        return (
            own
            or _suffix_clean(_slug(where))
            or _suffix_clean("p" + str(base).rsplit(":", 1)[-1])
            or "instanz"
        )

    @staticmethod
    def _with_file_suffix(wf: dict, suffix: str) -> dict:
        """A copy of wf in which every text field "filename_prefix"
        (SaveImage, SaveAudio*, SaveAnimated*, custom save nodes with
        that field) ends with _<suffix>; wf itself if there is nothing
        to change. A field that takes its value from another node (a
        link) is left alone."""
        if not suffix:
            return wf
        out = None
        for nid, node in wf.items():
            inputs = node.get("inputs") if isinstance(node, dict) else None
            value = inputs.get("filename_prefix") if isinstance(inputs, dict) else None
            if not isinstance(value, str):
                continue
            if out is None:
                out = dict(wf)
            # "folder/" names a folder only: the addition is the file name
            joint = "" if (not value or value[-1] in "/\\") else "_"
            out[nid] = {**node, "inputs": {**inputs, "filename_prefix": value + joint + suffix}}
        return out if out is not None else wf

    async def _render_job(
        self,
        session,
        base: str,
        wf: dict,
        h: dict,
        label: str,
        emitter,
        user_id,
        fetch_status: str = "Bilder werden abgeholt ...",
        audio: bool = False,
        where: str = "",
    ) -> dict:
        """Submit one prepared workflow, wait for it, fetch the images.
        base is the ComfyUI instance that renders; where (v0.20.0) is its
        name for the status line, e.g. "RTX 5060 Ti".
        Shared by single image and series (v0.14.0). Never returns with a
        job still rendering: compute cap and connection errors withdraw it
        first (v0.13.3); the stop button raises CancelledError with the
        clean-up result attached as .comfy_note.

        Returns a dict with kind:
          "ok"    - blocks (markdown image lines), refined, notes
          "error" - a failure of this job: text (full message), short
                    (one line for series), detail (optional), notes
          "conn"  - ComfyUI unreachable: text, short, notes"""
        notes: list[str] = []
        # v0.20.0: every instance writes under its own file names (see
        # _file_suffix). wf stays untouched - a repeat on another
        # instance gets that one's addition.
        send_wf = self._with_file_suffix(wf, self._file_suffix(where, base))
        # prompt_id of a job ComfyUI has accepted but whose result has not
        # arrived yet - the connection-error handlers withdraw it (v0.13.3)
        open_job: Optional[str] = None
        try:
            attempts = 2 if self.valves.retry_on_error else 1
            history = None
            error_status = None
            for attempt in range(1, attempts + 1):
                if attempt > 1:
                    notes.append(
                        "Erster Versuch von ComfyUI abgebrochen — automatisch wiederholt"
                    )
                    await self._emit(
                        emitter, f"{label} Abbruch, zweiter Versuch läuft ..."
                    )
                else:
                    await self._emit(emitter, f"{label} Auftrag geht raus ...")

                # v0.20.0: the submission runs shielded. A stop in exactly
                # this moment used to leave a job behind that ComfyUI had
                # already taken - it kept rendering without a GPU slot.
                # Now its answer is awaited briefly and the job withdrawn.
                post = asyncio.ensure_future(self._submit_job(session, base, send_wf))
                try:
                    http_status, submitted, detail = await asyncio.shield(post)
                except asyncio.CancelledError as e:
                    try:
                        st_late, sub_late, _d = await asyncio.wait_for(
                            asyncio.shield(post), 10
                        )
                        if st_late == 200 and (sub_late or {}).get("prompt_id"):
                            e.comfy_note = await asyncio.shield(
                                self._abort_job(base, sub_late["prompt_id"])
                            )
                    except BaseException:
                        post.cancel()
                    raise
                if http_status != 200:
                    return {
                        "kind": "error",
                        "short": f"von ComfyUI abgelehnt (HTTP {http_status})",
                        "detail": _clip_middle(detail, 1200),
                        "text": (
                            f"ComfyUI hat den Auftrag abgelehnt (HTTP {http_status}):\n\n"
                            f"```\n{_clip_middle(detail)}\n```"
                        ),
                        "notes": notes,
                    }
                prompt_id = submitted["prompt_id"]
                open_job = prompt_id  # v0.13.3: withdraw on connection loss
                node_errors = submitted.get("node_errors") or {}
                if node_errors and attempt == 1:
                    problems = []
                    for nid, err in node_errors.items():
                        title = (wf.get(nid, {}).get("_meta") or {}).get("title", "")
                        label_node = f"{nid} ({wf.get(nid, {}).get('class_type', '?')}"
                        label_node += f", {title})" if title else ")"
                        for detail in err.get("errors") or []:
                            problems.append(
                                f"- {label_node}: {detail.get('message', '?')} "
                                f"{detail.get('details', '')}".rstrip()
                            )
                    notes.append(
                        "ComfyUI hat Knoten beanstandet — der betroffene Zweig "
                        "läuft nicht:\n" + "\n".join(problems)
                    )

                history = None
                started = time.monotonic()
                try:
                    while True:
                        elapsed = time.monotonic() - started
                        if (
                            self.valves.timeout_seconds
                            and elapsed > self.valves.timeout_seconds
                        ):
                            break  # v0.13.1: 0 = no compute cap
                        async with session.get(f"{base}/history/{prompt_id}") as resp:
                            data = await resp.json()
                        if prompt_id in data:
                            history = data[prompt_id]
                            open_job = None  # result is there, nothing to withdraw
                            break
                        position = await self._queue_position(session, base, prompt_id)
                        if position:
                            text = f"{label} wartet, Position {position} in der Warteschlange"
                        else:
                            suffix = " (2. Versuch)" if attempt > 1 else ""
                            if where:
                                suffix += f" auf {where}"
                            text = f"{label} rechnet{suffix} ... ({int(elapsed)} s)"
                        await self._emit(emitter, text)
                        await asyncio.sleep(1.5)
                except asyncio.CancelledError as e:
                    # Stop button in Open WebUI: withdraw the job from
                    # ComfyUI. shield, so the cleanup completes even on a
                    # second cancel.
                    e.comfy_note = await asyncio.shield(self._abort_job(base, prompt_id))
                    raise

                if history is None:
                    # v0.13.3: compute cap reached - withdraw the job (same
                    # clean-up as the stop button) BEFORE the GPU slot is
                    # released. shield: completes even on a stop during the
                    # clean-up.
                    note = await asyncio.shield(self._abort_job(base, prompt_id))
                    open_job = None
                    return {
                        "kind": "error",
                        "noretry": True,  # v0.20.0: no second try elsewhere
                        "short": f"Zeitüberschreitung ({note})",
                        "text": (
                            "**Zeitüberschreitung:** ComfyUI hat den Auftrag nicht "
                            f"innerhalb von {_duration(self.valves.timeout_seconds)} "
                            "abgeschlossen (Admin-Valve `timeout_seconds`)."
                            + self._abort_suffix(note)
                        ),
                        "notes": notes,
                    }

                status = history.get("status", {})
                if status.get("status_str") != "error":
                    error_status = None
                    break
                # Abort: retry silently the first time, report otherwise
                error_status = status

            if error_status is not None:
                prefix = (
                    "ComfyUI meldet einen Fehler"
                    if attempts == 1
                    else "ComfyUI meldet einen Fehler (auch beim zweiten Versuch)"
                )
                dump = json.dumps(error_status, indent=2, ensure_ascii=False)
                return {
                    "kind": "error",
                    "short": prefix,
                    "detail": _clip_middle(dump, 1200),
                    "text": f"{prefix}:\n\n```\n{_clip_middle(dump)}\n```" + _RESET_HINT,
                    "notes": notes,
                }

            outputs = history.get("outputs", {}) or {}

            refined = None
            if h.get("prompt_result"):
                entry = outputs.get(h["prompt_result"]) or {}
                for key in ("text", "string", "value", "result"):
                    val = entry.get(key)
                    if isinstance(val, list) and val:
                        val = val[0]
                    if isinstance(val, str) and val.strip():
                        refined = val.strip()
                        break

            images = []
            for out in outputs.values():
                # v0.17.0: "audio" = SaveAudio* results (ComfyUI's SavedAudios)
                for key in ("images", "result", "ui_images", "audio"):
                    entries = out.get(key) or []
                    if isinstance(entries, dict):
                        entries = entries.get("images") or []
                    for entry in entries:
                        if isinstance(entry, dict) and entry.get("filename"):
                            images.append(entry)
            if not images:
                detail = {
                    nid: sorted((outputs.get(nid) or {}).keys()) for nid in outputs
                }
                hint = ""
                if outputs:
                    hint = (
                        "\n\nHäufigste Ursache: **ComfyUIs Zwischenspeicher**. Wenn sich "
                        "gegenüber dem letzten Auftrag kein einziger Wert geändert hat — "
                        "typischerweise durch einen fest gespeicherten Seed — rechnet ComfyUI "
                        "nichts neu und meldet die Bilder nicht erneut."
                    )
                if not outputs:
                    hint = (
                        "\n\nComfyUI hat gar keine Ausgaben gemeldet. Das passiert, wenn der "
                        + (
                            "Workflow keinen SaveAudio-Knoten enthält"
                            if audio
                            else "Workflow keinen SaveImage- oder PreviewImage-Knoten enthält"
                        )
                        + " oder wenn der Ausgabezweig im Export deaktiviert (bypassed) war."
                    )
                what = "keinen Song" if audio else "kein Bild"
                return {
                    "kind": "error",
                    "short": what,
                    "text": (
                        f"ComfyUI ist durchgelaufen, hat aber {what} zurückgegeben."
                        f"{hint}\n\nGemeldete Ausgaben je Knoten:\n\n```\n"
                        f"{_clip_middle(json.dumps(detail, indent=1, ensure_ascii=False), 1500)}\n```"
                        + _RESET_HINT
                    ),
                    "notes": notes,
                }

            await self._emit(emitter, fetch_status)
            blocks = []
            images_raw: list = []  # v0.18.0: image bytes for the slider
            store_error = None
            for img in images:
                params = {
                    "filename": img["filename"],
                    "subfolder": img.get("subfolder", ""),
                    "type": img.get("type", "output"),
                }
                async with session.get(f"{base}/view", params=params) as resp:
                    data = await resp.read()

                if Path(img["filename"]).suffix.lower() in AUDIO_EXTS:
                    # v0.17.0: audio always goes to the file storage - the
                    # player loads it from Open WebUI itself (same site; a
                    # ComfyUI address is refused as cross-site with 403)
                    url, err = await self._store_image(data, img["filename"], user_id)
                    if err and not store_error:
                        store_error = err
                    blocks.append(self._audio_block(img["filename"], data, url))
                    continue

                images_raw.append(data)
                url = None
                if self.valves.store_images_as_files:
                    url, err = await self._store_image(data, img["filename"], user_id)
                    if err and not store_error:
                        store_error = err
                if url:
                    blocks.append(f"![{img['filename']}]({url})")
                else:
                    b64 = base64.b64encode(data).decode()
                    mime = _mime_for(img["filename"])
                    blocks.append(f"![{img['filename']}](data:{mime};base64,{b64})")

            if store_error:
                notes.append(f"Dateiablage übersprungen ({store_error})")
            return {
                "kind": "ok",
                "blocks": blocks,
                "refined": refined,
                "notes": notes,
                "images_raw": images_raw,
            }

        except asyncio.TimeoutError:
            return {
                "kind": "conn",
                "short": "Zeitüberschreitung bei der Verbindung zu ComfyUI",
                "text": "Zeitüberschreitung bei der Verbindung zu ComfyUI."
                + (await self._withdraw_open_job(base, open_job)),
                "notes": notes,
            }
        except aiohttp.ClientError as e:
            return {
                "kind": "conn",
                "short": f"Verbindung zu ComfyUI fehlgeschlagen ({e})",
                "text": f"Verbindung zu ComfyUI fehlgeschlagen: {e}"
                + (await self._withdraw_open_job(base, open_job)),
                "notes": notes,
            }
        except (ValueError, KeyError, TypeError) as e:
            # v0.16.2: a malformed answer from /prompt or /history (broken
            # JSON is a ValueError, a missing prompt_id a KeyError). Answers
            # not marked as JSON already arrive as aiohttp.ClientError above.
            # Withdraw an accepted job here too, so nothing keeps rendering
            # in the background (goal of v0.13.3).
            return {
                "kind": "error",
                "short": f"unerwartete Antwort von ComfyUI ({type(e).__name__})",
                "text": (
                    "ComfyUI hat unerwartet geantwortet "
                    f"({type(e).__name__}: {_clip_middle(str(e), 300)})."
                )
                + (await self._withdraw_open_job(base, open_job)),
                "notes": notes,
            }

    # ------------------------------------------------------------------
    # Several input images, same prompt (v0.16.0)
    # ------------------------------------------------------------------

    async def _multi_prepare(self, session, base: str, m: dict):
        """Several input images: validate once, upload every image to
        ComfyUI, work out the format per image, then hand over to the
        streaming generator. Errors before the first job come back as
        plain text."""
        h, wf, flags = m["h"], m["wf"], m["flags"]
        user_valves, used = m["user_valves"], m["used"]
        images_in = m["images"]
        emitter = m["emitter"]

        # Format: --ar (message/defaults) > image > aspect_ratio user valve
        # > workflow file - like for one image, but the image part per image
        auto_ar = "ar" not in flags and self._auto_ar_on(flags, user_valves)
        if "ar" not in flags and user_valves.aspect_ratio:
            # validated together with the rest; with auto_ar it is only the
            # fallback for images whose size cannot be read
            flags["ar"] = user_valves.aspect_ratio
        flags, _ar, err = await self._prepare_in_session(
            session,
            base,
            wf,
            h,
            flags,
            user_valves,
            images_in,
            used,
            m["file_markers"],
            m["name"],
            emitter,
            handle_ar=False,
            upload=False,
        )
        if err:
            return err
        fallback_ar = flags.pop("ar", "") if auto_ar else ""
        fixed_ar = "" if auto_ar else flags.get("ar", "")

        total = len(images_in)
        items = []
        last_err = None
        for i, (raw_img, fname) in enumerate(images_in, start=1):
            await self._emit(emitter, f"Bild {i}/{total} wird hochgeladen ...")
            item = {
                "ref": None,
                "error": None,
                "ratio": fixed_ar,
                "ar_label": "",
                "notes": [],
                "raw": raw_img,
            }
            ref, up_err = await self._upload_image(session, base, raw_img, fname)
            if up_err:
                last_err = up_err
                item["error"] = f"Upload zu ComfyUI fehlgeschlagen ({up_err})"
            else:
                item["ref"] = ref
                if auto_ar:
                    value, label = await self._ar_from_image(
                        session, base, h, raw_img, item["notes"]
                    )
                    item["ratio"] = value or fallback_ar
                    item["ar_label"] = label if value else ""
            items.append(item)
        if not any(it["ref"] for it in items):
            return (
                f"Keines der {total} Bilder konnte an ComfyUI übergeben werden: "
                f"{last_err}"
            )

        # v0.17.1: the original again in front of every result
        originals = await self._originals(
            m["metadata"], images_in, m["user_id"], user_valves, used
        )
        for item, original in zip(items, originals):
            item["original"] = original

        return self._multi_render(
            {
                **m,
                "flags": flags,
                "items": items,
                "megapixels": self._megapixels(flags, user_valves),
                "slot_tag": str(
                    m["metadata"].get("chat_id")
                    or f"comfy-{random.randint(10000, 99999)}"
                ),
            }
        )

    async def _multi_render(self, r: dict):
        """The rendering generator for several input images: translation
        once, then one job per image (the compute cap counts per job from
        submission, so queueing all at once would eat it up). Every
        result is yielded in the order of the images as soon as it is
        there. Owns slot release and the closing status line, like
        _series_render.

        v0.20.0: the jobs run through a _SlotPool - one GPU slot per
        reachable ComfyUI instance, the jobs spread over them. With one
        instance: one slot, strictly one after another, as before."""
        emitter = r["emitter"]
        h = r["h"]
        items = r["items"]
        total = len(items)
        user_valves = r["user_valves"]
        name = r["name"]
        used = list(r["used"])
        started = time.monotonic()
        ok_count = 0
        image_count = 0
        failed: list[int] = []
        finished = 0
        streak = 0
        end_reason = None
        cancelled = False
        slider: dict = {"cols": self._slider_columns(user_valves)}
        slider_size = self._slider_settings(user_valves)
        pool = _SlotPool(
            self,
            emitter,
            f"{name} ({total} Bilder)",
            r["slot_tag"],
            name,
            r.get("comfy"),
            total,
        )
        try:
            slot_err = await pool.open()
            if slot_err:
                end_reason = "kein GPU-Slot"
                yield self._slot_error_text(slot_err)
                return

            timeout = aiohttp.ClientTimeout(total=None, connect=10, sock_read=120)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                try:
                    wf = r["wf"]
                    final_prompt = await self._translate_step(
                        session,
                        r["prompt"],
                        r["flags"],
                        wf,
                        h,
                        user_valves,
                        pool.slot_id,
                        used,
                        emitter,
                    )
                    triggers = self._active_triggers(wf, h, r["flags"], used)
                    if triggers:
                        final_prompt = (
                            final_prompt.rstrip(" ,.") + ", " + ", ".join(triggers)
                        )
                    used.append(f"Prompt: {final_prompt}")

                    def job(i: int, item: dict):
                        async def run(w: dict) -> dict:
                            if item["error"]:
                                # the upload failed: nothing to render,
                                # and nothing another instance could fix
                                return {
                                    "kind": "error",
                                    "short": item["error"],
                                    "notes": [],
                                    "noretry": True,
                                }
                            wf_i = copy.deepcopy(wf)
                            self._set(wf_i, h["prompt"], final_prompt)
                            self._set(wf_i, h["image"], item["ref"])
                            seed = (
                                r["seed_fixed"]
                                if r["seed_fixed"] >= 0
                                else random.randint(0, 2**53)
                            )
                            has_seed = self._set(wf_i, h.get("seed"), seed)
                            res_notes: list[str] = []
                            self._apply_resolution(
                                wf_i,
                                h,
                                item["ratio"],
                                r["megapixels"],
                                item["ar_label"],
                                res_notes,
                            )
                            label = f"{name}: Bild {i}/{total}"
                            res = await self._render_job(
                                session,
                                w["base"],
                                wf_i,
                                h,
                                label,
                                w["emit"],
                                r["user_id"],
                                fetch_status=f"{label} wird abgeholt ...",
                                where=pool.where(w),
                            )
                            res["seed"] = seed if has_seed else None
                            res["res_notes"] = res_notes
                            return res

                        return run

                    pool.start([job(i, item) for i, item in enumerate(items, start=1)])
                    for i, item in enumerate(items, start=1):
                        head = f"**Bild {i}/{total}**"
                        res = await pool.result(i - 1)
                        finished = i
                        if res["kind"] == "ok":
                            ok_count += 1
                            image_count += len(res["blocks"])
                            streak = 0
                            block = head + "\n\n" + self._compare_block(
                                item.get("original", ""),
                                res["blocks"],
                                getattr(user_valves, "compare_side_by_side", True),
                            )
                            await self._slider_add(
                                slider,
                                emitter,
                                slider_size,
                                f"Bild {i}/{total}",
                                item.get("raw"),
                                res.get("images_raw") or [],
                            )
                            if res["refined"]:
                                block += f"\n\n**Verwendeter Prompt:** {res['refined']}"
                            if user_valves.show_prompt:
                                line = [f"Bild: {item['ref']}"]
                                if res.get("seed") is not None:
                                    line.append(f"Seed {res['seed']}")
                                line += (
                                    res.get("res_notes", []) + item["notes"] + res["notes"]
                                )
                                if res.get("where"):
                                    line.append(f"gerechnet auf {res['where']}")
                                block += "\n\n*" + " · ".join(line) + "*"
                            yield block + "\n\n"
                            continue

                        failed.append(i)
                        streak += 1
                        block = f"{head} · fehlgeschlagen – {res['short']}"
                        if res.get("where"):
                            block += f" · {res['where']}"
                        if res.get("detail"):
                            block += f"\n\n```\n{res['detail']}\n```"
                        yield block + "\n\n"
                        if res["kind"] == "conn":
                            end_reason = "ComfyUI nicht erreichbar"
                            break
                        if streak >= SERIES_FAIL_STREAK:
                            end_reason = f"{SERIES_FAIL_STREAK} Fehlschläge in Folge"
                            break
                finally:
                    # stop whatever still runs (early end, stop button)
                    # while the connection is still open
                    await asyncio.shield(pool.close())

            elapsed = _duration(time.monotonic() - started)
            done_text = f"{ok_count} von {total} Bildern"
            if image_count != ok_count:
                done_text += f" ({image_count} Ergebnisbilder)"
            if end_reason:
                summary = (
                    f"**Abgebrochen** nach Bild {finished}/{total} – {end_reason} · "
                    f"{done_text} · {elapsed}"
                )
            else:
                summary = f"**Fertig:** {done_text}"
                if failed:
                    summary += (
                        f" · {len(failed)} fehlgeschlagen (Bild "
                        + ", ".join(str(f) for f in failed)
                        + ")"
                    )
                summary += f" · {elapsed}"
            if pool.share_text():
                summary += f" · {pool.share_text()}"
            if r.get("defaults_note"):
                used.append(r["defaults_note"])
            if slider.get("note"):
                used.append(slider["note"])
            used.extend(pool.notes)
            if pool.lost:
                used.append(
                    "Hinweis: die GPU-Slot-Lease war zwischenzeitlich verfallen "
                    "(Alpaka neu gestartet?) — die Aufträge liefen trotzdem weiter"
                )
            out = "---\n\n" + summary
            if user_valves.show_prompt and used:
                out += "\n\n*" + " · ".join(used) + "*"
            elif pool.notes:
                # v0.20.0: a card that dropped out is always worth a line
                out += "\n\n*" + " · ".join(pool.notes) + "*"
            yield out
        except asyncio.CancelledError:
            cancelled = True
            raise
        except GeneratorExit:
            # The consumer went away (e.g. connection closed)
            cancelled = True
            raise
        finally:
            # shield: slots are released even on a second stop
            await asyncio.shield(pool.close())
            if cancelled:
                text = f"Abgebrochen nach Bild {finished}/{total}"
                if pool.abort_note:
                    text += f" — {pool.abort_note}"
            elif end_reason:
                text = f"Abgebrochen nach Bild {finished}/{total} — {end_reason}"
            else:
                text = (
                    f"Fertig: {ok_count}/{total} Bilder in "
                    f"{_duration(time.monotonic() - started)}"
                )
            await self._emit(emitter, text, done=True)

    # ------------------------------------------------------------------
    # Edit series: every image through a list of editors (v0.19.0)
    # ------------------------------------------------------------------

    @staticmethod
    def _cell(text: str) -> str:
        """Text for a markdown table cell (no pipes, no line breaks)."""
        return str(text).replace("|", "\\|").replace("\n", " ").strip()

    def _max_edit_jobs(self) -> int:
        """Admin valve max_edit_jobs, at least 1."""
        try:
            return max(1, int(self.valves.max_edit_jobs))
        except (TypeError, ValueError):
            return 24

    async def _editserie_candidates(self, body: dict, user: dict) -> tuple[list, list]:
        """Everything a list entry can name: the workflows of this pipe and
        the workspace models built on them (own ones; admins: all).
        Returns (candidates, notes). A candidate: kind, label, ident,
        pipe_id, system.

        Workspace models come from open_webui.models.models.Models
        .get_models() (checked against the Open WebUI v0.12.5 source:
        async, rows with id, user_id, base_model_id, name, params,
        is_active). The system prompt is taken from params["system"],
        where Open WebUI's model editor stores it. A workspace model
        belongs to this pipe if its base_model_id is "<prefix>.<workflow
        id>" with the prefix of the model this request was sent to."""
        notes: list[str] = []
        cands: list[dict] = []
        pipe_ids: set = set()
        for path in self._list_files():
            pid = _slug(path.stem)
            pipe_ids.add(pid)
            cands.append(
                {
                    "kind": "Workflow",
                    "label": path.stem,
                    "ident": pid,
                    "alt": path.stem,
                    "pipe_id": pid,
                    "system": "",
                }
            )
        model_id = str(body.get("model", ""))
        prefix = model_id.rsplit(".", 1)[0] if "." in model_id else ""
        user_id = (user or {}).get("id")
        is_admin = str((user or {}).get("role", "")).lower() == "admin"
        def getter(row):
            if isinstance(row, dict):
                return lambda k: row.get(k)
            return lambda k: getattr(row, k, None)

        def system_of(params) -> str:
            params = params or {}
            if not isinstance(params, dict):
                try:
                    params = params.model_dump()
                except Exception:
                    params = {"system": getattr(params, "system", "")}
            return _strip_wrappers(str(params.get("system") or ""))

        try:
            from open_webui.models.models import Models
        except Exception as e:
            notes.append(
                f"Modelleinstellungen nicht lesbar ({type(e).__name__}: {e}) — "
                "nur Workflows ohne Systemprompt auswählbar"
            )
            return cands, notes

        # v0.19.1: settings made directly on a workflow model (admin
        # settings -> models) live in a row whose id IS the model id and
        # whose base_model_id is empty (Models.get_base_models(); Open
        # WebUI's utils/models.py takes name and params.system from it,
        # checked against the v0.12.5 source). Normally Open WebUI sends
        # that system prompt with the message - for the editors of an
        # edit series the pipe has to read it itself.
        try:
            base_rows = Models.get_base_models()
            if inspect.isawaitable(base_rows):
                base_rows = await base_rows
        except Exception as e:
            base_rows = []
            notes.append(
                f"Einstellungen der Workflow-Modelle nicht lesbar "
                f"({type(e).__name__}: {e}) — Workflows ohne Systemprompt"
            )
        overrides: dict = {}
        for row in base_rows or []:
            get = getter(row)
            row_id = str(get("id") or "")
            if "." not in row_id or get("base_model_id"):
                continue
            row_prefix, row_pid = row_id.rsplit(".", 1)
            if row_pid not in pipe_ids or (prefix and row_prefix != prefix):
                continue
            if get("is_active") is False:
                continue  # switched off: name and prompt are not used
            overrides[row_pid] = (str(get("name") or "").strip(), system_of(get("params")))
        for c in cands:
            if c["pipe_id"] in overrides:
                shown, system = overrides[c["pipe_id"]]
                if shown:
                    c["label"] = shown  # the file name stays matchable (alt)
                c["system"] = system

        try:
            rows = Models.get_models()
            if inspect.isawaitable(rows):
                rows = await rows
        except Exception as e:
            notes.append(
                f"Arbeitsbereichsmodelle nicht lesbar ({type(e).__name__}: {e}) — "
                "nur Workflows auswählbar"
            )
            return cands, notes
        for row in rows or []:
            get = getter(row)
            base_id = str(get("base_model_id") or "")
            if "." not in base_id:
                continue
            base_prefix, base_pid = base_id.rsplit(".", 1)
            if base_pid not in pipe_ids or (prefix and base_prefix != prefix):
                continue
            if get("is_active") is False:
                continue
            if not is_admin and get("user_id") != user_id:
                continue
            cands.append(
                {
                    "kind": "Arbeitsbereichsmodell",
                    "label": str(get("name") or get("id") or base_pid),
                    "ident": str(get("id") or ""),
                    "alt": "",
                    "pipe_id": base_pid,
                    "system": system_of(get("params")),
                }
            )
        return cands, notes

    def _editserie_resolve(self, entries: list, cands: list) -> tuple[list, str]:
        """Match every list entry against the candidates: an exact name or
        id wins, otherwise the entry has to be part of exactly one name or
        id (case-insensitive). Returns (editors, error text or "")."""
        editors: list = []
        problems: list[str] = []
        for entry in entries:
            needle = entry.lower()
            exact = [
                c
                for c in cands
                if needle in (c["label"].lower(), c["ident"].lower(), c["alt"].lower())
            ]
            hits = exact or [
                c
                for c in cands
                if needle in c["label"].lower()
                or needle in c["ident"].lower()
                or (c["alt"] and needle in c["alt"].lower())
            ]
            if len(hits) == 1:
                editors.append(hits[0])
            elif not hits:
                problems.append(f"- `{entry}`: kein Workflow und kein eigenes Modell gefunden")
            else:
                shown = ", ".join(f"`{c['label']}` ({c['kind']})" for c in hits[:8])
                more = f" und {len(hits) - 8} weitere" if len(hits) > 8 else ""
                problems.append(f"- `{entry}` ist mehrdeutig: {shown}{more}")
        if problems:
            return [], (
                "**Editserie nicht gestartet** — die Liste in der Chat-Steuerung "
                "(`edit_series_models`) passt nicht:\n\n" + "\n".join(problems)
                + "\n\nEin eindeutiger Teil des Namens genügt; ein exakter Name "
                "gewinnt immer."
            )
        return editors, ""

    async def _editserie_entry(
        self,
        body: dict,
        __user__: Optional[dict],
        __event_emitter__,
        __metadata__: Optional[dict],
        pipe_id: str,
        prompt: str,
        flags: dict,
        user_valves,
    ):
        """--editserie: checks and preparation. Errors before the first job
        come back as plain text, otherwise the streaming generator."""
        if set(flags) & SERIES_FLAGS:
            return (
                "**`--editserie` lässt sich nicht mit `--serie`/`--los` "
                "kombinieren.** Es wurde nichts gestartet."
            )
        raw_list = str(getattr(user_valves, "edit_series_models", "") or "")
        entries = [e.strip() for e in re.split(r"[,\n;]", raw_list) if e.strip()]
        if not entries:
            return (
                "**Keine Editoren eingetragen.** `--editserie` schickt die Bilder "
                "durch die Modelle aus der Chat-Steuerung (Schieberegler-Symbol → "
                "`edit_series_models`), kommagetrennt, zum Beispiel:\n\n"
                "`Katze_zu_Shadow, Katze_zu_Poncho`"
            )
        images = self._extract_images(body)
        if not images:
            return (
                "**`--editserie` braucht mindestens ein Bild.** Häng ein oder "
                f"mehrere Fotos an (höchstens {self._max_images()})."
            )
        if len(images) > self._max_images():
            return self._too_many_images_text(len(images))

        user_id = (__user__ or {}).get("id")
        cands, cand_notes = await self._editserie_candidates(body, __user__ or {})
        picked, err = self._editserie_resolve(entries, cands)
        if err:
            return err + (("\n\n*" + " · ".join(cand_notes) + "*") if cand_notes else "")
        jobs = len(images) * len(picked)
        if jobs > self._max_edit_jobs():
            return (
                f"**Zu viele Aufträge:** {len(images)} Bild(er) × {len(picked)} "
                f"Editoren = {jobs}, erlaubt sind höchstens {self._max_edit_jobs()} "
                "(Admin-Valve `max_edit_jobs`). Es wurde nichts gestartet."
            )

        msg_flags = {k: v for k, v in flags.items() if k != "editserie"}
        used: list[str] = list(cand_notes)
        await self._emit(__event_emitter__, "Editserie: wird vorbereitet ...")
        if not prompt:
            await self._auto_title(__metadata__, "Editserie", pipe_id, used)

        # Every editor once: workflow, system prompt, defaults, flags
        editors: list = []
        for c in picked:
            label = c["label"]
            try:
                wf, wf_name = self._load(c["pipe_id"])
            except Exception as e:
                return f"**Editor {label}:** Workflow konnte nicht geladen werden — {e}"
            h = self._analyze(wf)
            for nid in h.get("internal", []):
                wf.pop(nid, None)
            if h.get("audio") or not h.get("image"):
                return (
                    f"**Editor {label}** (Workflow {wf_name}) hat keinen Bildeingang "
                    "und kann kein Foto bearbeiten. Es wurde nichts gestartet."
                )
            if not h.get("outputs"):
                return self._no_output_text(wf_name)
            if not h.get("prompt"):
                return self._no_prompt_node_text(wf_name)
            defaults = self._load_defaults(user_id, c["pipe_id"])
            listers = self._listers(h, wf)
            e_flags = self._merge_defaults(
                dict(msg_flags), defaults, COMMAND_FLAGS | set(listers)
            )
            notes: list[str] = []
            self._apply_negative(wf, h, e_flags, notes)
            file_markers = self._apply_static(wf, h, e_flags, user_valves, notes)
            unknown = [
                k
                for k in e_flags
                if k not in self._known_flags(h) or k in listers or k in COMMAND_FLAGS
            ]
            if unknown:
                notes.append(
                    "ignoriert: " + ", ".join("--" + u for u in unknown)
                )
            note = self._defaults_note(defaults, msg_flags, user_valves)
            if note:
                notes.append(note)
            seed = user_valves.seed
            if "seed" in e_flags and str(e_flags["seed"]).lstrip("-").isdigit():
                seed = int(e_flags["seed"])
            editors.append(
                {
                    "label": label,
                    "kind": c["kind"],
                    "wf_name": wf_name,
                    "wf": wf,
                    "h": h,
                    "flags": e_flags,
                    "system": c["system"],
                    "notes": notes,
                    "file_markers": file_markers,
                    "seed_fixed": seed,
                    "auto_ar": "ar" not in e_flags
                    and self._auto_ar_on(e_flags, user_valves),
                    "fails": 0,
                }
            )

        comfy = await self._comfy_overview()  # v0.20.0
        base = comfy["base"]
        if comfy["note"]:
            used.append(comfy["note"])
        try:
            timeout = aiohttp.ClientTimeout(total=None, connect=10, sock_read=120)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                for ed in editors:
                    flags_e = ed["flags"]
                    if "ar" not in flags_e and user_valves.aspect_ratio:
                        flags_e["ar"] = user_valves.aspect_ratio
                    flags_e, _ar, err = await self._prepare_in_session(
                        session,
                        base,
                        ed["wf"],
                        ed["h"],
                        flags_e,
                        user_valves,
                        images,
                        ed["notes"],
                        ed["file_markers"],
                        ed["wf_name"],
                        __event_emitter__,
                        handle_ar=False,
                        upload=False,
                    )
                    if err:
                        return f"**Editor {ed['label']}:** {err}"
                    ed["fallback_ar"] = flags_e.pop("ar", "") if ed["auto_ar"] else ""
                    ed["fixed_ar"] = "" if ed["auto_ar"] else flags_e.get("ar", "")
                    ed["flags"] = flags_e
                    ed["megapixels"] = self._megapixels(flags_e, user_valves)

                total = len(images)
                items = []
                last_err = None
                for i, (raw_img, fname) in enumerate(images, start=1):
                    await self._emit(
                        __event_emitter__, f"Bild {i}/{total} wird hochgeladen ..."
                    )
                    item = {"ref": None, "error": None, "raw": raw_img, "ratios": {}}
                    ref, up_err = await self._upload_image(session, base, raw_img, fname)
                    if up_err:
                        last_err = up_err
                        item["error"] = f"Upload zu ComfyUI fehlgeschlagen ({up_err})"
                        items.append(item)
                        continue
                    item["ref"] = ref
                    # Format from the image: depends only on how the
                    # workflow sets its size, so it is worked out once per kind
                    by_kind: dict = {}
                    for k, ed in enumerate(editors):
                        if not ed["auto_ar"]:
                            item["ratios"][k] = (ed["fixed_ar"], "", [])
                            continue
                        h = ed["h"]
                        kind = (
                            "res"
                            if h.get("resolution")
                            else "dim"
                            if h.get("dimension_nodes")
                            else "none"
                        )
                        if kind not in by_kind:
                            notes_k: list[str] = []
                            value, label = await self._ar_from_image(
                                session, base, h, raw_img, notes_k
                            )
                            by_kind[kind] = (value, label, notes_k)
                        value, label, notes_k = by_kind[kind]
                        item["ratios"][k] = (
                            value or ed["fallback_ar"],
                            label if value else "",
                            notes_k,
                        )
                    items.append(item)
                if not any(it["ref"] for it in items):
                    return (
                        f"Keines der {total} Bilder konnte an ComfyUI übergeben "
                        f"werden: {last_err}"
                    )
        except asyncio.TimeoutError:
            return "Zeitüberschreitung bei der Verbindung zu ComfyUI."
        except aiohttp.ClientError as e:
            return f"Verbindung zu ComfyUI fehlgeschlagen: {e}"

        originals = await self._originals(
            __metadata__ or {}, images, user_id, user_valves, used
        )
        for k, item in enumerate(items):
            item["original"] = originals[k] if k < len(originals) else ""

        return self._editserie_render(
            {
                "emitter": __event_emitter__,
                "user_id": user_id,
                "user_valves": user_valves,
                "editors": editors,
                "items": items,
                "prompt": prompt,
                "msg_flags": msg_flags,
                "used": used,
                "comfy": comfy,
                "slot_tag": str(
                    (__metadata__ or {}).get("chat_id")
                    or f"comfy-{random.randint(10000, 99999)}"
                ),
            }
        )

    async def _editserie_render(self, r: dict):
        """The rendering generator of an edit series: the typed text
        translated once, then image 1 through every editor, image 2 and
        so on. Per image a table "Editor | Original | Ergebnis", streamed
        row by row. An editor that failed EDIT_SERIES_SKIP_AFTER times is
        skipped from then on; after SERIES_FAIL_STREAK failures in a row
        the series ends.

        v0.20.0: the jobs run through a _SlotPool - one GPU slot per
        reachable ComfyUI instance. The rows still appear in the order
        above. Whether an editor is skipped is decided when its job is
        about to start, from the failures known by then; with several
        instances one more job of a failing editor may therefore run."""
        emitter = r["emitter"]
        editors = r["editors"]
        items = r["items"]
        user_valves = r["user_valves"]
        n_img = len(items)
        n_ed = len(editors)
        jobs = n_img * n_ed
        used = list(r["used"])
        side = getattr(user_valves, "compare_side_by_side", True)
        started = time.monotonic()
        ok_count = 0
        image_count = 0
        done_jobs = 0
        failed: list[str] = []
        details: list[str] = []
        skipped = 0
        streak = 0
        end_reason = None
        cancelled = False
        slider: dict = {"cols": self._slider_columns(user_valves)}
        slider_size = self._slider_settings(user_valves)
        pool = _SlotPool(
            self,
            emitter,
            f"Editserie ({jobs} Aufträge)",
            r["slot_tag"],
            "Editserie",
            r.get("comfy"),
            jobs,
        )
        try:
            slot_err = await pool.open()
            if slot_err:
                end_reason = "kein GPU-Slot"
                yield self._slot_error_text(slot_err)
                return

            timeout = aiohttp.ClientTimeout(total=None, connect=10, sock_read=120)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                try:
                    # Only the typed text is translated (the system prompts
                    # are English already), once for all editors
                    typed = r["prompt"]
                    if typed:
                        neg_h: dict = {}
                        typed = await self._translate_step(
                            session,
                            typed,
                            {k: v for k, v in r["msg_flags"].items() if k != "no"},
                            {},
                            neg_h,
                            user_valves,
                            pool.slot_id,
                            used,
                            emitter,
                        )
                        used.append(f"Text: {typed}")
                        do_translate = user_valves.translate
                        if "translate" in r["msg_flags"]:
                            do_translate = self._coerce(r["msg_flags"]["translate"], True)
                        neg = str(r["msg_flags"].get("no") or "").strip()
                        if neg and do_translate and self.valves.translate_model:
                            neg_en, neg_err = await self._translate(
                                session, neg, pool.slot_id, used
                            )
                            if neg_en and not neg_err:
                                for ed in editors:
                                    if (
                                        ed["h"].get("negative")
                                        and ed["flags"].get("no") == neg
                                    ):
                                        self._set(ed["wf"], ed["h"]["negative"], neg_en)
                    for ed in editors:
                        system = ed["system"].rstrip(" ,.")
                        if system and typed:
                            final = f"{system}, {typed}"
                        else:
                            final = system or typed
                        ed_notes: list[str] = []
                        triggers = self._active_triggers(
                            ed["wf"], ed["h"], ed["flags"], ed_notes
                        )
                        if triggers:
                            final = (
                                final.rstrip(" ,.") + ", " if final else ""
                            ) + ", ".join(triggers)
                        if not final:
                            ed_notes.append("leerer Prompt (weder Systemprompt noch Text)")
                        ed["prompt"] = final
                        ed["notes"] = ed["notes"] + ed_notes

                    def job(i: int, item: dict, k: int, ed: dict):
                        async def run(w: dict) -> dict:
                            if ed["fails"] >= EDIT_SERIES_SKIP_AFTER:
                                return {"kind": "skipped", "fails": ed["fails"], "notes": []}
                            wf_k = copy.deepcopy(ed["wf"])
                            h = ed["h"]
                            self._set(wf_k, h["prompt"], ed["prompt"])
                            self._set(wf_k, h["image"], item["ref"])
                            seed = (
                                ed["seed_fixed"]
                                if ed["seed_fixed"] >= 0
                                else random.randint(0, 2**53)
                            )
                            has_seed = self._set(wf_k, h.get("seed"), seed)
                            ratio, ar_label, ar_notes = item["ratios"].get(k, ("", "", []))
                            res_notes: list[str] = []
                            self._apply_resolution(
                                wf_k, h, ratio, ed["megapixels"], ar_label, res_notes
                            )
                            label = f"Bild {i}/{n_img} · {ed['label']} ({k + 1}/{n_ed})"
                            res = await self._render_job(
                                session,
                                w["base"],
                                wf_k,
                                h,
                                label,
                                w["emit"],
                                r["user_id"],
                                fetch_status=f"{label} wird abgeholt ...",
                                where=pool.where(w),
                            )
                            res["seed"] = seed if has_seed else None
                            res["res_notes"] = res_notes + ar_notes
                            return res

                        return run

                    # one job per image and editor; images whose upload
                    # failed have none
                    index: dict = {}
                    owners: list = []
                    runs: list = []
                    for i, item in enumerate(items, start=1):
                        if item["error"]:
                            continue
                        for k, ed in enumerate(editors):
                            index[(i, k)] = len(runs)
                            owners.append(ed)
                            runs.append(job(i, item, k, ed))

                    def settled(idx: int, res: dict):
                        # counted as soon as a job is settled, so that the
                        # next job of this editor sees it when it starts
                        if res.get("kind") not in ("ok", "skipped"):
                            owners[idx]["fails"] += 1

                    pool.start(runs, settled)

                    for i, item in enumerate(items, start=1):
                        if item["error"]:
                            # upload failed: one failure for the whole image
                            failed.append(f"Bild {i}")
                            done_jobs += n_ed
                            streak += 1
                            yield f"**Bild {i}/{n_img}** · fehlgeschlagen – {item['error']}\n\n"
                            if streak >= SERIES_FAIL_STREAK:
                                end_reason = f"{SERIES_FAIL_STREAK} Fehlschläge in Folge"
                                break
                            continue
                        head = f"**Bild {i}/{n_img}**\n\n"
                        original = item.get("original", "")
                        # v0.20.0: image cells start with a text line
                        # (CELL_TOP); with an original column both image
                        # columns end with the spacer (CELL_SPACER)
                        orig_cell = CELL_TOP + original + CELL_SPACER if original else ""
                        spacer = CELL_SPACER if original else ""
                        if side:
                            if original:
                                head += "| Editor | Original | Ergebnis |\n|---|---|---|\n"
                            else:
                                head += "| Editor | Ergebnis |\n|---|---|\n"
                        elif original:
                            head += "*Original*\n\n" + original + "\n\n"
                        yield head
                        info_lines: list[str] = []
                        for k, ed in enumerate(editors):
                            name = self._cell(ed["label"])
                            res = await pool.result(index[(i, k)])
                            done_jobs += 1
                            if res["kind"] == "skipped":
                                skipped += 1
                                text = f"übersprungen ({res['fails']}× fehlgeschlagen)"
                                if side:
                                    cells = (
                                        f"| {orig_cell} | {text}{spacer} |"
                                        if original
                                        else f"| {text} |"
                                    )
                                    yield f"| {name} {cells}\n"
                                else:
                                    yield f"*{name}* · {text}\n\n"
                                continue
                            if res["kind"] == "ok":
                                ok_count += 1
                                image_count += len(res["blocks"])
                                streak = 0
                                if side and all("\n" not in b for b in res["blocks"]):
                                    rows = ""
                                    for b in res["blocks"] or ["(kein Bild)"]:
                                        if b.startswith("!["):
                                            b = CELL_TOP + b
                                        cells = (
                                            f"| {orig_cell} | {b}{spacer} |"
                                            if original
                                            else f"| {b} |"
                                        )
                                        rows += f"| {name} {cells}\n"
                                    yield rows
                                else:
                                    yield (
                                        f"*{name}*\n\n"
                                        + "\n\n".join(res["blocks"])
                                        + "\n\n"
                                    )
                                await self._slider_add(
                                    slider,
                                    emitter,
                                    slider_size,
                                    f"Bild {i}/{n_img} · {ed['label']}",
                                    item.get("raw"),
                                    res.get("images_raw") or [],
                                )
                                if res["refined"]:
                                    info_lines.append(
                                        f"{ed['label']} – verwendeter Prompt: {res['refined']}"
                                    )
                                if user_valves.show_prompt:
                                    line = [ed["label"]]
                                    if res.get("seed") is not None:
                                        line.append(f"Seed {res['seed']}")
                                    line += res.get("res_notes", []) + res["notes"]
                                    if res.get("where"):
                                        line.append(f"gerechnet auf {res['where']}")
                                    info_lines.append(" · ".join(line))
                                continue

                            failed.append(f"Bild {i} · {ed['label']}")
                            streak += 1
                            text = f"fehlgeschlagen – {self._cell(res['short'])}"
                            if res.get("where"):
                                text += f" · {self._cell(res['where'])}"
                            if side:
                                cells = (
                                    f"| {orig_cell} | {text}{spacer} |"
                                    if original
                                    else f"| {text} |"
                                )
                                yield f"| {name} {cells}\n"
                            else:
                                yield f"*{name}* · {text}\n\n"
                            if res.get("detail"):
                                details.append(
                                    f"Bild {i} · {ed['label']}:\n```\n{res['detail']}\n```"
                                )
                            if res["kind"] == "conn":
                                end_reason = "ComfyUI nicht erreichbar"
                                break
                            if streak >= SERIES_FAIL_STREAK:
                                end_reason = f"{SERIES_FAIL_STREAK} Fehlschläge in Folge"
                                break
                        tail = "\n"
                        if info_lines:
                            tail += "\n" + "\n\n".join(f"*{t}*" for t in info_lines) + "\n"
                        yield tail + "\n"
                        if end_reason:
                            break
                finally:
                    # stop whatever still runs (early end, stop button)
                    # while the connection is still open
                    await asyncio.shield(pool.close())

            elapsed = _duration(time.monotonic() - started)
            done_text = (
                f"{ok_count} von {jobs} Aufträgen ({n_img} "
                f"{'Bild' if n_img == 1 else 'Bilder'} × {n_ed} "
                f"{'Editor' if n_ed == 1 else 'Editoren'})"
            )
            if image_count != ok_count:
                done_text += f", {image_count} Ergebnisbilder"
            if end_reason:
                summary = (
                    f"**Abgebrochen** nach Auftrag {done_jobs}/{jobs} – {end_reason} · "
                    f"{done_text} · {elapsed}"
                )
            else:
                summary = f"**Fertig:** {done_text}"
                if failed:
                    summary += f" · {len(failed)} fehlgeschlagen ({', '.join(failed)})"
                if skipped:
                    summary += f" · {skipped} übersprungen"
                summary += f" · {elapsed}"
            if pool.share_text():
                summary += f" · {pool.share_text()}"
            if slider.get("note"):
                used.append(slider["note"])
            used.extend(pool.notes)
            if pool.lost:
                used.append(
                    "Hinweis: die GPU-Slot-Lease war zwischenzeitlich verfallen "
                    "(Alpaka neu gestartet?) — die Aufträge liefen trotzdem weiter"
                )
            out = "---\n\n" + summary
            if details:
                out += "\n\n**Fehlerdetails**\n\n" + "\n\n".join(details)
            if user_valves.show_prompt:
                for ed in editors:
                    if ed["kind"] == "Workflow" and ed["label"] == ed["wf_name"]:
                        parts = [f"{ed['label']} (Workflow)"]
                    elif ed["kind"] == "Workflow":
                        parts = [f"{ed['label']} (Workflow {ed['wf_name']})"]
                    else:
                        parts = [f"{ed['label']} ({ed['kind']}, Workflow {ed['wf_name']})"]
                    if ed["system"]:
                        parts.append("Systemprompt vorangestellt")
                    parts += ed["notes"]
                    parts.append(f"Prompt: {ed.get('prompt', '')}")
                    used.append(" · ".join(parts))
                if used:
                    out += "\n\n" + "\n\n".join(f"*{u}*" for u in used)
            elif pool.notes:
                # v0.20.0: a card that dropped out is always worth a line
                out += "\n\n" + "\n\n".join(f"*{u}*" for u in pool.notes)
            yield out
        except asyncio.CancelledError:
            cancelled = True
            raise
        except GeneratorExit:
            cancelled = True
            raise
        finally:
            # shield: slots are released even on a second stop
            await asyncio.shield(pool.close())
            if cancelled:
                text = f"Abgebrochen nach Auftrag {done_jobs}/{jobs}"
                if pool.abort_note:
                    text += f" — {pool.abort_note}"
            elif end_reason:
                text = f"Abgebrochen nach Auftrag {done_jobs}/{jobs} — {end_reason}"
            else:
                text = (
                    f"Fertig: {ok_count}/{jobs} Aufträge in "
                    f"{_duration(time.monotonic() - started)}"
                )
            await self._emit(emitter, text, done=True)

    # ------------------------------------------------------------------
    # Image series (v0.14.0)
    # ------------------------------------------------------------------

    @staticmethod
    def _voice_halt_text(voice: dict) -> str:
        """Message when the spoken command part was only partly understood
        (v0.15.0): nothing is started."""
        unknown = ", ".join(f"„{w}“" for w in voice["unknown"])
        known = " ".join(f"--{k} {v}".rstrip() for k, v in voice["flags"].items())
        return (
            f"**Sprachbefehl nicht verstanden:** {unknown}\n\n"
            f"Befehlsteil: „{voice['tail']}“ · erkannt: `{known}` · "
            "es wurde nichts gestartet.\n\n"
            "Befehle stehen am Ende hinter „Serie“: Anzahl („zehn Bilder“), "
            "Länge („130 Worte“), „Querformat“, „Hochformat“, „quadratisch“, "
            "„sofort starten“, „los“ (auch mit Nummern). War kein Befehl gemeint: "
            "anders formulieren oder `voice_commands` in der Chat-Steuerung "
            "ausschalten."
        )

    async def _series_entry(
        self,
        body: dict,
        __user__: Optional[dict],
        emitter,
        __metadata__: Optional[dict],
        pipe_id: str,
        wf: dict,
        name: str,
        h: dict,
        prompt: str,
        flags: dict,
        pre_hints: Optional[list] = None,
    ):
        """Dispatch --serie (list phase, optionally rendering right away
        with --nowait) and --los (render a list from the chat).
        pre_hints: notes from the spoken commands (v0.15.0)."""
        hints: list[str] = list(pre_hints or [])
        if "serie" in flags and "los" in flags:
            # v0.14.1: --los next to --serie means "render right away",
            # like --nowait; a selection makes no sense for a new list
            flags = dict(flags)
            selection = str(flags.pop("los") or "").strip()
            flags["nowait"] = ""
            if selection:
                hints.append(
                    f"`--los {selection}`: Auswahl gilt nur für eine bestehende Liste "
                    "— hier wirkt `--los` wie `--nowait`"
                )
        if "nowait" in flags and "serie" not in flags:
            return (
                "`--nowait` gehört zu `--serie`, zum Beispiel:\n\n"
                "`Katze in vier Jahreszeiten, Fotostil --serie 5 --nowait`"
            )
        if not h.get("prompt"):
            return self._no_prompt_node_text(name)
        if not h.get("outputs"):
            return self._no_output_text(name)

        user = __user__ or {}
        ctx = {
            "body": body,
            "emitter": emitter,
            "metadata": __metadata__ or {},
            "user_id": user.get("id"),
            "user_valves": user.get("valves") or self.UserValves(),
            "pipe_id": pipe_id,
            "wf": wf,
            "name": name,
            "h": h,
            "defaults": self._load_defaults(user.get("id"), pipe_id),
            "hints": hints,
            "info": [],
        }
        if "serie" in flags:
            return await self._series_list_phase(ctx, prompt, flags)
        return await self._series_los_phase(ctx, flags)

    @staticmethod
    def _series_layer(flags: dict) -> dict:
        """Flags of one message without the commands (they are never
        values of a job and never saved)."""
        return {
            k: v
            for k, v in flags.items()
            if k not in SERIES_FLAGS and k not in COMMAND_FLAGS
        }

    def _layer_flags(self, base: dict, layer: dict) -> dict:
        """Lay one message's flags over a lower layer, with the same rules
        as a single image over its saved defaults: a bare flag drops the
        value for this run, LoRA name and strength merge separately."""
        bare = {k for k, v in layer.items() if not str(v).strip()}
        out = {**base, **layer}
        for k, v in layer.items():
            if k in bare:
                continue
            if re.fullmatch(r"lora\d+", k) and k in base:
                out[k] = self._merge_lora_value(base[k], v)
        for k in bare:
            out.pop(k, None)
        return out

    def _series_count(self, value, hints: list) -> int:
        maximum = max(1, int(self.valves.series_max))
        text = str(value or "").strip()
        if not text:
            n = SERIES_DEFAULT_COUNT
        elif text.isdigit():
            n = int(text)
        else:
            hints.append(
                f"`--serie {text}` ist keine Zahl — es gilt {SERIES_DEFAULT_COUNT}"
            )
            n = SERIES_DEFAULT_COUNT
        if n < 1:
            hints.append("mindestens 1 Prompt")
            n = 1
        if n > maximum:
            hints.append(
                f"{n} Prompts auf {maximum} begrenzt (Admin-Valve `series_max`)"
            )
            n = maximum
        return n

    def _series_total(self, n: int, words: int) -> int:
        """Total words of a list request when the total length hint applies
        (target length set, n x words >= series_total_hint > 0), else 0.
        (v0.15.0)"""
        threshold = int(self.valves.series_total_hint or 0)
        if words <= 0 or threshold <= 0 or n * words < threshold:
            return 0
        return n * words

    def _series_words(self, flags: dict, user_valves, hints: list) -> int:
        raw = flags.get("words")
        words = user_valves.series_words
        if raw is not None and str(raw).strip():
            text = str(raw).strip()
            try:
                words = int(float(text.replace(",", ".")))
            except ValueError:
                hints.append(
                    f"`--words {text}` ist keine Zahl — es gilt der Wert aus der "
                    "Chat-Steuerung"
                )
        if words < 0:
            words = 0
        if words > SERIES_WORDS_MAX:
            hints.append(f"Länge {words} Wörter auf {SERIES_WORDS_MAX} begrenzt")
            words = SERIES_WORDS_MAX
        return words

    def _series_match_ar(self, value: str, h: dict, options_full: list):
        """Map a user-given ratio to what the workflow takes: the full
        ResolutionSelector entry, or W:H for plain width/height nodes."""
        value = str(value).strip()
        if h.get("resolution"):
            for o in options_full:
                if o == value or o.split(" ")[0] == value:
                    return o
            return None
        if h.get("dimension_nodes"):
            return value if self._aspect(value) else None
        return None

    async def _series_ar_plan(
        self, h: dict, flags: dict, ar_from_msg: bool, user_valves, images_in: list
    ) -> dict:
        """Who decides the format of a series: --ar > input image > user
        valve > the LLM per prompt > workflow file. A fixed format is named
        once in the list header and the LLM is not asked for one."""
        notes: list[str] = []
        base = (await self._comfy_overview())["base"]
        options_full: list[str] = []
        short_to_full: dict = {}
        if h.get("resolution"):
            try:
                timeout = aiohttp.ClientTimeout(total=20)
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    options_full = await self._resolution_options(session, base)
            except Exception:
                options_full = []
            for o in options_full:
                short = o.split(" ")[0]
                if self._aspect(short) and short not in short_to_full:
                    short_to_full[short] = o
            if not options_full:
                notes.append(
                    "Formatliste des ResolutionSelectors nicht erhalten (ComfyUI "
                    "erreichbar?) — Format wie im Workflow"
                )
        elif h.get("dimension_nodes"):
            for part in re.split(r"[,;]", self.valves.series_ar_options or ""):
                short = part.strip()
                if short and self._aspect(short) and short not in short_to_full:
                    short_to_full[short] = short
        settable = bool(short_to_full) or bool(
            h.get("dimension_nodes") and not h.get("resolution")
        )

        def fixed(value_full: str, display: str, source: str, short: str) -> dict:
            # source: long form for the list header; short (v0.14.1): the
            # label in "Format 1:1 (User-Valve)" above and below the images
            return {
                "mode": "fixed",
                "value_full": value_full,
                "display": display,
                "source": source,
                "short": short,
                "short_to_full": short_to_full,
                "notes": notes,
            }

        workflow_plan = {
            "mode": "workflow",
            "value_full": "",
            "display": "",
            "source": "",
            "short": "",
            "short_to_full": short_to_full,
            "notes": notes,
        }
        if not settable:
            return workflow_plan

        # 1. --ar (message or saved default)
        ar = str(flags.get("ar", "") or "").strip()
        if ar:
            full = self._series_match_ar(ar, h, options_full)
            if full:
                return fixed(
                    full,
                    full.split(" ")[0],
                    "--ar" if ar_from_msg else "gespeicherte Vorgabe",
                    "--ar" if ar_from_msg else "Vorgabe",
                )
            notes.append(f"`--ar {ar}`: Format unbekannt — ignoriert")

        # 2. input image (same switches as the single image)
        auto_ar = self.valves.auto_ar_from_image and user_valves.auto_ar
        if "arauto" in flags:
            auto_ar = self._coerce(flags["arauto"], True)
        if auto_ar and h.get("image") and images_in:
            size = self._image_size(images_in[0][0])
            if not size:
                notes.append("Format aus Bild: Bildgröße nicht lesbar")
            else:
                w, hh = size
                source = f"Bild-Input (aus Bild {w}x{hh})"
                if h.get("resolution"):
                    chosen = (
                        self._nearest_ratio_option(options_full, w, hh)
                        if options_full
                        else None
                    )
                    if chosen:
                        return fixed(chosen, chosen.split(" ")[0], source, "Bild-Input")
                else:
                    g = math.gcd(w, hh) or 1
                    return fixed(
                        f"{w}:{hh}", f"{w // g}:{hh // g}", source, "Bild-Input"
                    )

        # 3. user valve
        uv = str(user_valves.aspect_ratio or "").strip()
        if uv:
            full = self._series_match_ar(uv, h, options_full)
            if full:
                return fixed(full, full.split(" ")[0], "User-Valve", "User-Valve")
            notes.append(f"User-Valve `aspect_ratio` {uv}: Format unbekannt — ignoriert")

        # 4. the LLM chooses per prompt
        if short_to_full:
            return {
                "mode": "llm",
                "value_full": "",
                "display": "",
                "source": "LLM",
                "short": "LLM",
                "short_to_full": short_to_full,
                "notes": notes,
            }
        return workflow_plan

    @staticmethod
    def _series_format_header(plan: dict) -> str:
        if plan["mode"] == "fixed":
            return f"Format: {plan['display']}, fixiert über {plan['source']}"
        if plan["mode"] == "llm":
            return "Format: je Prompt vom LLM gewählt"
        return "Format: wie im Workflow"

    async def _series_list_phase(self, ctx: dict, prompt: str, flags: dict):
        """--serie: let the prompt LLM write the list; with --nowait render
        it right away."""
        v = self.valves
        hints, info = ctx["hints"], ctx["info"]
        user_valves = ctx["user_valves"]
        h = ctx["h"]
        model = v.series_model.strip()
        if not model:
            return (
                "**Serienmodus nicht verfügbar:** in den Admin-Valves ist kein "
                "`series_model` gesetzt."
            )
        vorgabe = " ".join(prompt.split())
        if not vorgabe:
            return (
                "Für eine Serie fehlt die Vorgabe. Der Text steht **vor** den Kürzeln, "
                "zum Beispiel:\n\n`Katze in vier Jahreszeiten, Fotostil --serie 10`"
            )
        images_in = self._extract_images(ctx["body"])
        # v0.14.1: a workflow with image input needs its image before any
        # prompt is written - otherwise the LLM writes about nothing
        if h.get("image") and not images_in:
            return self._needs_image_text(ctx["name"])
        # v0.16.0: a series takes exactly one photo
        if h.get("image") and len(images_in) > 1:
            return self._series_one_image_text(len(images_in))

        n = self._series_count(flags.get("serie", ""), hints)
        nowait = "nowait" in flags
        layer = self._series_layer(flags)
        eff = self._layer_flags(ctx["defaults"], layer)
        eff, checks = self._check_series_values(eff)
        hints.extend(checks)
        words = self._series_words(eff, user_valves, hints)
        eff.pop("words", None)
        bildart = eff.pop("bildart", None)
        if bildart and not h.get("image"):
            hints.append(
                "`--bildart` wird ignoriert — dieser Workflow hat keinen Bildeingang"
            )
            bildart = None

        system_prompt, had_memory, had_summary = self._system_prompt(ctx["body"])
        if had_memory:
            info.append("Gedächtnis-Block aus dem Systemprompt entfernt")
        if had_summary:
            info.append(
                "Chat-Zusammenfassung (Context Compaction) aus dem Systemprompt entfernt"
            )
        if system_prompt:
            info.append("Systemprompt als feste Vorgabe an das Prompt-Modell übergeben")

        plan = await self._series_ar_plan(
            h,
            eff,
            bool(str(layer.get("ar", "")).strip()),
            user_valves,
            images_in,
        )
        hints.extend(plan["notes"])
        ar_options = list(plan["short_to_full"]) if plan["mode"] == "llm" else None

        # --- Image for the prompt LLM (v0.14.1) ---
        system_text = v.series_system
        llm_image = None
        used_bildart = None
        if h.get("image"):
            used_bildart = bildart or BILDART_VALUES[0]
            system_text = (
                v.series_system_control
                if used_bildart == "control"
                else v.series_system_edit
            )
            await self._emit(
                ctx["emitter"], "Serie: Bildfähigkeit des Prompt-Modells wird geprüft ..."
            )
            vision, detail = await self._series_vision_check()
            if vision is False:
                return (
                    f"**Das Prompt-Modell `{model}` kann keine Bilder verarbeiten.**\n\n"
                    "Für Serien mit einem Bild-Workflow in der Admin-Valve "
                    "`series_model` ein Modell mit Bildverarbeitung eintragen."
                )
            if vision is None:
                hints.append(
                    f"Bildfähigkeit von `{model}` nicht prüfbar ({detail}) — "
                    "das Bild geht trotzdem mit"
                )
            llm_image, image_note = self._series_llm_image(images_in[0][0])
            if image_note:
                info.append(image_note)
        elif images_in:
            info.append(
                "Bild angehängt, aber dieser Workflow hat keinen Bildeingang — "
                "es geht nicht an das Prompt-Modell"
            )

        await self._emit(ctx["emitter"], "Serie: Prompts werden erstellt ...")
        items, err, gen_notes = await self._series_generate(
            ctx["emitter"],
            vorgabe,
            n,
            words,
            system_prompt,
            ar_options,
            system_text,
            llm_image,
        )
        if err:
            return err
        hints.extend(gen_notes)
        info.append(f"Prompt-Modell: {model}")
        total = self._series_total(n, words)
        if total:  # v0.15.0
            info.append(
                f"Gesamtlängen-Zusatz an das Prompt-Modell (~{total:,} Wörter)".replace(
                    ",", "."
                )
            )

        list_block = self._series_list_block(
            ctx["name"], items, plan, words, vorgabe, nowait, used_bildart
        )
        if not nowait:
            out = list_block
            if hints:
                out += "\n\n*Hinweise: " + " · ".join(hints) + "*"
            if user_valves.show_prompt and info:
                out += "\n\n---\n\n*" + " · ".join(info) + "*"
            return out

        entries = [
            (i, it["prompt"], it.get("ar")) for i, it in enumerate(items, start=1)
        ]
        return await self._series_prepare_render(
            ctx, entries, eff, images_in, plan, list_block
        )

    async def _series_vision_check(self):
        """Ask Ollama (via ollama_url, i.e. through Alpaka) whether
        series_model can process images. Returns (True|False|None, detail);
        None = could not be checked. No read timeout, like the prompt
        request itself. (v0.14.1)"""
        url = self.valves.ollama_url.rstrip("/") + "/api/show"
        timeout = aiohttp.ClientTimeout(total=None, connect=10, sock_read=None)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    url, json={"model": self.valves.series_model.strip()}
                ) as resp:
                    if resp.status != 200:
                        return None, f"HTTP {resp.status}"
                    data = await resp.json(content_type=None)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            return None, f"{type(e).__name__}: {e}"
        caps = data.get("capabilities") if isinstance(data, dict) else None
        if not isinstance(caps, list):
            return None, "keine Angabe zu capabilities"
        return "vision" in caps, None

    @staticmethod
    def _series_llm_image(raw: bytes):
        """The input image as base64 for the prompt LLM. Images whose
        longest side exceeds SERIES_IMAGE_MAX are scaled down and sent as
        JPEG (quality 90) with the EXIF orientation applied; smaller ones go
        unchanged; without Pillow the original goes. Returns (b64, note).
        (v0.14.1)"""
        try:
            import io as _io

            from PIL import Image as _Image
            from PIL import ImageOps as _ImageOps
        except Exception:
            return (
                base64.b64encode(raw).decode(),
                "Bild unverkleinert an das Prompt-Modell (Pillow fehlt)",
            )
        try:
            with _Image.open(_io.BytesIO(raw)) as original:
                w, hh = original.size
                if max(w, hh) <= SERIES_IMAGE_MAX:
                    return base64.b64encode(raw).decode(), None
                if original.format == "JPEG":
                    # decode at a reduced scale - cheap even for 200 MP photos
                    original.draft("RGB", (SERIES_IMAGE_MAX, SERIES_IMAGE_MAX))
                im = _ImageOps.exif_transpose(original).convert("RGB")
                im.thumbnail((SERIES_IMAGE_MAX, SERIES_IMAGE_MAX), _Image.LANCZOS)
                buf = _io.BytesIO()
                im.save(buf, format="JPEG", quality=90)
                return (
                    base64.b64encode(buf.getvalue()).decode(),
                    f"Bild für das Prompt-Modell verkleinert ({w}x{hh} → "
                    f"{im.size[0]}x{im.size[1]})",
                )
        except Exception as e:
            return (
                base64.b64encode(raw).decode(),
                f"Bild unverkleinert an das Prompt-Modell ({type(e).__name__})",
            )

    def _series_list_block(
        self,
        name: str,
        items: list,
        plan: dict,
        words: int,
        vorgabe: str,
        nowait: bool,
        bildart: Optional[str] = None,
    ) -> str:
        avg = round(sum(len(it["prompt"].split()) for it in items) / len(items))
        length = (
            f"Länge: ~{words} Wörter (Ø {avg})" if words > 0 else f"Länge: Ø {avg} Wörter"
        )
        head = (
            f"{LIST_HEADER} · {name} · {len(items)} Prompts · "
            f"{self._series_format_header(plan)} · {length}"
        )
        if bildart:  # v0.14.1: only when an image went to the prompt LLM
            head += f" · Bildart: {bildart}"
        lines = [head, "", f"Vorgabe: {vorgabe}", ""]
        for i, it in enumerate(items, start=1):
            tag = f"[{it['ar']}] " if plan["mode"] == "llm" and it.get("ar") else ""
            lines.append(f"{i}. {tag}{it['prompt']}")
        lines.append("")
        if nowait:
            lines.append(
                "Läuft sofort (`--nowait`). Später erneut rendern: `--los` bzw. "
                "`--los 1,3,7` – auch nach Bearbeiten der Liste."
            )
        else:
            lines.append(
                "Starten mit `--los`, Auswahl mit `--los 1,3,7`. Die Liste lässt sich "
                "vorher über die Bearbeiten-Funktion ändern – es gilt der bearbeitete Stand."
            )
        return "\n".join(lines)

    async def _series_generate(
        self,
        emitter,
        vorgabe: str,
        n: int,
        words: int,
        fixed: str,
        ar_options: Optional[list],
        system_text: Optional[str] = None,
        image_b64: Optional[str] = None,
    ):
        """Ask the prompt LLM (via ollama_url, i.e. through Alpaka's normal
        queue - no GPU slot) for n prompts as JSON, streamed for the
        progress display. Returns (items, error text, notes).
        v0.14.1: system_text (series_system or the edit/control text for
        image workflows), image_b64 (input image for the LLM) and the
        format ban appended to every request."""
        v = self.valves
        url = v.ollama_url.rstrip("/") + "/api/generate"
        item_props: dict = {"prompt": {"type": "string"}}
        required = ["prompt"]
        if ar_options:
            item_props["ar"] = {"type": "string", "enum": list(ar_options)}
            required.append("ar")
        schema = {
            "type": "object",
            "properties": {
                "prompts": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": item_props,
                        "required": required,
                    },
                    # v0.15.1: exactly n entries - Ollama's grammar enforces
                    # it, otherwise models stop early on long lists
                    "minItems": n,
                    "maxItems": n,
                }
            },
            "required": ["prompts"],
        }
        parts = [f"Brief: {vorgabe}", f"Number of prompts: {n}"]
        if words > 0:
            parts.append(f"Each prompt should be about {words} words long.")
            total = self._series_total(n, words)
            if total:  # v0.15.0
                parts.append(
                    SERIES_TOTAL_HINT.format(
                        total=total,
                        n=n,
                        prompts="prompt" if n == 1 else "prompts",
                        words=words,
                    )
                )
        parts.append(SERIES_FORMAT_BAN)
        if fixed:
            parts.append(f"Fixed requirements for every prompt: {fixed}")
        if ar_options:
            parts.append("Allowed aspect ratios: " + ", ".join(ar_options))
        user_text = "\n".join(parts)

        system_text = system_text or v.series_system
        base = {
            "model": v.series_model.strip(),
            "stream": True,
            "keep_alive": v.series_keep_alive,
            "format": schema,
        }
        if image_b64:
            base["images"] = [image_b64]
        # v0.16.1: own tag so that the queue position can be found in
        # Alpaka's /proxy/status (Alpaka strips it before Ollama)
        queue_tag = None
        if v.use_alpaka_proxy:
            queue_tag = "comfy-serie-" + "".join(
                random.choice("0123456789abcdef") for _ in range(12)
            )
            base[ALPAKA_TAG_FIELD] = queue_tag
        if v.series_num_ctx and v.series_num_ctx > 0:
            base["options"] = {"num_ctx": int(v.series_num_ctx)}
        # Thinking stays off, as in the translation; what happens when an
        # attempt fails: see _LlmAttempts (v0.20.0).
        plan = _LlmAttempts("an das Prompt-Modell", "das Prompt-Modell")
        # No read timeout: without a slot the request waits in Alpaka's
        # queue, and nothing arrives until it is dispatched. The stop
        # button closes the connection.
        timeout = aiohttp.ClientTimeout(total=None, connect=10, sock_read=None)
        truncated_text = (
            "**Antwort abgeschnitten** – das Prompt-Modell hat vor dem Ende aufgehört. "
            "Länge (`--words`) oder Anzahl verringern – oder die Admin-Valve "
            "`series_num_ctx` erhöhen."
        )
        async with aiohttp.ClientSession(timeout=timeout) as session:
            for _ in range(6):  # the plan ends earlier, the bound is a safety net
                payload = plan.payload(base, user_text, system_text)
                label = plan.label("Serie")
                if plan.round > 1:
                    await self._emit(emitter, f"{label}: Prompts werden erstellt ...")
                try:
                    text, done_reason, finished, err = await self._series_stream(
                        session, url, payload, emitter, queue_tag, label
                    )
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    err = f"{type(e).__name__}: {e}".rstrip(": ")
                if err:
                    if await plan.failed(err):
                        continue
                    break
                if done_reason == "length":
                    return None, truncated_text, []
                text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
                items, notes, parse_err = self._series_parse_llm(text, n, ar_options)
                if parse_err:
                    if not finished:
                        return None, truncated_text, []
                    if plan.unusable(parse_err):
                        continue
                    break
                return items, None, plan.notes + notes
        last_err = _short_reason(plan.last_err or "unbekannter Fehler", 300)
        again = f", auch nicht im {plan.round}. Anlauf" if plan.round > 1 else ""
        return (
            None,
            f"**Prompt-Liste konnte nicht erzeugt werden**{again} ({last_err}).\n\n"
            f"Antwortet das Modell `{v.series_model.strip()}` unter `{v.ollama_url}`?",
            [],
        )

    async def _series_stream(
        self,
        session,
        url: str,
        payload: dict,
        emitter,
        queue_tag: Optional[str] = None,
        label: str = "Serie",
    ):
        """One streamed /api/generate call. Returns (text, done_reason,
        finished, error). The status line shows a rough word count every
        1.5 s (JSON keys count as words too - hence the '~').
        v0.16.1: with queue_tag, a ticker shows the Alpaka queue position
        until the first word (or the thinking phase) arrives.
        v0.20.0: label starts every status line ("Serie", after a failed
        attempt "Serie (2. Anlauf)")."""
        ticker = None
        if queue_tag:
            ticker = asyncio.create_task(
                self._series_queue_ticker(queue_tag, emitter, label)
            )
        try:
            return await self._series_stream_inner(
                session, url, payload, emitter, ticker, label
            )
        finally:
            if ticker is not None:
                ticker.cancel()

    async def _series_queue_ticker(self, tag: str, emitter, label: str = "Serie"):
        """v0.16.1: poll /proxy/status and show the usual queue/phase
        text of the Ollama-Status filter for the list request. Runs until
        it is cancelled (first word, thinking, end of the request)."""
        last = None
        try:
            while True:
                st, err = await self._proxy_get("/proxy/status", timeout_s=3)
                if st and not err:
                    text = self._alpaka_wait_text(tag, st)
                    if text and text != last:
                        last = text
                        await self._emit(emitter, f"{label}: {text}")
                await asyncio.sleep(1.5)
        except asyncio.CancelledError:
            pass
        except Exception:
            pass  # display only - never disturbs the request

    def _alpaka_wait_text(self, tag: str, st: dict) -> Optional[str]:
        """Own tag waiting -> queue text, own tag dispatched -> phase
        text, otherwise None (keep the current line)."""
        queue = st.get("queue") or []
        mine = next((q for q in queue if q.get("tag") == tag), None)
        if mine is not None:
            return self._alpaka_queue_text(mine, st)
        inflight = st.get("inflight") or {}
        if inflight.get("tag") == tag:
            entry = (st.get("models") or {}).get(inflight.get("model"))
            return self._alpaka_phase_text(entry)
        return None

    @staticmethod
    def _alpaka_image_units(st: dict, ahead: list):
        """Copy of Filter._image_units (Ollama-Status v0.15.0): the
        image work in front of a request, in units.

        Running: Alpaka v5.5+ lists ALL running image slots in "slots"
        (one per ComfyUI instance); "inflight" names only the oldest.
        Slots that share a tag belong to one request of the pipe. Such
        a unit is a SERIES if it holds several slots or reports more
        than one job (Alpaka v5.6+: jobs_total / jobs_done), otherwise
        a single image job. Older proxies: at most one job, read from
        inflight.
        Waiting: queue entries with kind "image"; one that belongs to a
        running series (its request for a further slot) is not counted
        again, one with jobs_total > 1 is a waiting series.

        Returns (run_img, run_series, wait_img, wait_series):
        run_series is a list of (left, total), wait_series a list of
        totals - None where the proxy or the pipe does not say."""

        def number(value):
            ok = isinstance(value, int) and not isinstance(value, bool)
            return value if ok and value >= 0 else None

        inflight = st.get("inflight") or {}
        slots = st.get("slots")
        run_img = 0
        run_series: list = []
        running_tags: set = set()
        if isinstance(slots, list):
            groups: dict = {}
            for i, slot in enumerate(slots):
                if not isinstance(slot, dict):
                    continue
                tag = slot.get("tag")
                groups.setdefault(tag if tag else f"#{i}", []).append(slot)
                if tag:
                    running_tags.add(tag)
            for members in groups.values():
                totals = [number(m.get("jobs_total")) for m in members]
                dones = [number(m.get("jobs_done")) for m in members]
                totals = [t for t in totals if t is not None]
                dones = [d for d in dones if d is not None]
                total = max(totals) if totals else None
                done = max(dones) if dones else None
                if len(members) > 1 or (total or 0) > 1:
                    left = total - done if (total is not None and done is not None) else None
                    run_series.append((left, total))
                else:
                    run_img += 1
        elif inflight.get("kind") == "image":
            run_img = 1

        wait_img = 0
        wait_series: list = []
        seen: set = set()
        for q in ahead:
            if q.get("kind") != "image":
                continue
            tag = q.get("tag")
            if tag and (tag in running_tags or tag in seen):
                continue  # a further slot for a unit already counted
            if tag:
                seen.add(tag)
            total = number(q.get("jobs_total"))
            if (total or 0) > 1:
                wait_series.append(total)
            else:
                wait_img += 1
        return run_img, run_series, wait_img, wait_series

    @staticmethod
    def _alpaka_queue_text(mine: dict, st: dict) -> str:
        """Copy of Filter._queue_text (Ollama-Status v0.15.0)."""
        pos = int(mine.get("position") or 0)
        guaranteed = bool(mine.get("guaranteed"))
        inflight = st.get("inflight") or {}
        running_models = st.get("models") or {}
        running_is_task = bool(inflight.get("task"))
        # v0.13.1: split the entries ahead of ours into requests,
        # helper tasks (queue[].task, proxy v4.7+) and image jobs
        # (queue[].kind, proxy v5.3+).
        queue = st.get("queue") or []
        ahead = [q for q in queue if int(q.get("position") or 0) < pos]
        # v0.14.0: GPU slots of the ComfyUI pipe carry kind "image".
        # v0.15.0: several of them can run at once, and the slots of
        # one image series count as one unit (see _image_units).
        run_img, run_series, wait_img, wait_series = Pipe._alpaka_image_units(st, ahead)
        img_ahead = sum(1 for q in ahead if q.get("kind") == "image")
        wait_task = sum(1 for q in ahead if q.get("task") and q.get("kind") != "image")
        wait_req = len(ahead) - wait_task - img_ahead
        # A request at Ollama: chat mode and image mode exclude each
        # other, so this is 0 while image slots are running.
        inflight_is_img = inflight.get("kind") == "image"
        run_other = 1 if (not inflight_is_img and (inflight or running_models)) else 0
        if run_img or run_series:
            run_other = 0
        running = run_other + run_img + len(run_series)
        waiting_total = wait_req + wait_task + wait_img + len(wait_series)

        # v0.13.0: count the running ones too.
        if running == 0 and waiting_total == 0:
            text = "Deine Anfrage ist als Nächstes dran"
            if guaranteed:
                text += " (garantierter Platz)"
            return text + " ..."

        def group(run_here: int, wait: int, noun_sg: str, noun_pl: str, masc: bool = False):
            # masc: "der Bildauftrag" needs -er endings in the singular
            parts = []
            if run_here:
                adj = "laufender" if (masc and run_here == 1) else "laufende"
                parts.append(f"{run_here} {adj}")
            if wait:
                adj = "wartender" if (masc and wait == 1) else "wartende"
                parts.append(f"{wait} {adj}")
            if not parts:
                return None
            # the noun follows the number right in front of it
            noun = noun_pl if ((wait or run_here) > 1) else noun_sg
            return " und ".join(parts) + " " + noun

        run_plain = run_other if not running_is_task else 0
        run_task = run_other if running_is_task else 0

        if run_series or wait_series:
            # v0.15.0: an image series is in front of us. One part per
            # kind, running before waiting; the series say how many
            # images are still to come where Alpaka (v5.6+) knows it.
            def bilder(n: int) -> str:
                return f"{n} Bild" if n == 1 else f"{n} Bilder"

            lefts = [left for left, _ in run_series]
            only_one = len(run_series) == 1 and running == 1 and waiting_total == 0
            parts = []
            if len(run_series) == 1:
                left, total = run_series[0]
                detail = ""
                if left is not None and left > 0:
                    detail = (
                        f" (noch {left} von {total} Bildern)"
                        if only_one
                        else f" (noch {bilder(left)})"
                    )
                elif left is None and total:
                    detail = f" ({bilder(total)})"
                parts.append(f"1 laufende Bildserie{detail}")
            elif run_series:
                detail = ""
                if all(left is not None for left in lefts) and sum(lefts) > 0:
                    detail = f" (noch {bilder(sum(lefts))})"
                parts.append(f"{len(run_series)} laufende Bildserien{detail}")
            for g in (
                group(run_img, 0, "Bildauftrag", "Bildaufträge", masc=True),
                group(run_plain, 0, "Anfrage", "Anfragen"),
                group(run_task, 0, "Hilfsaufgabe", "Hilfsaufgaben"),
                group(0, wait_req, "Anfrage", "Anfragen"),
                group(0, wait_task, "Hilfsaufgabe", "Hilfsaufgaben"),
                group(0, wait_img, "Bildauftrag", "Bildaufträge", masc=True),
            ):
                if g:
                    parts.append(g)
            if len(wait_series) == 1:
                detail = f" ({bilder(wait_series[0])})" if wait_series[0] else ""
                parts.append(f"1 wartende Bildserie{detail}")
            elif wait_series:
                detail = ""
                if all(wait_series):
                    detail = f" ({bilder(sum(wait_series))})"
                parts.append(f"{len(wait_series)} wartende Bildserien{detail}")
            if only_one:
                text = (
                    "Warteschlange: vor deiner Anfrage läuft noch eine Bildserie"
                    + parts[0][len("1 laufende Bildserie"):]
                )
            else:
                joined = parts[0] if len(parts) == 1 else (
                    ", ".join(parts[:-1]) + " und " + parts[-1]
                )
                last = parts[-1]
                tail = (
                    "vor deiner"
                    if last.endswith(("Anfrage", "Anfragen"))
                    else "vor deiner Anfrage"
                )
                text = f"Warteschlange: {joined} {tail}"
        else:
            g_req = group(run_plain, wait_req, "Anfrage", "Anfragen")
            g_task = group(run_task, wait_task, "Hilfsaufgabe", "Hilfsaufgaben")
            g_img = group(run_img, wait_img, "Bildauftrag", "Bildaufträge", masc=True)
            groups = [g for g in (g_req, g_task, g_img) if g]
            if len(groups) > 1:
                # v0.13.2: compact form once the groups mix
                task_total = wait_task + run_task
                img_total = wait_img + run_img
                bits = []
                if running:
                    bits.append(f"{running} laufend")
                if waiting_total:
                    bits.append(f"{waiting_total} wartend")
                davon = []
                if task_total:
                    davon.append(
                        f"{task_total} Hilfsaufgabe{'n' if task_total != 1 else ''}"
                    )
                if img_total:
                    davon.append(
                        f"{img_total} Bildauftr" + ("äge" if img_total != 1 else "ag")
                    )
                text = f"Warteschlange: {', '.join(bits)}"
                if davon:
                    text += f" (davon {', '.join(davon)})"
            else:
                tail = "vor deiner" if groups[-1] is g_req else "vor deiner Anfrage"
                text = f"Warteschlange: noch {groups[0]} {tail}"

        # Suffix for the running one — exactly ONE of loading hint and
        # helper-task plain text. v0.14.0: while the model is loading,
        # the loading hint wins; once loaded, the plain text takes over
        # (the v0.13.2 cap swallowed loading phases entirely).
        if running:
            task = inflight.get("task")
            entry = running_models.get(inflight.get("model")) if inflight else None
            if entry is None and running_models:
                entry = next(iter(running_models.values()))
            loading = bool(entry) and entry.get("state") == "loading"
            if loading:
                text += " (Modell wird geladen)"
            elif task:
                label = ALPAKA_TASK_LABELS.get(
                    task, f"erledigt gerade noch eine Hilfsaufgabe ({task})"
                )
                text += f" — OWUI {label}"
        if guaranteed:
            text += " — garantierter Platz gesichert"
        return text + " ..."

    @staticmethod
    def _alpaka_phase_text(entry: Optional[dict]) -> str:
        """Copy of Filter._phase_text (Ollama-Status v0.15.0)."""
        state = (entry or {}).get("state")
        if state == "loading":
            return ALPAKA_MSG_LOADING
        if state == "dispatched":
            return ALPAKA_MSG_DISPATCHED
        if state == "thinking":
            return ALPAKA_MSG_THINKING
        return ALPAKA_MSG_GENERATING

    async def _series_stream_inner(
        self, session, url: str, payload: dict, emitter, ticker, label: str = "Serie"
    ):
        """The streaming loop of _series_stream; stops the queue ticker as
        soon as the model answers (v0.16.1)."""
        async with session.post(url, json=payload) as resp:
            if resp.status != 200:
                # v0.20.0: Ollama's own message, in full - the cause of a
                # crashed runner stands at its end (was cut at 300 before)
                detail = _ollama_error(await resp.text())
                return "", None, False, f"HTTP {resp.status} {detail}".strip()
            chunks: list[str] = []
            done_reason = None
            finished = False
            thinking = False
            last_emit = 0.0
            async for raw_line in resp.content:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if obj.get("error"):
                    return "".join(chunks), None, False, _ollama_error(obj["error"])
                piece = obj.get("response") or ""
                if piece:
                    chunks.append(piece)
                if obj.get("thinking"):
                    thinking = True
                if ticker is not None and (chunks or thinking):
                    # the model answers - the word count takes over
                    ticker.cancel()
                    ticker = None
                if obj.get("done"):
                    finished = True
                    done_reason = obj.get("done_reason")
                    break
                now = time.monotonic()
                if now - last_emit >= 1.5:
                    last_emit = now
                    if chunks:
                        count = len("".join(chunks).split())
                        await self._emit(
                            emitter,
                            f"{label}: Prompts werden erstellt ... ~"
                            f"{count:,}".replace(",", ".") + " Wörter",
                        )
                    elif thinking:
                        await self._emit(emitter, f"{label}: Prompt-Modell denkt nach ...")
            return "".join(chunks), done_reason, finished, None

    @staticmethod
    def _series_parse_llm(text: str, n: int, ar_options: Optional[list]):
        """Turn the LLM's JSON into list items. Returns (items, notes, error)."""
        data = None
        try:
            data = json.loads(text)
        except Exception:
            start, end = text.find("{"), text.rfind("}")
            if 0 <= start < end:
                try:
                    data = json.loads(text[start : end + 1])
                except Exception:
                    data = None
        if data is None:
            return None, [], "kein gültiges JSON"
        raw_items = data.get("prompts") if isinstance(data, dict) else data
        if not isinstance(raw_items, list):
            return None, [], "JSON ohne Liste 'prompts'"
        items: list[dict] = []
        bad_ar: list[int] = []
        for entry in raw_items:
            ar = None
            if isinstance(entry, str):
                text_value = entry
            elif isinstance(entry, dict):
                text_value = entry.get("prompt") or entry.get("text") or ""
                ar = entry.get("ar")
            else:
                continue
            text_value = " ".join(str(text_value).split())
            text_value = re.sub(r"^\d+[.)]\s+", "", text_value)
            if not text_value:
                continue
            if ar_options:
                ar = str(ar or "").strip()
                if ar not in ar_options:
                    bad_ar.append(len(items) + 1)
                    ar = None
            else:
                ar = None
            items.append({"prompt": text_value, "ar": ar})
        if not items:
            return None, [], "keine Prompts in der Antwort"
        notes: list[str] = []
        if len(items) > n:
            items = items[:n]
            bad_ar = [b for b in bad_ar if b <= n]
        elif len(items) < n:
            notes.append(f"das Prompt-Modell hat nur {len(items)} von {n} Prompts geliefert")
        if bad_ar:
            notes.append(
                "ungültiges Format bei Nr. "
                + ", ".join(str(b) for b in bad_ar)
                + " — dort gilt das Workflow-Format"
            )
        return items, notes, None

    @staticmethod
    def _series_parse_list(text: str):
        """Read the visible (possibly edited) list: the lines after the
        header of the form 'N. [ratio] text' or 'N. text'. Numbers are taken
        from the text, not recounted. Returns (entries, notes)."""
        lines = text.splitlines()
        start = next(
            (i for i, line in enumerate(lines) if line.lstrip().startswith(LIST_HEADER)),
            None,
        )
        if start is None:
            return [], []
        entries: list[tuple] = []
        seen: set = set()
        dup: list[int] = []
        collecting = False
        for line in lines[start + 1 :]:
            if not line.strip():
                continue
            m = LIST_LINE_RE.match(line)
            if m:
                collecting = True
                num = int(m.group(1))
                ratio = (m.group(2) or "").strip() or None
                text_value = " ".join(m.group(3).split())
                if num in seen:
                    dup.append(num)
                    continue
                seen.add(num)
                entries.append((num, text_value, ratio))
            elif collecting:
                break
        notes = []
        if dup:
            notes.append(
                "doppelte Nummer(n) in der Liste: "
                + ", ".join(str(d) for d in dup)
                + " — jeweils die erste gilt"
            )
        return entries, notes

    @staticmethod
    def _series_selection(value, numbers: list):
        """--los 1,3,7 -> the chosen numbers in the given order."""
        text = str(value or "").strip()
        if not text:
            return list(numbers), []
        chosen: list[int] = []
        notes: list[str] = []
        bad, unknown, dup = [], [], []
        for token in [t for t in re.split(r"[,;\s]+", text) if t]:
            if not token.isdigit():
                bad.append(token)
                continue
            k = int(token)
            if k not in numbers:
                unknown.append(k)
            elif k in chosen:
                dup.append(k)
            else:
                chosen.append(k)
        if bad:
            notes.append(
                "nicht verstanden: "
                + ", ".join(bad)
                + " (nur Einzelnummern mit Komma, keine Bereiche)"
            )
        if unknown:
            notes.append(
                "nicht in der Liste: Nr. " + ", ".join(str(u) for u in unknown)
            )
        if dup:
            notes.append("doppelt genannt: Nr. " + ", ".join(str(d) for d in dup))
        return chosen, notes

    async def _series_los_phase(self, ctx: dict, flags: dict):
        """--los: find the latest list in the chat and render it (or a
        selection of it)."""
        hints = ctx["hints"]
        messages = ctx["body"].get("messages") or []
        list_index, list_text = None, ""
        for i in range(len(messages) - 2, -1, -1):
            msg = messages[i]
            if msg.get("role") != "assistant":
                continue
            text = self._message_text(msg)
            if any(line.lstrip().startswith(LIST_HEADER) for line in text.splitlines()):
                list_index, list_text = i, text
                break
        if list_index is None:
            return "Keine Prompt-Liste im Chat gefunden – zuerst `--serie` senden."
        entries_all, parse_notes = self._series_parse_list(list_text)
        hints.extend(parse_notes)
        if not entries_all:
            return (
                "In der letzten Prompt-Liste stehen keine lesbaren Prompt-Zeilen "
                "(Form: `1. [16:9] Text` bzw. `1. Text`, eine Zeile je Prompt)."
            )
        numbers = [e[0] for e in entries_all]
        chosen, sel_notes = self._series_selection(flags.get("los", ""), numbers)
        hints.extend(sel_notes)
        if not chosen:
            return "Keine der genannten Nummern steht in der Liste." + (
                "\n\n*Hinweise: " + " · ".join(hints) + "*" if hints else ""
            )
        by_num = {e[0]: e for e in entries_all}
        entries = [by_num[k] for k in chosen]

        # The --serie message: the user message right before the list
        serie_msg = None
        for j in range(list_index - 1, -1, -1):
            if messages[j].get("role") == "user":
                serie_msg = messages[j]
                break
        serie_flags: dict = {}
        if serie_msg is not None:
            _p, serie_flags = self._parse_flags(
                _strip_wrappers(self._message_text(serie_msg))
            )
            # v0.15.0: a dictated --serie message carries its flags as
            # spoken commands - read them the same way (no stop here)
            if getattr(ctx["user_valves"], "voice_commands", False):
                voice = _voice_parse(_p)
                if voice is not None and not voice["unknown"]:
                    for key, value in voice["flags"].items():
                        serie_flags.setdefault(key, value)
        serie_layer = self._series_layer(serie_flags)
        los_layer = self._series_layer(flags)
        serie_layer.pop("words", None)
        serie_layer.pop("bildart", None)
        if "words" in los_layer:
            los_layer.pop("words")
            hints.append("`--words` wirkt nur beim Erzeugen der Liste")
        if "bildart" in los_layer:  # v0.14.1
            los_layer.pop("bildart")
            hints.append("`--bildart` wirkt nur beim Erzeugen der Liste")
        eff = self._layer_flags(
            self._layer_flags(ctx["defaults"], serie_layer), los_layer
        )
        ar_from_msg = any(
            str(layer.get("ar", "")).strip() for layer in (serie_layer, los_layer)
        )

        # Input image: the one attached to --los wins, else the one from
        # the --serie message (Open WebUI resends it as base64)
        images_in = self._extract_images(ctx["body"])
        image_msg = None
        if not images_in and serie_msg is not None:
            images_in = self._images_from_message(serie_msg)
            if images_in:
                image_msg = serie_msg
        # v0.16.0: a series takes exactly one photo
        if ctx["h"].get("image") and len(images_in) > 1:
            return self._series_one_image_text(len(images_in))

        plan = await self._series_ar_plan(
            ctx["h"], eff, ar_from_msg, ctx["user_valves"], images_in
        )
        hints.extend(plan["notes"])
        return await self._series_prepare_render(
            ctx, entries, eff, images_in, plan, None, image_msg=image_msg
        )

    def _series_item_ratio(self, plan: dict, line_ar: Optional[str], num: int, hints: list):
        """(value for the workflow, label) of one list entry. The label is
        the short form shown above and below the image (v0.14.1):
        "Format 1:1 (User-Valve)", "Format 16:9 (LLM)", "Format wie Workflow"."""
        if plan["mode"] == "fixed":
            return plan["value_full"], f"Format {plan['display']} ({plan['short']})"
        if plan["mode"] == "llm" and line_ar:
            full = plan["short_to_full"].get(line_ar)
            if full:
                return full, f"Format {line_ar} (LLM)"
            hints.append(f"Nr. {num}: Format [{line_ar}] unbekannt — Format wie Workflow")
        return "", "Format wie Workflow"

    async def _series_prepare_render(
        self,
        ctx: dict,
        entries: list,
        eff: dict,
        images_in: list,
        plan: dict,
        list_block: Optional[str],
        image_msg: Optional[dict] = None,
    ):
        """Shared preparation for --los and --nowait: apply every setting
        that is the same for all images, upload the input image once, then
        hand over to the rendering generator. Errors before the first image
        come back as plain text."""
        h, name, user_valves = ctx["h"], ctx["name"], ctx["user_valves"]
        wf = ctx["wf"]
        hints, info = ctx["hints"], ctx["info"]
        used: list[str] = []
        comfy = await self._comfy_overview()  # v0.20.0
        base = comfy["base"]
        if comfy["note"]:
            used.append(comfy["note"])
        prefix = (list_block + "\n\n") if list_block else ""

        self._apply_negative(wf, h, eff, used)
        file_markers = self._apply_static(wf, h, eff, user_valves, used)
        unknown = [k for k in eff if k not in self._known_flags(h)]
        if unknown:
            used.append(
                "unbekannt und ignoriert: " + ", ".join("--" + u for u in unknown)
            )
        used.append("ohne Übersetzung (Serienmodus)")

        flags_prep = dict(eff)
        flags_prep.pop("ar", None)  # the format comes from the series plan
        try:
            timeout = aiohttp.ClientTimeout(total=None, connect=10, sock_read=120)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                flags_prep, _ar, err = await self._prepare_in_session(
                    session,
                    base,
                    wf,
                    h,
                    flags_prep,
                    user_valves,
                    images_in,
                    used,
                    file_markers,
                    name,
                    ctx["emitter"],
                    handle_ar=False,
                )
        except asyncio.TimeoutError:
            err = "Zeitüberschreitung bei der Verbindung zu ComfyUI."
        except aiohttp.ClientError as e:
            err = f"Verbindung zu ComfyUI fehlgeschlagen: {e}"
        if err:
            return prefix + err

        triggers = self._active_triggers(wf, h, flags_prep, used)
        seed_fixed = user_valves.seed
        if "seed" in eff and str(eff["seed"]).lstrip("-").isdigit():
            seed_fixed = int(eff["seed"])
        megapixels = self._megapixels(eff, user_valves)
        if megapixels > 0:
            used.append(f"{megapixels} MP")
        if ctx["defaults"] and user_valves.show_prompt:
            used.append(
                "Vorgaben: "
                + ", ".join(f"--{k} {v}".rstrip() for k, v in ctx["defaults"].items())
            )

        items = []
        for num, text, line_ar in entries:
            ratio, label = self._series_item_ratio(plan, line_ar, num, hints)
            items.append({"num": num, "prompt": text, "ratio": ratio, "label": label})

        # v0.17.1: the one input image, shown again before every result -
        # one address for the whole series (image_msg: image of the
        # earlier --serie message)
        original = ""
        if h.get("image") and images_in:
            originals = await self._originals(
                ctx["metadata"],
                images_in[:1],
                ctx["user_id"],
                user_valves,
                hints,
                message=image_msg,
                current=image_msg is None,
            )
            original = originals[0] if originals else ""

        head = prefix
        if hints:
            head += "*Hinweise: " + " · ".join(hints) + "*\n\n"
        render = {
            "emitter": ctx["emitter"],
            "user_id": ctx["user_id"],
            "user_valves": user_valves,
            "name": name,
            "h": h,
            "wf": wf,
            "items": items,
            "triggers": triggers,
            "seed_fixed": seed_fixed,
            "megapixels": megapixels,
            "used": info + used,
            "head": head,
            "original": original,
            # v0.18.0: the input image for the slider (also without a link)
            "original_raw": images_in[0][0] if (h.get("image") and images_in) else None,
            "comfy": comfy,
            "slot_tag": str(
                ctx["metadata"].get("chat_id") or f"comfy-{random.randint(10000, 99999)}"
            ),
        }
        return self._series_render(render)

    async def _series_render(self, r: dict):
        """The rendering generator: renders the entries and yields every
        result in list order as soon as it is there. Owns slot release
        and the closing status line (pipe()'s finally has already run
        when this starts).

        v0.20.0: the jobs run through a _SlotPool - one GPU slot per
        reachable ComfyUI instance, held for the whole series. With one
        instance: one slot, strictly one after another, as before."""
        emitter = r["emitter"]
        h = r["h"]
        items = r["items"]
        total = len(items)
        user_valves = r["user_valves"]
        started = time.monotonic()
        ok_count = 0
        image_count = 0
        failed: list[int] = []
        finished = 0
        streak = 0
        end_reason = None
        cancelled = False
        slider: dict = {"cols": self._slider_columns(user_valves)}
        slider_size = self._slider_settings(user_valves)
        pool = _SlotPool(
            self,
            emitter,
            f"{r['name']} (Serie {total})",
            r["slot_tag"],
            "Serie",
            r.get("comfy"),
            total,
        )
        try:
            if r["head"]:
                yield r["head"]

            slot_err = await pool.open()
            if slot_err:
                end_reason = "kein GPU-Slot"
                yield self._slot_error_text(slot_err)
                return

            timeout = aiohttp.ClientTimeout(total=None, connect=10, sock_read=120)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                try:

                    def job(i: int, item: dict):
                        async def run(w: dict) -> dict:
                            wf_i = copy.deepcopy(r["wf"])
                            final_prompt = item["prompt"]
                            if r["triggers"]:
                                final_prompt = (
                                    final_prompt.rstrip(" ,.")
                                    + ", "
                                    + ", ".join(r["triggers"])
                                )
                            self._set(wf_i, h["prompt"], final_prompt)
                            seed = (
                                r["seed_fixed"]
                                if r["seed_fixed"] >= 0
                                else random.randint(0, 2**53)
                            )
                            has_seed = self._set(wf_i, h.get("seed"), seed)
                            self._apply_resolution(
                                wf_i, h, item["ratio"], r["megapixels"], "", []
                            )
                            label = f"Serie: Nr. {item['num']} ({i}/{total})"
                            res = await self._render_job(
                                session,
                                w["base"],
                                wf_i,
                                h,
                                label,
                                w["emit"],
                                r["user_id"],
                                fetch_status=f"{label} Bilder werden abgeholt ...",
                                where=pool.where(w),
                            )
                            res["seed"] = seed if has_seed else None
                            return res

                        return run

                    pool.start([job(i, item) for i, item in enumerate(items, start=1)])
                    for i, item in enumerate(items, start=1):
                        num = item["num"]
                        res = await pool.result(i - 1)
                        finished = i
                        head = f"**Nr. {num}** · {item['label']} · Bild {i}/{total}"
                        if res["kind"] == "ok":
                            ok_count += 1
                            image_count += len(res["blocks"])
                            streak = 0
                            block = (
                                f"{head}\n\n{item['prompt']}\n\n"
                                + self._compare_block(
                                    r.get("original", ""),
                                    res["blocks"],
                                    getattr(user_valves, "compare_side_by_side", True),
                                )
                            )
                            await self._slider_add(
                                slider,
                                emitter,
                                slider_size,
                                f"Nr. {num}",
                                r.get("original_raw"),
                                res.get("images_raw") or [],
                            )
                            if res["refined"]:
                                block += f"\n\n**Verwendeter Prompt:** {res['refined']}"
                            if user_valves.show_prompt:
                                line = []
                                if res.get("seed") is not None:
                                    line.append(f"Seed {res['seed']}")
                                line.append(item["label"])
                                line += res["notes"]
                                if res.get("where"):
                                    line.append(f"gerechnet auf {res['where']}")
                                block += "\n\n*" + " · ".join(line) + "*"
                            yield block + "\n\n"
                            continue

                        failed.append(num)
                        streak += 1
                        block = f"**Nr. {num}** · fehlgeschlagen – {res['short']}"
                        if res.get("where"):
                            block += f" · {res['where']}"
                        block += f" · Bild {i}/{total}\n\n{item['prompt']}"
                        if res.get("detail"):
                            block += f"\n\n```\n{res['detail']}\n```"
                        yield block + "\n\n"
                        if res["kind"] == "conn":
                            end_reason = "ComfyUI nicht erreichbar"
                            break
                        if streak >= SERIES_FAIL_STREAK:
                            end_reason = f"{SERIES_FAIL_STREAK} Fehlschläge in Folge"
                            break
                finally:
                    # stop whatever still runs (early end, stop button)
                    # while the connection is still open
                    await asyncio.shield(pool.close())

            elapsed = _duration(time.monotonic() - started)
            if image_count != ok_count:
                done_text = (
                    f"{ok_count} von {total} Prompts gerendert ({image_count} Bilder)"
                )
            else:
                done_text = f"{ok_count} von {total} Bildern"
            if end_reason:
                summary = (
                    f"**Serie abgebrochen** nach {finished}/{total} – {end_reason} · "
                    f"{done_text} · {elapsed}"
                )
            else:
                summary = f"**Serie fertig:** {done_text}"
                if failed:
                    summary += (
                        f" · {len(failed)} fehlgeschlagen (Nr. "
                        + ", ".join(str(f) for f in failed)
                        + ")"
                    )
                summary += f" · {elapsed}"
            if pool.share_text():
                summary += f" · {pool.share_text()}"
            used = list(r["used"])
            if slider.get("note"):
                used.append(slider["note"])
            used.extend(pool.notes)
            if pool.lost:
                used.append(
                    "Hinweis: die GPU-Slot-Lease war zwischenzeitlich verfallen "
                    "(Alpaka neu gestartet?) — die Serie lief trotzdem weiter"
                )
            out = "---\n\n" + summary
            if user_valves.show_prompt and used:
                out += "\n\n*" + " · ".join(used) + "*"
            elif pool.notes:
                # v0.20.0: a card that dropped out is always worth a line
                out += "\n\n*" + " · ".join(pool.notes) + "*"
            yield out
        except asyncio.CancelledError:
            cancelled = True
            raise
        except GeneratorExit:
            # The consumer went away (e.g. connection closed)
            cancelled = True
            raise
        finally:
            # shield: slots are released even on a second stop
            await asyncio.shield(pool.close())
            if cancelled:
                text = f"Abgebrochen nach {finished}/{total}"
                if pool.abort_note:
                    text += f" — {pool.abort_note}"
            elif end_reason:
                text = f"Serie abgebrochen nach {finished}/{total} — {end_reason}"
            else:
                text = (
                    f"Serie fertig: {ok_count}/{total} in "
                    f"{_duration(time.monotonic() - started)}"
                )
            await self._emit(emitter, text, done=True)