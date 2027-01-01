# What I built with AI in 2026

I'm Daniel Johnson, an electrical engineering student. This year I stopped only chatting with AI and started building with it. I plan, direct and test. AI coding tools (mostly Claude) write most of the code. The screwdriver work is mine.

**The last three weeks in numbers** (December 9 to 31, counted from the logs): more than 1,700 prompts from me, about 33,000 steps by AI, and one shared to-do list that held it all together.

**▶ [Watch the start-to-finish tour (MP4)](docs/tour.mp4)**

[![Watch What I Built With AI in 2026 tour](docs/tour.jpg)](docs/tour.mp4)

![Inside of the home server](photos/1-home-server.jpg)

## Apps you can use

| Project | What it does |
|---|---|
| [DAJ](https://github.com/danieltakesgoodcare-ops/daj) | Sorts class files, searches your own notes and records lectures, with AI on your own computer. Shares study packs with the names taken out |
| [Strike Notes](https://github.com/danieltakesgoodcare-ops/strike-notes) | Handwriting notebook for engineers: solves handwritten math, runs the circuit you drew, exports it to Multisim, MATLAB and Simulink, makes big PDFs smaller |
| [Duet Window](https://github.com/danieltakesgoodcare-ops/duet-window) | New: gives Claude Duet a window of its own on Windows, with a hotkey. Unofficial |
| [Nap Desk](https://github.com/danieltakesgoodcare-ops/napdesk) | Keeps you working with local models when your cloud AI hits its limit |
| [Engineer badge](https://github.com/danieltakesgoodcare-ops/engineer-badge-nfc) | Name badge with e-paper and NFC. Designed and checked on the computer, not ordered yet |

![A messy hand-drawn circuit, running in Strike Notes](photos/7-strike-notes.jpg)

**They work together now:** open a file or an answer from DAJ in Strike Notes and write on it with a pen ([video](https://danieltakesgoodcare-ops.github.io/daj/)). The PDF tool follows the idea of [CompressPDF](https://github.com/OpenToolKit/CompressPDF) by OpenToolKit, a great free and open source tool.

## My home lab

An old desktop PC became a TrueNAS server: photos (Immich), movies (Jellyfin), ad blocking (Pi-hole), Home Assistant and local AI models. It's private, reached only through Tailscale.

- **[home-base](home-base)**: one page for everything, on laptop, tablet and phone
- **[jarvis-alexa](jarvis-alexa)**: an Alexa skill that answers from a model on my own server
- **[jarvis-laptop](jarvis-laptop)**: a voice assistant for Windows that opens apps, plays music and reads mail aloud
- **[ai-hq](ai-hq)**: a browser the AI works in while I watch. It shows me every post and waits for my yes
- **[snip](snip)**: small tools, like talking instead of typing
- **[reel-maker](reel-maker)**: makes short videos from a script

![Home Base](photos/6-home-base.jpg)

These folders are snapshots of my own setup with the private parts taken out. They're here to read and borrow from. They won't run as they are.

**New: [Obsidian as the brain of my AI helpers](obsidian-brain)**, with a template vault. My AI helpers keep their notes in one folder, and Obsidian shows it on all my devices, synced through my own server.

## How the AIs work as a team

Several AI helpers worked on this at the same time. What kept them from getting in each other's way:

1. **One list of open work.** A helper marks a job before starting it, so nothing gets done twice.
2. **One shared notebook.** They read it before they start and write down what they did. It's a plain folder that I open in Obsidian.
3. **The right AI for the job.** Claude builds, Google Antigravity runs cross-model security audits and patches, and free local models on my own server handle private/background tasks.
4. **One checks another's work.** On December 31, a full cross-model security sweep across all 9 public repos and 14+ local tools caught real sandbox escapes, SSRF/CSP bugs, and backup-filter leaks that were patched and verified across 600+ automated tests.
5. **My yes comes first** for anything that posts, buys or deletes.

## Hands on

- **Echo Dot:** opened it to put my own software on. It needs three solder joints first, so that's a 2027 job.
- **Smart mirror:** fixed a friend's 27-inch mirror display.
- **3D printers:** two used ones on the bench, an Ender 3 and a free FlashForge Finder. Both still need repairs.

![Echo Dot, opened](photos/2-echo-dot-opened.jpg)
![Ender 3](photos/3-3d-printer.jpg)
![Smart mirror](photos/4-smart-mirror.jpg)

## A small publishing business

Two coloring books are on Amazon and ten more are ready. Local AI helps draw and plan, and I approve what goes out.

![Book covers](photos/9-book-covers.jpg)

## What I learned

1. **Test it, don't trust it.** AI code looks finished long before it is.
2. **Keep a person on anything that posts, deletes or spends.**
3. **Ask what you only have one of.** My files sit on two drives. The system started from one worn-out one.
