# Telegram Video Bot

## Render settings
- Runtime: Python
- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn main:app`

Environment variables:
- `BOT_TOKEN`: your BotFather token (keep secret)
- `ADMIN_ID`: your Telegram numeric user ID

Admin commands:
- Send a video to the bot, then send its title.
- `/adminlist` lists saved videos and IDs.
- `/delete ID` deletes a video.
- `/adminhelp` shows admin instructions.

Note: SQLite on a free ephemeral host may reset after redeploy/restart. Configure persistent storage or an external database before relying on long-term storage.
