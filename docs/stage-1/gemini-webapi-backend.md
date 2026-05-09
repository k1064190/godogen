# Stage 1 — Gemini Web API backend (claude/ tree)

## Why

Replace godogen's paid Gemini API calls (`google-genai`, `gemini-3.1-flash-image-preview`, `gemini-3-flash-preview`) with the unofficial cookie-auth `gemini-webapi` package so the image-generation and visual-QA pipelines run without billable API usage. Scope was limited to the Claude Code source tree per the repo's editing rule that forbids cross-tree alignment without explicit request.

## What

- `claude/skills/godogen/tools/asset_gen.py` — `_generate_gemini` rewritten to call `gemini-webapi` (Nano Banana). Cost recorded as 0¢. Output post-processed with `PIL.ImageOps.fit` to honor `--size`/`--aspect-ratio` since the web API does not enforce them.
- `claude/skills/visual-qa/scripts/visual_qa.py` — both `genai.Client()` call sites replaced with a `_gemini_webapi_call` helper. Image labels are folded into the text prompt; image paths are passed via `files=`. Default model bumped to `gemini-3-pro` (a webapi-recognized model name).
- `claude/skills/godogen/tools/requirements.txt` — added `gemini-webapi[browser-cookie3]` (kept `google-genai` so reverting is one Edit away).
- `setup.md` — replaced `GOOGLE_API_KEY` description with `GEMINI_COOKIE_1PSID`/`GEMINI_COOKIE_1PSIDTS` setup, plus a "Gemini Web API cookies" subsection covering acquisition, security, and known limits.
- `claude/skills/godogen/asset-gen.md` — cost figures, model name, and example combos updated to reflect 0¢ Gemini calls. Total-cost prose adjusted (e.g., 92¢ rigged biped → 85¢).
- `claude/skills/visual-qa/SKILL.md` — Backend section updated to describe the webapi auth path.

## How

1. Forked `htdt/godogen` to `k1064190/godogen` via `gh repo fork --clone=false`; renamed local `origin → upstream`, added the fork as the new `origin`, and branched `feature/gemini-webapi-backend`.
2. For each Gemini call site: introduced a small async runner wrapped in `asyncio.run`, since the rest of the pipeline is synchronous. Cookies come from env vars first; `browser-cookie3` is the documented fallback (already pulled in via the `[browser-cookie3]` extra).
3. For image generation, the webapi's `GeneratedImage.save(path, filename)` is used to land bytes in a `tempfile.TemporaryDirectory`, then re-encoded as PNG and `ImageOps.fit`-cropped to the requested resolution.
4. For visual QA, multimodal context is reshaped from the `[text, types.Part, text, types.Part, ...]` interleave into a single prompt that names attachments by index, with image paths handed to `files=`.
5. `google.genai`/`types` imports were removed from both files (per the "remove imports your changes made unused" rule); `asyncio`/`os`/`tempfile` and `PIL.ImageOps` were added in `asset_gen.py`, and `asyncio`/`os` in `visual_qa.py`.

## Code locations

- `claude/skills/godogen/tools/asset_gen.py:15-26` — imports
- `claude/skills/godogen/tools/asset_gen.py:104-112` — `GEMINI_*` constants (`GEMINI_SIZE_PIXELS` is new)
- `claude/skills/godogen/tools/asset_gen.py:139-208` — `_gemini_target_dims` + rewritten `_generate_gemini`
- `claude/skills/visual-qa/scripts/visual_qa.py:20-55` — imports + new `_gemini_webapi_call` helper
- `claude/skills/visual-qa/scripts/visual_qa.py:88-153` — main flow refactored to build text prompt + `paths` only
- `setup.md:199-247` — API keys + Gemini Web API cookies section
- `claude/skills/godogen/asset-gen.md:1-32, 55-68, 122, 200-227` — cost/model updates

## Retrospective

- Splitting the work into "fork+branch → deps → asset_gen → visual_qa → setup.md → skill docs" each as a single Edit kept the diff easy to review and avoided cross-file cleanups.
- Smoke testing was deferred — no Gemini cookies were available in-session and Doctor Cho preferred to install `gemini-webapi` into the `def` micromamba env later. Carry-forward: run `pip install -r claude/skills/godogen/tools/requirements.txt` in `def`, then exercise `asset_gen.py image --model gemini` and `visual_qa.py --question` with cookies set, before pushing the branch.
- Smoke test (2026-05-09, `def` env, `gemini-webapi==2.0.0`): pass / 0 fixes. `asset_gen.py image --model gemini --size 1K --aspect-ratio 1:1` produced a 1024×1024 RGBA PNG with `cost_cents: 0`; `visual_qa.py` returned correct color verdict in question mode and "pass" in reference mode. No code changes required after Stage 1.
- Kept `google-genai` in `requirements.txt` and the codex/ tree untouched, so reverting to the paid API is local and reversible.
