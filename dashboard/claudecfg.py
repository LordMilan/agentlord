"""Configure-with-Claude prompts for the settings pages (Claude-first: a page mainly shows what is configured; its
highlighted box hands the person's wish to a Claude worker, which asks what is unclear and makes the change).

Each prompt tells the worker WHERE the setting lives, HOW to change it (the one-line helper commands, so nothing is
hand-edited unless needed) and how to SHOW the result. Placeholders: {want} = what the person typed, {origin} = this
dashboard's URL. ui.page() injects js() once; settings pages call claudeCfgPrompt(id, want).
"""
import json

PROMPTS = {
    "workdirs": """Change where my AgentLord workers start (Settings > Projects). What I want:

{want}

Background: a worker is a Claude Code session. Started in my real project folder with the Claude config folder I
normally use, it gets that project's CLAUDE.md, its memory (<config>/projects/<encoded-folder>/memory) and its earlier
sessions (claude --resume / --continue). The map is config/workdirs.json in the dashboard's repo folder (gitignored,
this computer only), read by core/workdirs.py: a "default" {{cwd, config_dir}} and "routes", each with one or more of
person (people key or display name), workspace (work = Google Chat, client = Teams, me = my own tasks), space (Google
Chat space id / Teams chat id), keywords (words in the ask), plus cwd, optional config_dir and label. Matching order:
person, space, keyword, workspace, then the default. Only NEW workers use it; running ones keep their folder.

How, from the repo folder, one plain command per step:
1. Read the current map: `curl -s -H "X-Dash: 1" {origin}/api/workdirs` (or `python3 scripts/setup.py workdir show`).
2. If a folder is unclear, list candidates with `python3 scripts/setup.py projects` (git repos, folders with Claude
   history, badges CLAUDE.md / memory / past sessions) and the config folders with
   `python3 scripts/setup.py claude-dirs --folder <path>` (login state + past sessions per folder). Ask me with the
   AskUserQuestion tool (2-4 options, the badges as descriptions; Other for a typed path). Never pick the AgentLord
   folder itself unless I name it.
3. Make the change with `python3 scripts/setup.py workdir default <path> [--config-dir <dir>]`,
   `python3 scripts/setup.py workdir add <path> --person <key> | --group work|client|me | --space <id> |
   --keyword <word> [--label <name>] [--config-dir <dir>]`, or `python3 scripts/setup.py workdir remove <n>`
   (to change a route: remove it, then add it again). Only edit config/workdirs.json by hand for something the helper
   cannot express, and keep it valid JSON.
4. Show me the result as a short table (who -> folder -> config folder -> CLAUDE.md / memory / past sessions) from
   `python3 scripts/setup.py workdir show`, and check where a sample ask would go with
   `python3 core/workdirs.py "<person>" <work|client|me> "<space or empty>" "<sample text>"`.
Warn me if a chosen config folder is not logged in (claude-dirs says so) or has no history for that folder. Never
print secrets. Finish with a 3-line summary.""",
}


def prompt(pid, want, origin=""):
    return PROMPTS[pid].format(want=want, origin=origin)


def js():
    return ("const CLAUDE_CFG=" + json.dumps(PROMPTS) + ";\n"
            "function claudeCfgPrompt(id,want){return (CLAUDE_CFG[id]||'{want}').split('{want}').join(want)"
            ".split('{origin}').join(location.origin).split('{{').join('{').split('}}').join('}');}\n")
