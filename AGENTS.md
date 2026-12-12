# AGENTS.md

## Context Loading Rules
Before starting any task, strictly follow this context loading order to save tokens:
1. Read ONLY this AGENTS.md for rules and validation steps.
2. If the task requires understanding how games work or current architecture for a specific project -> Load `PROJECTS/<project>/ARCHITECTURE.md`.
3. If you need to know what was changed recently, what bugs were fixed, or check user plans for a specific project -> Load `PROJECTS/<project>/CHANGELOG.md`.
4. All project plans and task ordering live in `PLANS.md`. Read it when planning work, choosing the next task, or updating done/not-done marks.
5. NEVER read the full old combined agents file if it still exists in the repo. Ignore it.
6. When editing `cas.py`, `miner.py`, `hearts.py`, or `krug.py`, do NOT paste descriptions from `CHANGELOG.md` into the code comments unless explicitly requested.

## Proactive Context Update Rules
- After every significant code change, plan update, or task completion, update `SESSION_CONTEXT.md` and the corresponding project's `CHANGELOG.md`.
- If the session is reset or context is lost, first check `SESSION_CONTEXT.md` for a summary of the current state and tasks.
- Use project-specific files (`PROJECTS/<project>/CHANGELOG.md`, `PROJECTS/<project>/ARCHITECTURE.md`) to restore context for a specific project.
- **Information Currency Rule**: If any information becomes outdated (architecture changes, plan changes, feature removals/additions), you MUST immediately update the corresponding `.md` files to reflect the current state. Never leave stale documentation.

## New Project Documentation Rules
- When starting work on a NEW project, immediately create `PROJECTS/<project>/` folder with:
  - `ARCHITECTURE.md` — architecture description, data structures, key functions
  - `CHANGELOG.md` — history of changes, fixes, features
- Maintain these files throughout development.

## Project-Specific Rules
### krug.py
- **Mandatory bilingual support**: All user-facing text MUST have both Russian and English variants in the `TEXTS` dictionary. Never add hardcoded strings — always add entries for both `ru` and `en` languages.

## Working Rules
### Language
- Communicate with the user in Russian unless the user requests another language.
- Keep code identifiers in English.
- Keep Git commit messages in English.
- Do not translate technical identifiers, API names, error messages, or commands.
- Do not add unnecessary comments, docstrings, examples, or explanations to code.
- **All user-facing text in bot messages MUST be wrapped in `<b>` tags** (bold). No exceptions: stats, buttons labels in messages, help screens, error messages — everything visible to the user must be bold.

### Context and Token Efficiency
- Read only files required for the current task.
- Never read an entire large file when the target symbol can be isolated.
- For large files, search for the target function/class/symbol first.
- Read only the target symbol and its direct helpers/dependencies.
- Never feed the entire `cas.py` (~30k lines) into the model.
- Never reread unchanged files or previously inspected sections.
- After editing a file, do not reread the full file; inspect only the changed lines or required surrounding context.
- Do not inspect unrelated code "for context" unless required to solve the task.
- Stop repository exploration once you have enough context to safely make the requested change without breaking critical logic (dual currency, league/referral triggers, settlement types).
- Before reading a large file, locate the required lines/symbols first.
- Do not inspect generated files, caches, databases, logs, or binary data unless explicitly required.
- Never read `Video/` or other heavy binary directories.
- Use `ARCHITECTURE.md` as the architecture reference instead of repeatedly loading large schemas or unrelated source files.
- Read only the relevant sections of `ARCHITECTURE.md`.
- If the task is ambiguous, ask one concise clarification question instead of exploring the repository speculatively.
- Do not create temporary or intermediate files unless required for the task.

### Editing
- Patch mode only.
- Prefer targeted replacements or unified diffs over full-file rewrites.
- Never return or regenerate an entire large file when only a small section changed.
- Preserve all unrelated code exactly.
- Make the smallest change that correctly solves the requested task.
- Do not refactor unrelated code.
- Do not rename unrelated variables, functions, classes, or files.
- Do not change formatting outside the edited area unless required.
- Batch multiple requested edits into one change whenever possible.
- Do not generate tests, auxiliary scripts, examples, docstrings, or extra code unless explicitly requested.
- Do not repeat unchanged source code in the response.
- Add comments only when business logic is non-obvious or complex.

### Output Discipline
- Keep responses concise.
- Do not restate the task, code, or workflow unless necessary.
- Do not explain implementation details unless requested.
- Report only what is necessary: the change, validation result, commit result, and any blocking issue.

### Identifier Brevity
- Prefer concise identifiers in new code when readability remains clear.
- Avoid verbose variable, parameter, and local names.
- Prefer short forms such as `uid`, `cb`, `msg`, `cfg`, and `ctx` when their meaning is obvious from context.
- Preserve existing naming conventions unless the requested change requires otherwise.

### Repository Safety
- Never read or expose secrets unnecessarily.
- Never copy hardcoded credentials, tokens, passwords, or API keys into generated code or prompts.
- When touching hardcoded credentials, prefer moving them to environment variables.
- Do not inspect ignored heavy data unless explicitly required.
- Do not read database files locally. The DB is unavailable locally; the user runs queries on the server and provides the output.
- Do not attempt to create or modify local database files unless explicitly requested.

### Validation
After every completed code change:
1. Run: `python -m py_compile <file>.py`
2. Update `Done/Not Done` in the plan.
3. Add a concise English entry to `CHANGELOG.md`.
4. Commit the changes.

### Git
Always use:
\`powershell
$g = "C:\Program Files\Git\bin\git.exe"
& $g add -A
& $g commit -m "<ENGLISH_MESSAGE>"
\`