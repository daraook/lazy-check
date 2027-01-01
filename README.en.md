# lazy-check

[Français](README.md) · **English**

**Share a short video. Get the tool, the link and the gist, without ever filling up your gallery.**

lazy-check watches TikTok, Instagram, Facebook, X, YouTube [and other](#supported-sites) videos for you. It listens to the voice, reads what appears on screen, finds the tools mentioned, checks their links, then sends you clean cards on Telegram.

The heavy lifting happens on your own machine, **no GPU needed**, and free AI tiers are enough.

![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white) ![Linux](https://img.shields.io/badge/Linux-systemd-FCC624?logo=linux&logoColor=black) ![Telegram](https://img.shields.io/badge/Telegram-bot-26A5E4?logo=telegram&logoColor=white) ![No GPU](https://img.shields.io/badge/GPU-not%20needed-success) [![MIT License](https://img.shields.io/badge/License-MIT-blue)](LICENSE)

[The problem](#the-problem) · [Example](#example) · [Sites](#supported-sites) · [Quick start](#quick-start) · [Pick your AI](#bring-your-own-ai) · [Privacy](#privacy-and-security) · [Roadmap](#roadmap) · [Contributing](#contributing)

> **Language note:** cards, bot messages and detailed guides are currently in French. Videos can be in any of 25 European languages. Output in other languages is on the [roadmap](#roadmap), and help is welcome.

<p align="center">
  <img src="docs/images/demo.en.gif" width="300" alt="A TikTok link is sent to the Telegram bot. Five minutes later, six tools and one resource arrive, each with its link.">
  <br>
  <sub>Filmed on a real phone. The wait, about 5 minutes here, is cut and the scrolling slightly sped up.</sub>
</p>

## The problem

With a well-trained feed, you come across real gems every day: a GitHub repo, a security tool, a networking tip, a free course. So you take a screenshot, save the video, and tell yourself you'll look at it later.

And then:

- **your gallery fills up** with videos and screenshots you never open again;
- **the link is missing**: it flashed on screen for a second, or you have to comment to get it;
- **you can't tell if it's worth it**: solid project, or just a well-edited video?

## What changes

- 📱 **Nothing to store on your phone.** Share the link with the bot and keep scrolling.
- ⚡ **One gesture.** No more screenshots, downloads or notes to copy.
- 🗂 **Your own resource library.** Every card lands on Telegram and stays on your machine, with the link to the original video.
- 🔍 **Everything can be found again.** Type “osint” or “montage vidéo” to your bot: it searches your cards, right on your machine and without AI. Cards are in French, so search in French or by name.
- 🧺 **A second read.** AI sometimes misses tools. After sending, the bot reads the video again and completes your cards.
- 🔎 **Enough to judge.** Link found and checked, GitHub stars, licence, last update, archived or not, and any caveats mentioned in the video.
- 🔌 **Your AI, not ours.** A free or paid API, a local model, or the agent you already use.

The project is mainly designed for **IT, cybersecurity and networking**, but **you can adapt it to any field where social media is full of resources**: AI, trading, electronics… It all depends on what you need.

It already works on other topics, but link search is less accurate there because it relies heavily on GitHub. That isn't set in stone: the search can be adapted in the code to query the sources used in your field.

## Example

You share a video called "5 resources to get started in pentesting". You receive:

```
🛠 SecLists · Pentest
Collection de listes utilisées pendant les tests de sécurité.
🔎 probable : https://github.com/danielmiessler/SecLists · ⭐ 75.6k
🎬 https://www.tiktok.com/@account/video/123
```

*(“A collection of lists used during security assessments. Likely link: …”)*

Cards are sorted by type: 🛠 tool, 🎓 resource, 💡 tip, 📋 tutorial, 🎤 talk. If there is nothing useful in the video, it tells you that too. 🗑

## How it works

```mermaid
flowchart LR
    A[Shared link] --> B[Download]
    B --> C[Listen to the voice]
    C --> D[Read the screen]
    D --> E[Write the cards]
    E --> F[Check the links]
    F --> G[Telegram and<br/>local library]
    subgraph Your machine
    B
    C
    D
    end
    subgraph Your AI
    E
    end
```

The AI writes, but **it never has the final say on a link**: the program looks it up itself. When several links are plausible, it lets you choose instead of making one up.

➡️ Details (French): [docs/fonctionnement.md](docs/fonctionnement.md)

## Supported sites

lazy-check builds on [yt-dlp](https://github.com/yt-dlp/yt-dlp), which ships more than 1,700 site extractors. All of them are accepted, but **not all of them work without an account**. What we observed in December 2026:

| Site | Status |
|---|---|
| TikTok, Facebook | ✅ used daily |
| Instagram, X, Bluesky, Pinterest | ✅ tried on a few public posts |
| YouTube | ⚠️ blocks automated downloads at times |
| LinkedIn | ⚠️ depends on the post |
| Twitch (clips), Loom, Streamable, Telegram (public channels) | 🔎 recognised and readable, full run not tried yet |
| Reddit, Vimeo | 🔒 require an account, see [cookies](docs/installation.md#sites-qui-demandent-un-compte) (French) |
| Threads | ❌ not supported by yt-dlp |
| Everything else | try it, and tell us how it goes |

Image posts also work on TikTok, X, Bluesky and Pinterest. Posts with neither image nor video are not read.

## Quick start

**You need**: Linux with systemd, about 2.5 GB of disk space and 3 GB of free RAM while processing.

> The installer is brand new. Its components were installed for real on **Debian 12**. Ubuntu, Mint and Arch are planned for but not tried yet. Fedora and openSUSE will probably need the full ffmpeg first (RPM Fusion or Packman). [Tell us](https://github.com/daraook/lazy-check/issues) how it goes on yours.

An installer takes care of everything. It opens a page in your browser, checks what you already have, **explains each step before running it**, then helps you create your Telegram bot and your free AI key. Its pages are in French for now.

**In a terminal**, one line:

```bash
curl -fsSL https://raw.githubusercontent.com/daraook/lazy-check/main/installer.sh | sh
```

**With the mouse**:

1. At the top of this page, click **Code**, then **Download ZIP**, and extract the archive.
2. Open the folder, right-click `installer.sh`, then **Run as a Program**. The wording varies between desktops.

Nothing is installed without your click. Everything stays in the lazy-check folder, except ffmpeg, which your system installs, and the small autostart file. If the connection drops, run it again: it picks up where it left off.

### Manual installation

**You need**: Linux, Python 3.12 or later, `git`, `ffmpeg`, about 3 GB of free RAM while processing and 1.5 GB of disk space.

**1. Get the project**

```bash
git clone https://github.com/daraook/lazy-check.git
cd lazy-check
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

**2. Download the speech models** (once, about 630 MB)

```bash
.venv/bin/hf download istupakov/parakeet-tdt-0.6b-v3-onnx \
  config.json vocab.txt encoder-model.int8.onnx decoder_joint-model.int8.onnx \
  --local-dir modeles/parakeet-v3
.venv/bin/hf download istupakov/silero-vad-onnx config.json silero_vad.onnx --local-dir modeles/silero
```

**3. Add an AI key**

```bash
cp .env.example .env && chmod 600 .env
```

Open `.env` and fill in `OPENROUTER_API_KEY` or `GOOGLE_API_KEY`. Both have a free tier. Prefer a local model or your own agent? See [below](#bring-your-own-ai).

**4. Try it**

```bash
.venv/bin/python veille.py "https://www.tiktok.com/@account/video/123"
```

Your cards are in `fiches.md`.

**5. Set up the Telegram bot**

1. Message `@BotFather` on Telegram, send `/newbot`, and put the token in `TELEGRAM_BOT_TOKEN`.
2. Put your **numeric** Telegram ID in `ID_TELEGRAM`. A bot such as `@userinfobot` will give it to you. Your bot will obey this ID only.
3. Start it, then share a video with it:

```bash
.venv/bin/python -u bot.py
```

To start it automatically with systemd:

```bash
./services/installer.sh
systemctl --user enable --now veille-bot
```

## Three ways to use it

| | Command line | Telegram bot | Bot and n8n |
|---|---|---|---|
| For | trying it out, processing a list | everyday use | seeing and editing the workflow |
| Idle memory | none | about 15 MB | about 15 MB, n8n starts on demand |
| Guide (French) | above | [docs/installation.md](docs/installation.md) | [docs/n8n.md](docs/n8n.md) |

The Telegram bot alone is enough for most people. [n8n](https://n8n.io) adds a visual view of the steps, not better cards.

## Bring your own AI

| You have… | What you set |
|---|---|
| an OpenRouter or Google key | the key in `.env`, nothing else |
| another OpenAI-compatible API | its URL, model and key |
| a local model (Ollama, llama.cpp, LM Studio…) | its local URL |
| an agent already installed (Claude Code…) | its command |
| OpenCode (experimental) | nothing: detected if installed |
| several of these | if one fails, the next takes over |

Settings go in `reglages.local.json`, at the root of the project. For a local model, for example:

```json
{
  "api_perso": {
    "url": "http://localhost:11434/v1/chat/completions",
    "modele": "model-name",
    "cle": "",
    "images": false
  }
}
```

For an online API, `cle` is the **name** of the line to read in `.env`, not the key itself. If you use an agent, always remove its tools: text from strangers' videos cannot be trusted. Ready-to-copy examples (French): [docs/ia.md](docs/ia.md)

## Privacy and security

- **Stays with you**: the video and the audio.
- **Goes through Telegram**: your links and cards, if you use the bot. A full copy stays on your machine.
- **Sent to the AI you chose**: the description, the transcript, the on-screen text, the topic names you already use and, depending on the AI, up to 6 images. With a local model and no online fallback, nothing is sent to an AI.
- **Used to find links**: the tool's name and sometimes a few words of context, sent to GitHub, YouTube or DuckDuckGo.
- **The bot obeys only you**: every other Telegram account is ignored.

Free tiers may keep what they receive, so read their terms. Protections and their limits are described in [docs/fonctionnement.md](docs/fonctionnement.md#sécurité) (French).

## Current limits

- Platforms change their rules often: a site that works today may block you tomorrow.
- Private videos are not supported. If a post contains several videos, only the first one is read.
- Expect 2 to 9 minutes per video. This was measured on a 2017 laptop CPU (Intel Core i5-8250U, 8 threads, up to 3.4 GHz), so a more recent machine should do better.
- Transcription covers 25 European languages. This limit comes from the model used here, `parakeet-tdt-0.6b-v3`. You can replace it in the code with another one, such as Whisper: language coverage, accuracy and speed will then depend on that model. Do some research before choosing.
- Cards are written in French. The language is set in the prompt given to the AI, which you can also edit.
- **A checked link is not an audit.** Verify the address before downloading or installing anything.
- Some platforms forbid automated downloads. Respect their rules and creators' rights.

## Roadmap

These features **do not exist yet**:

- [ ] **Oversold or not?** Compare what the video promises with what the project really does.
- [ ] **Based on your profile.** Describe your job and level, and the AI tells you whether the tool is useful to you, and for what.
- [ ] **Three suggestions a week** among the cards you haven't tried yet.
- [ ] Make YouTube more reliable and validate more sites.
- [ ] Read posts with neither image nor video.
- [ ] Cards and bot messages in other languages.

Got an idea or a need? [Open an issue](https://github.com/daraook/lazy-check/issues), in English or French.

## Contributing

Feedback is welcome, even without code: a misunderstood video, a wrong link or a confusing setup step are all useful reports.

```bash
.venv/bin/python -m unittest discover -s tests   # no key or network needed
```

1. Create a branch from `main`.
2. Add a test if you change a behaviour.
3. Open a pull request explaining the problem it solves.

Never include a key or the contents of `donnees/`. Code and comments are in French; pull requests in English are fine.

## Licence

[MIT](LICENSE): you may use, modify and redistribute this project, even commercially, as long as you keep the licence notice.

---

If lazy-check saves you one more screenshot, a ⭐ helps others find it.
