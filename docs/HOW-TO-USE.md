# How to use naom-chat-vscode-loop

About 15 minutes the first time.

## 1. Install (one time)

**On Windows**

1. Install Python 3.10 or newer from [python.org/downloads](https://www.python.org/downloads/). On the first screen, tick **Add Python to PATH**.
2. Open the Start menu, type **PowerShell** and open it.
3. Paste this and press Enter:

```powershell
python -m pip install https://github.com/TechNaom/naom-chat-vscode-loop/archive/refs/heads/main.zip
```

**On Mac or Linux**

Open Terminal and paste these one by one. In a new Terminal later, run the `source` line again first.

```bash
python3 -m venv ~/naom-chat-vscode-loop
source ~/naom-chat-vscode-loop/bin/activate
pip install https://github.com/TechNaom/naom-chat-vscode-loop/archive/refs/heads/main.zip
```

**Check that it works**

```bash
naom-chat-vscode-loop --version
```

If Windows says it is not recognized, use `python -m naom_chat_vscode_loop.cli` in place of `naom-chat-vscode-loop`.

## 2. Connect your computer to an AI agent

**One time**

1. On GitHub, create a new **private** repo for jobs, such as `my-jobs`.
2. On your computer, install [Git](https://git-scm.com) and sign in to GitHub once.
3. Install [Claude Code](https://code.claude.com) and sign in, if you want to send tasks.
4. Give your cloud agent write access to that one repo.

**Each time**

1. Ask the agent for a job: *"Leave a naom-chat-vscode-loop job in OWNER/my-jobs: in TechNaom/naom-scraper, find why the Windows steps fail."*
2. On your computer, run this and leave the window open:

<!-- guide-check: skip -->
```bash
naom-chat-vscode-loop jobs OWNER/my-jobs --watch
```

3. Read the job it shows. Type `yes` to run it, or press Enter to say no.
4. Go back to the chat and say: *"Read the result."*

**Letting Claude run commands.** By default Claude can only read and edit a copy. To test something, it has to run commands. If you trust the job, start with:

<!-- guide-check: skip -->
```bash
naom-chat-vscode-loop jobs OWNER/my-jobs --allow-commands
```

**What the agent writes.** A job is a small file in the `jobs` folder. An agent without this tool can write it by hand:

```json
{ "source": "TechNaom/naom-scraper", "task": "Find why the Windows steps fail, and fix the guide." }
```

For a guide check, leave out `task` and, if you like, add `"section": "how to use"`. The result appears in the `results` folder with the same name.

You can send a job from a terminal too:

<!-- guide-check: skip -->
```bash
naom-chat-vscode-loop send OWNER/my-jobs TechNaom/naom-scraper --task "List the Windows steps that could fail"
naom-chat-vscode-loop result OWNER/my-jobs JOB-NAME
```

## 3. Check a guide on your computer

See the commands first. This runs nothing:

```bash
naom-chat-vscode-loop list TechNaom/llm-evaluation-for-everyone --section "how to use"
```

Now run them. It shows the commands and waits for you to type `yes`:

<!-- guide-check: skip -->
```bash
naom-chat-vscode-loop check TechNaom/llm-evaluation-for-everyone --section "how to use"
```

For a project on your computer, use its folder: `naom-chat-vscode-loop check C:\projects\my-app`

| Option | What it does |
| --- | --- |
| `--guide docs/SETUP.md` | Choose the guide file |
| `--section "install"` | Only the part under that heading |
| `--timeout 600` | Seconds allowed for each command |
| `-o report.md` | Save the report |
| `--yes` | Do not ask. Only for your own projects |

## 4. Read the result

| Sign | Meaning |
| --- | --- |
| ✅ passed | The command worked |
| ❌ failed | A beginner would get stuck here. The error is below it |
| ✋ needs you | It asks a question, so try this step yourself |
| ⏳ still running | A server, or too slow. It was stopped at the time limit |
| ➖ skipped | For another system, or it has a value to fill in |

To leave a block out on purpose, put `<!-- guide-check: skip -->` on the line above it.

## 5. Use it from your AI app (MCP)

Most apps that support MCP have a settings file for servers. Add this:

```json
{
  "mcpServers": {
    "naom-chat-vscode-loop": { "command": "naom-chat-vscode-loop", "args": ["mcp"] }
  }
}
```

Restart the app and say: *"Check the README of TechNaom/llm-evaluation-for-everyone on this computer."* The app shows you the commands and asks before running them.

If your app cannot show that question, nothing runs. It gives you the command to type yourself.

On Mac or Linux, if the app cannot find the program, use the full path that `which naom-chat-vscode-loop` shows.

## 6. Use it as a Claude Code plugin

Do step 1 first. Then type these inside Claude Code:

```text
/plugin marketplace add TechNaom/naom-chat-vscode-loop
/plugin install naom-chat-vscode-loop@naom-chat-vscode-loop
```

Restart Claude Code and say: *"Check my README and fix what fails."*

If a project has no guide yet, say: *"Write a how-to-use guide for this project."*

## 7. Update

```bash
python -m pip install --upgrade --force-reinstall --no-deps https://github.com/TechNaom/naom-chat-vscode-loop/archive/refs/heads/main.zip
```

Stuck? [Open an issue](https://github.com/TechNaom/naom-chat-vscode-loop/issues) with your command and the message you saw.
