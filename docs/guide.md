# User guide

*German version: [de/guide.md](de/guide.md)*

## Getting started

**What you need:** the administration's address (for example `https://verein.example.org:8443/admin`) and a login. The administration holds bank data, so it opens only through the club's VPN (WireGuard) or in the local network. Elsewhere the page says so: switch on the VPN and reload.

**The very first time** the page asks for the first administrator: username, name and password (at least 10 characters, twice). More administrators are added later under *Settings › Administrators*.

**Sign in** with your username and password. You stay signed in on this device for 30 days or until you sign out (top right). After five wrong passwords for a username, sign-in for it pauses for 15 minutes.

**Password forgotten?** Another administrator sets a new one (*Edit* in your row). If you are the only one, the server's operator runs `docker compose exec app python -m app.cli set-password <username>`.

**Language:** the switch at the top changes the language at once and keeps it for your account.

## Settings

### Club look

Name, short name, two colours and the logo of the club. They appear on the sign-up portal, the attendance lists, in e-mails and on the website. The main colour is used for buttons and lines; text on it turns black or white, whichever reads better.

- **Change:** edit and *Save*; only what you changed is saved. **Remove the logo:** *Remove logo*, then *Save*.
- The logo may be at most 200 KB (PNG, JPEG, WebP or SVG).

### Modules

Everything except the member list is a module you can switch off if your club does not use it: fees and SEPA, the sign-up portal, attendance lists, messages. A module switched off disappears from the app; its data stays and is back when you switch it on again.

### Administrators

Everyone who works in the administration has their own login. For now all administrators have the same rights.

- **Add:** fill in username, name, e-mail and a first password (at least 10 characters, twice), then *Add*. Tell the person the password; they change it under *My account*.
- **Change** someone's name or e-mail, or give them a **new password** when they forgot theirs: *Edit* in their row. A new password ends their sign-ins.
- Your own row leads to *My account*: you change your own password there, and you cannot disable or remove yourself.
- **Disable** someone for a while: *Disable*. They are signed out at once and their API tokens stop working; *Enable* brings everything back.
- **Remove:** *Delete*. Their sign-ins and API tokens end.

**Good to know:** the last active administrator can be neither disabled nor removed, so the club never locks itself out.

### API tokens

An API token lets a script or an AI agent use every function of Vereinsheim, acting as the administrator who made it. That is how member data from an Excel file is taken over once: an AI reads the file and creates the members through the API.

- **Create:** a name that says what it is for, then *Create token*. Copy the token at once; it is shown only this once.
- **Delete** a token you no longer need: whatever uses it stops working at once.
- Every function is listed under *Settings › API reference*; scripts read the full description from `/api/openapi.json`.

### My account

Your name, e-mail and language, and your password (the current one is needed to set a new one; the new one twice). A new password signs you out on your other devices.
