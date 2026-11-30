# SSE SuggestX

A modular Discord suggestion bot for SSE Bots Hub. Suggestion messages and votes live in Discord; MongoDB stores only server settings and panel configuration.

## Features

- `/suggest` opens a modal with title, description, optional image URL, and public/anonymous visibility.
- Multiple independently configured panels per server.
- Persistent Submit Suggestion buttons survive restarts.
- Native 👍 / 👎 reactions; the bot does not store voters.
- Configurable multiple staff roles.
- Staff moderation statuses: Pending, Under Review, Approved, Rejected, Implemented, Duplicate.
- Staff responses are posted as replies to suggestion messages.
- Optional private audit channel for anonymous submitter attribution.
- SSE Bot Core remains external and handles activation, help, heartbeat, keep-alive, and runtime lease retry.

## Project structure

```text
sse-suggestx/
├── bot.py
├── config.py
├── requirements.txt
├── .env.example
├── README.md
├── cogs/
│   ├── suggestions.py
│   ├── panels.py
│   ├── moderation.py
│   └── settings.py
├── database/
│   ├── connection.py
│   ├── config_store.py
│   └── panel_store.py
├── services/
│   └── suggestion_engine.py
└── helpers/
    ├── permissions.py
    └── embeds.py
```

## Install

1. Python 3.10+ is required.
2. Install the packages:
   ```bash
   pip install -r requirements.txt
   ```
3. Install the existing SSE Bot Core package separately, using your normal deployment process:
   ```bash
   pip install --upgrade --no-cache-dir git+https://github.com/sse-bots/sse-bot-core.git@main
   ```
4. Copy `.env.example` to `.env` and fill in `DISCORD_TOKEN`, `MONGODB_URI`, and the SSE activation/heartbeat values used by your deployment.
5. Run:
   ```bash
   python bot.py
   ```

## Discord permissions and intents

Invite with `bot` and `applications.commands` scopes. Grant:
- View Channels
- Send Messages
- Embed Links
- Read Message History
- Add Reactions
- Manage Messages only if staff should use bot-mediated message removal (the bot deletes suggestion posts itself).

Only the default `guilds` and `guild_reactions` intents are needed. Message Content and Server Members intents are not required.

## First-time setup

1. Run `/suggestx setup`.
2. Create one or more panels:
   `/suggestx panel create`
   - `name`: e.g. General Suggestions
   - `destination`: channel where suggestion posts go
   - `panel_channel`: optional channel for the Submit Suggestion panel; defaults to the command channel
   - `description`: instructions displayed on the panel
   - `allow_public` / `allow_anonymous`: choose which submission visibility modes are allowed
   - `cooldown_seconds`: optional per-member cooldown (0 disables it)
3. Add staff roles:
   `/suggestx staff add`
   Repeat for each role.
4. Optional: set a private audit channel:
   `/suggestx audit channel:#suggestion-audit`
   Restrict that channel so only trusted staff can read it.
5. Members can use `/suggest` or the panel's Submit Suggestion button.

## Commands

### Member
- `/suggest [panel]`

### Panel management (Manage Server)
- `/suggestx panel create`
- `/suggestx panel edit`
- `/suggestx panel delete`
- `/suggestx panel duplicate`
- `/suggestx panel list`
- `/suggestx panel enable`
- `/suggestx panel disable`

### Server configuration (Manage Server)
- `/suggestx setup`
- `/suggestx enable`
- `/suggestx disable`
- `/suggestx config`
- `/suggestx audit [channel]`
- `/suggestx staff add`
- `/suggestx staff remove`
- `/suggestx staff list`

### Staff moderation
- `/suggestx review channel message_id status`
- `/suggestx respond channel message_id response`
- `/suggestx remove channel message_id`
- `/suggestx status channel message_id`

Use the numeric Discord message ID for moderation commands. Enable Developer Mode in Discord, then copy the suggestion message ID. The bot must be able to view the channel and read message history.

## Anonymous submissions: important privacy behavior

- Public submissions show the submitter in the suggestion embed.
- Anonymous submissions do not expose the submitter in the public suggestion message.
- If an audit channel is configured, the bot posts the submitter attribution there. Lock that channel to trusted staff.
- No anonymous author mapping is stored in MongoDB. If the audit message is deleted or no audit channel was configured, SuggestX cannot recover who submitted an anonymous suggestion.
- Staff responses should not include private attribution unless the staff member intentionally chooses to disclose it.

## Storage model

MongoDB collections:
- `suggestx_config`: one document per server for staff role IDs, enabled state, and optional audit channel.
- `suggestx_panels`: one document per configured panel.

There is deliberately no suggestion-history collection and no voter collection. Suggestion posts are the source of truth in Discord. Deleting a Discord suggestion removes it from the bot's available record; there is no automatic database recovery, historical leaderboard, or permanent suggestion archive.

## Operational notes

- Persistent buttons use stable custom IDs and are re-registered at startup.
- A suggestion is identified by its Discord message ID and channel.
- Panel deletion removes its configuration; an old panel message may remain visible, but its button will no longer submit.
- Per-member panel cooldowns are process-local (not MongoDB history) and reset when the bot restarts.
- MongoDB calls are run off the event loop with `asyncio.to_thread`.
- The bot does not request Message Content Intent.
- SSE Bot Core is not copied into this repository; install the shared package separately.
