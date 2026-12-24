# Host Safeguard for free

You end up with one public URL that serves both the site and the API.

| Piece | Service | What the free plan gives you |
|---|---|---|
| Site and API | [Render](https://render.com) free web service | 750 hours a month, enough for one service all month |
| Database | [Neon](https://neon.com) free Postgres | 1 GB, no time limit |
| Model | [Groq](https://console.groq.com) free API key | Rate-limited free requests |

Free plans change, so glance at each pricing page when you sign up. Neither Render
nor Neon should need a card. **Don't add one**: Render says it charges for overuse only
when a payment method is on file. Without one, it pauses the service instead.

## 1. Put the code on GitHub

Commit and push this repository. Check first that `git status` does not list `.env`.

## 2. Create the database

1. Sign up at [neon.com](https://neon.com) and create a project. Pick the **Singapore**
   region to match `render.yaml`, or change both to somewhere nearer your users.
2. Press **Connect** and copy the connection string. It starts with `postgresql://`.
   Treat it like a password.

Tables are created automatically when the app first starts.

## 3. Create the web service

1. Sign up at [render.com](https://render.com) with GitHub.
2. Press this button, or choose **New > Blueprint** and select this repository:

   [![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/HitenAnand2207/LLMsafeguard)

3. Paste the Neon connection string into `DATABASE_URL`. It is the only value you need to give.
4. Apply it. The first build takes a few minutes.

Anyone can sign up at first, and each account uses its own Groq key. To make it invite only, open
the service in Render, go to **Environment** and add `SIGNUP_CODE` with a code of your choice.

If Blueprints are not available to you, choose **New > Web Service** instead, select the
repository, pick **Docker** and the **Free** instance type, set the health check path to
`/health`, and add every variable listed in `render.yaml` yourself. For `SECRET_KEY`, use
the output of:

```
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## 4. Check it

1. Open your `https://….onrender.com` address and create your account. Save the recovery code.
2. In **Settings**, save a Groq key from [console.groq.com/keys](https://console.groq.com/keys).
3. In **API keys**, create a key. Then run the example from **Connect an app**.

## What to expect from free hosting

- **The first visit after 15 quiet minutes is slow.** Render puts the service to sleep and
  takes about a minute to wake it. Everything is quick after that.
- **You can keep it awake** with a free uptime monitor that requests `/health` every
  10 minutes. That uses about 744 of the 750 monthly hours, so only do it if this is the
  only free service in your Render workspace. `/health` does not touch the database, so
  Neon can still sleep.
- **Nothing is lost on restart.** All data lives in Neon. The app refuses to start in
  production without `DATABASE_URL`, because Render erases its own disk.
- **Run one instance.** Rate limits are counted in memory.

## Looking after it

- Never change `SECRET_KEY`. If you do, saved Groq keys can't be read and must be re-entered.
- Pushing to the main branch redeploys the site.
- There are no reset emails. Someone who loses both password and recovery code loses the account.
- New *tables* are created automatically, but changing a column of an existing table needs a
  manual SQL change in Neon.

## Your own domain

`onrender.com` addresses are free and include HTTPS. A custom domain costs money to register,
but Render can serve one you already own.
