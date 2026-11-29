# SMOKE HUB Access

Telegram access-management bot for two separate groups:
- Main SMOKE HUB group for couriers
- Private SMOKE HUB | ADMIN group for administrators

The bot issues one-use invite links and can revoke membership from the selected group.

## Important Telegram limitation

Telegram does not support hiding individual forum topics from selected members inside one group. This project uses two separate groups to keep admin discussions private.

## Requirements

- Python 3.12
- A bot created with @BotFather
- Bot is administrator in BOTH groups
- Bot permissions: Invite Users, Ban Users, and Manage/Approve Join Requests
- Owner's numeric Telegram ID
- Numeric IDs of both groups

## Configure Railway

1. Push this project to a private GitHub repository.
2. In Railway, create a project and deploy from that GitHub repository.
3. Add a Railway Volume mounted at `/data`. This is required because the SQLite database must persist across deploys/restarts.
4. Add these Variables in the Railway service:

   - `BOT_TOKEN`: token from BotFather (keep secret)
   - `OWNER_ID`: your numeric Telegram user ID
   - `DATABASE_PATH`: `/data/smoke_hub.sqlite3`

5. First deploy with only `BOT_TOKEN`, `OWNER_ID`, and `DATABASE_PATH` set. The group ID variables may be omitted for this first boot.
6. After the bot starts, send `/chatid` in each group. Copy the two numeric IDs.
7. Add these Railway Variables:
   - `MAIN_GROUP_ID`: numeric ID of the courier group (usually starts with `-100`)
   - `ADMIN_GROUP_ID`: numeric ID of the private admin group (usually starts with `-100`)
8. Redeploy. Check the deployment logs for `Starting @SmokeHubAccessBot`.

## Get chat IDs

After setting the bot as administrator in both groups, send `/chatid` in each group.
The bot will reply with that chat's numeric ID. If it does not respond, check that it is an administrator and that commands are allowed in the group.

## Use

Open your bot in a private chat and press Start.

- `/start` — owner control panel
- `/add` — enter a numeric Telegram ID, then choose Courier or Admin
- `/remove` — enter an ID, then choose which role/group to revoke
- `/users` — list users recorded by the bot
- `/chatid` — show current chat ID
- `/cancel` — cancel an in-progress action

The target user must open the bot and press Start before the bot can send them a private invite link. If the bot cannot message the user, ask them to press Start and repeat the /add flow.

## Notes and limitations

- Invitations use Telegram join requests. The bot approves only when both the invite link and the joining user's Telegram ID match the pending invitation stored in SQLite. Forwarding the link to another person will not grant access.
- `/remove` bans and immediately unbans the user in the selected group. This removes their current membership and prevents the old invite link from remaining useful; create a fresh invite if access is granted again.
- The database records issued/revoked access entries. It does not automatically sync all existing group members.
- The bot only accepts management commands from `OWNER_ID`.
- Keep the GitHub repository private and never commit `.env` or the bot token.
- For local testing, copy `.env.example` to `.env`, fill values, install requirements, then run `python -m app.main`.
