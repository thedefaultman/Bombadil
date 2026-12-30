# Setting up: you sign in, Bombadil does the rest

> **Status:** Shipped
> **Code:** `src/bombadil/connect/setting_up.py` (new), `connect/tools.py`, `browserd/tools.py`, `hands.py`, `service.py`, `leaving.py`, `share/bombadil/leaving.toml`, `agentd.py`, `providers.py`, `share/skills/bombadil-connect/SKILL.md`
> **Design:** this page. It changes [Messages and connections](messages-and-connections.md) and the walk that [CONNECT.md](../CONNECT.md#slack-through-a-private-internal-app) describes
> **Decided by:** the owner asked that Bombadil drive the browser and set things up itself, with only the sign-in left to them, and chose "it does all the setup, sending and paying stay mine" (2026-12-27). The rest are defaults
> **Verified:** 2026-12-27 against the change that adds this page, by its tests with imitation pages in a real Chromium. No run has been made against Slack's, Google's or a work tool's live pages

You type `connect slack`. The browser slides in on Slack's page and the pill says what Bombadil is doing.
Slack asks you to sign in: Bombadil says so and waits, and you type your email, the code from your inbox,
nothing else. The moment you are in, Bombadil carries on by itself. It picks your workspace, creates the
app, makes the app's token and keeps it where nothing reads it back, installs the app, presses Allow, keeps
the second token, and says "Slack is connected to “Acme”." You did not press Continue, and you did not say
continue.

This changes one rule of the walk that was there: the recipe pointed and you pressed. Now the agent presses
everything a setup needs, in the connections Bombadil knows. It does not change the rule that only your press
reaches other people, and it does not change who holds the keys.

## The rules

1. **Signing in is yours, and only that.** A password, a code, a picture puzzle or a passkey is typed by you.
   Every other press that setting a connection up needs is Bombadil's.
2. **It waits for you and goes on by itself.** When it gives you the browser for a sign-in it watches for the
   sign-in to be over, then takes the browser back. You do not have to tell it you are done. The row's Done
   does the same.
3. **The presses it may make are named, page by page.** `leaving.toml` lists, for each connection, which
   buttons on which pages are part of setting it up. Nothing else is eased, and the list counts only while the
   turn is setting that connection up because you asked for it.
4. **A consent page is pressed only when the way there is Bombadil's own.** It presses Allow on the page a
   service's own settings led to, or on a page whose answer goes back to a program on this computer. A link
   in a message does not count.
5. **Keys go from the page to the store.** `connect_key` moves a token or a private link from the page into
   the connection service. The model never sees it, and no picture of the screen is taken while one shows.
6. **Sending, paying and deleting stay yours.** Nothing here presses Send, Post, Pay, Delete, Revoke or
   Regenerate, and asking an administrator to approve an app is yours.

## Build these first

**1. Slack, end to end.**
What you see: the scene above. Why first: it is what failed. What changes: `connect_start` and `connect_key`
tools, the setup list in `leaving.toml`, the wait for your sign-in, both shapes of Slack's app pages.

**2. The work tools and calendars.**
What you see: the same for `connect linear`, `connect notion`, `connect jira`, `connect todoist`,
`connect clickup` and `connect calendar`. What changes: their lines in the setup list, the link-taking of
`connect_key`.

**3. The walk stays for when there is no AI.**
Signed out or resting, `connect slack` points and you press, as before.

## Defaults I picked

**Does the agent press "Allow" on any site you ask it to?** No. Only on the connections listed. A page or a
message could talk the model into allowing a stranger's app into your account. Options not taken: allow it
everywhere after you asked once; ask you each time.

**What happens when you typed nothing about the service?** The tools refuse. A mail or a page that says
"connect Jira" cannot start a setup. Your own words in the conversation have to name it.

**Where does the walk go when the AI is there?** `connect slack` becomes an ask to Bombadil, as if you had
typed it, and the card's Connect button does the same. The walk runs only when no AI can.

**Outlook's Publish.** Bombadil presses it, because publishing is what makes the private link and you asked
for the calendar to be connected. Anyone with the link can read the calendar, so it says so when it is done.

## Cut, and why

- **Pressing Allow on mail's sign-in.** Thunderbird asks for it in its own window, which the hands cannot reach.
  It is part of the sign-in you do there.
- **A Slack app made with configuration tokens or the Slack CLI.** It needs a token you would have to fetch
  from a page first, which is more for you to do, not less.
- **A flag that lets the hands press everything.** It would make the guard a setting. The guard keeps being a
  list you can read.

## Checked

- 2026-12-27: Slack's app pages moved while this was built. After an app is made it redirects to
  `app.slack.com/app-settings/<team>/<app>/general`; install and token pages partly stay on `api.slack.com`.
  Both shapes are handled. The redesigned dialogs (the token's name and scope) were read from Slack's
  documentation, not from a live account.
