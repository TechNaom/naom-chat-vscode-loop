---
name: write-guide
description: Write a step by step how-to-use guide for a project, for a complete beginner on Windows, Mac and Linux, and test its commands. Use when a repo has no usage guide, or when someone asks for a how to use, getting started or setup guide.
---

# Write a how-to-use guide

1. **Learn how it really runs.** Read the code, the requirements and the start commands. Do not copy an old README without checking it.
2. **Run it yourself first**, from a clean folder. Write down each command, what appeared and what went wrong. Ask before running anything that costs money, posts, sends or deletes.
3. **Write the guide.** For a small project, add a "How to use" section to the README. For a larger one, write `docs/HOW-TO-USE.md` and link to it from the top of the README. Keep this order:
   - Install, with separate steps for Windows and for Mac or Linux
   - Check that it works, with what they should see
   - The first useful result
   - Other common tasks, as a small table
   - Messages they may see, what each means and what to do
   - How to update
4. **Test it** with `check_guide` from naom-chat-vscode-loop. Fix the guide until each step passes, or say plainly which step needs a person.
5. **Report honestly**: which systems you tested, and which you did not.

## How to write it

- Simple words and short sentences. Explain a technical word the first time.
- One action in each step. Say which program to open and which folder to be in.
- Write the folder change as a command too. "Open the folder" alone is where beginners get lost.
- Mark command blocks as `powershell` or `bash`. Put each command on one line, because a `\` at the end does not work in PowerShell.
- Offer a ZIP download or a `pip install` from a ZIP link, so that Git is not needed.
- A reading repo has nothing to install. Tell people where to start and what to read for which need.
- Never put a real password, key, client name or client data in a guide.
