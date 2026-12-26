<a href="https://github.com/TechNaom"><picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/TechNaom/TechNaom/main/assets/brand/logo-dark.svg">
  <img src="https://raw.githubusercontent.com/TechNaom/TechNaom/main/assets/brand/logo-light.svg" alt="TechNaom AI R&amp;D Lab" height="44">
</picture></a>

# naom-chat-vscode-loop

**Let the AI agent in your chat get work done on your own computer.** The agent leaves a job, your computer asks you, Claude Code there does it, and the answer comes back to the chat.

By TechNaom AI R&D Lab. Free and open source, MIT licence.

**New here?** Follow the [step by step guide](docs/HOW-TO-USE.md).

## Why

An AI agent in the cloud cannot see your Windows machine, your Docker or your local tools. So it says "I could not test this, please run it yourself", and you become the messenger. This tool does that running around.

```mermaid
flowchart LR
    A["AI agent<br/>in the cloud"] -- "leaves a job" --> G[("Your private<br/>GitHub repo")]
    G -- "naom-chat-vscode-loop shows it<br/>and asks you" --> L["Your computer"]
    L -- "answer and changes" --> G
    G -- "reads the result" --> A
```

No server, no open ports and no monthly cost. Only a private GitHub repo that you own.

## Two kinds of job

| Job | What happens on your computer |
| --- | --- |
| **A task** | Claude Code works on a copy of the project. The answer and the changes go back |
| **A guide check** | The commands in a README run step by step, to see if they really work for a beginner |

A guide check also works alone, without the cloud:

```
$ naom-chat-vscode-loop check TechNaom/rag-for-everyone --section "how to use"
✅ 1. cd chapters/chapter-01-why-rag-exists/exercises  0.0s
✅ 2. python solution.py  0.1s
✅ 3. cd 01-policy-rag-poc  0.1s
✅ 4. python -m pip install -r requirements.txt  19.3s
✅ 5. python src/vectorstore.py  5.2s
✋ 6. python src/main.py  (it waits for someone to type)

No step failed, but some need you to look at them
```

## Use it your way

- **A command**, in any terminal.
- **An MCP server**, for any AI app that supports MCP.
- **A Claude Code plugin**, which is the MCP server plus skills that write, check and fix guides.

## Safety, please read

This tool runs work that someone else wrote on your computer. **Say yes only to jobs you understand, for projects you trust.**

- You see every job before it runs. Without your yes, nothing runs.
- For a task, Claude can read and edit a copy, but it cannot run commands unless you start it with `--allow-commands`.
- The copy is temporary, but it is **not a sandbox**. With commands allowed, a bad task can change or delete your files. For anything you are not sure about, use a virtual machine or a GitHub Codespace.
- Settings with names like key, token or password are not passed on, and anything that looks like a key is hidden in results. This catches the common cases, not all of them.
- Anyone who can write to your jobs repo can send you jobs. Keep it private and share it with nobody you do not trust.
- With the MCP server, your AI app shows the question for a guide check. If an app is set to answer such questions by itself, it can approve without you, so check its settings.
- Guide checks are written to `.naom-chat-vscode-loop/log.jsonl` in your home folder. Job results stay in your jobs repo.

## Limits

- The project in a job must be a public GitHub repo for now.
- The cloud agent is not woken up when a result arrives. Ask it to read the result.
- Changes come back as text (a diff). Nothing is written to your project by itself.
- Guide checks read blocks marked `bash`, `sh`, `shell`, `console`, `powershell` or `cmd`. Steps written only in words are not followed.
- A pass means no command failed. It does not prove that the result is right.

## Licence

[MIT](LICENSE). Built with the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) (MIT). Not affiliated with Anthropic.
