# Obsidian as the brain of my AI helpers

My AI helpers (Claude Code, and local models at home) forget everything between chats. So they write it down: what's done, what's next, what needs me. Those notes are plain Markdown files in one folder. **Obsidian opens that same folder and turns it into a page I can read, click through and edit** on my laptop, tablet and phone. Nothing gets converted, and nothing is locked in.

```
 AI helpers ──write──>  one folder of .md files  <──read and edit──  me, in Obsidian
                               │
                    sync through my own home server
                    (CouchDB + Self-hosted LiveSync)
                               │
                   laptop  ·  tablet  ·  phone
```

## What it gives me
- **One place to look.** The dashboard shows deadlines, the board shows every job, the map shows how my projects connect.
- **I can steer without a chat.** I move a card or add a line, and the next AI session reads it.
- **Any model can take over.** When one AI is out of usage, the next one reads the same notes and goes on.
- **It stays at home.** The sync runs on my server, and my devices reach it over my own private network.

## Set it up
1. Put the files from [`template`](template) in a folder and open that folder in Obsidian (**Open folder as vault**).
2. Tell your AI, in the file it reads at every start (for Claude Code that's `CLAUDE.md`): *"Read `Queue Board.md` first. When you finish a job, move its card to Done and add one line about it."*
3. Optional plugins: Tasks (live deadline lists) and Kanban (the board with cards you can drag). Without them, everything still works as plain text.
4. Optional sync: run CouchDB on your home server, then add the plugin **Self-hosted LiveSync** on each device.

## What I learned
- **Make a backup of the folder before you turn on sync.** Never press "rebuild" or "overwrite server" unless you know which side is right.
- On a computer, turn on **Keep replication active in background**, or nothing syncs while Obsidian is hidden.
- **Keep passwords out of the folder.** Every AI that reads it can see them. I sync only notes and maps, and use a password manager for the rest.
- Keep the server on a private network such as Tailscale, not open to the internet.
- Notes get long, and long notes cost AI usage. Move finished jobs to an archive file.

## Thank you
[Obsidian](https://obsidian.md) (free to use, not open source), [Self-hosted LiveSync](https://github.com/vrtmrz/obsidian-livesync) by vrtmrz, and [Apache CouchDB](https://couchdb.apache.org). This project isn't connected to any of them.

See also: [Nap Desk with an Obsidian brain](https://github.com/danieltakesgoodcare-ops/napdesk/blob/main/docs/obsidian-brain.md), and the [Home Base page](../home-base) that links to it all.
