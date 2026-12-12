# Getting set up

Do this before Saturday if you can. If you get stuck, come anyway and we'll get you going in the first hour.

There are two steps: a Console account for your credits, and Claude on your laptop.

## Step 1: Set up your Console account

Everyone gets $100 in Claude API credits for the day. To claim them you need a Claude Console account, which is separate from a Claude.ai subscription.

1. Go to [platform.claude.com](https://platform.claude.com) and sign in with **the same email you used to register on Luma**. The credits are tied to that email, so a different one won't work. Create an account if you don't have one.
2. Go to **Settings**, then **Organization**, and find your **Organization ID**. You'll paste it in on Saturday, so know where it is. Use the one from the Console, not anything from your Claude.ai profile.

**Do this by Thursday, December 10 if you can.** Brand-new accounts sometimes get rejected when they claim credits, so an account that's a day or two old is safer than one made Saturday morning.

Then claim your credits:

3. Open the claim link: https://platform.claude.com/offers/72f1a261-40c0-464b-9eb5-0e6b8a5245f9
   Then paste your Organization ID, and submit once.
4. Credits show up within a few minutes. Then create a key under **Settings**, then **API keys**.

### Good to know

- **The credits are for the Claude API**, which is what Claude Code uses in the terminal. They don't apply to a Claude.ai plan or to the desktop app.
- **Building in the desktop app?** You'll use your own Claude account, and that works fine.
- **One person with working credits is enough for a team.** Some claims don't go through on the day, for reasons nobody in the room controls. If yours doesn't, pair up, keep building, and tell a host so we can sort it out afterward.
- **Keep your API key private.** Don't paste it into a file you commit or share it in a chat.

## Step 2: Get Claude on your laptop

Pick the path that sounds like you.

### Path A: I'm comfortable in a terminal

Install Claude Code.

**Mac, Linux, or WSL**

```bash
curl -fsSL https://claude.ai/install.sh | bash
```

**Windows PowerShell**

```powershell
irm https://claude.ai/install.ps1 | iex
```

**Windows CMD**

```batch
curl -fsSL https://claude.ai/install.cmd -o install.cmd && install.cmd && del install.cmd
```

The installer shows no progress while it downloads, so give it a minute. When it finishes, open a new terminal window and check that it worked:

```bash
claude --version
```

If a version number prints, you're done. Full instructions and troubleshooting: [code.claude.com/docs/en/setup](https://code.claude.com/docs/en/setup)

### Path B: I've never opened a terminal

That's fine. Download the Claude desktop app from [claude.com/download](https://claude.com/download), install it, and sign in.

You can build a working project there without touching a command line.

### Somewhere in between?

If you'd like to try the terminal for the first time, there's a guide written for first-timers: [code.claude.com/docs/en/terminal-guide](https://code.claude.com/docs/en/terminal-guide)

## Windows notes

- Give yourself a few extra minutes. The steps differ a little from a Mac.
- Not sure whether you're in PowerShell or CMD? PowerShell's prompt starts with `PS C:\`. CMD's starts with `C:\`.
- If you see `'irm' is not recognized`, you're in CMD. Use the CMD command.
- If you see `The token '&&' is not a valid statement separator`, you're in PowerShell. Use the PowerShell command.

## Get this repo

If you're on Path A and use git:

```bash
git clone https://github.com/Houston-Claude-Community/impact-labs-december-2026.git
```

If you don't use git, click the green **Code** button at the top of the repo page and choose **Download ZIP**.

## What to bring

A laptop and a charger. Breakfast and lunch are on us.
