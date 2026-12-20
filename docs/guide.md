# User guide

*German version: [de/guide.md](de/guide.md)*

## Getting started

**What you need:** the administration's address (for example `https://verein.example.org:8443/admin`) and a login. The administration holds bank data, so it opens only through the club's VPN (WireGuard) or in the local network. Elsewhere the page says so: switch on the VPN and reload.

**Sign in** with your login and password. You stay signed in on this device for 30 days or until you sign out (top right). After five wrong passwords, sign-in pauses for a few minutes.

**Language:** the switch at the top changes the language at once. Your own choice is kept under *Settings › My account*; without one, the browser's language is used.

## Settings

### Club look

Name, short name, two colours and the logo of the club. They appear on the sign-up portal, the attendance lists, in e-mails and on the website. The main colour is used for buttons and lines; text on it turns black or white, whichever reads better.

- **Change:** edit and *Save*. **Remove the logo:** *Remove logo*, then *Save*.
- The logo may be at most 200 KB (PNG, JPEG, WebP or SVG).

### Administrators

Everyone who works in the administration has their own login. For now all administrators have the same rights.

- **Add:** fill in login, name, e-mail and a first password (at least 10 characters), then *Add*. Tell the person the password; they change it under *My account*.
- **New password** for someone who forgot theirs: *New password* in their row. Their sign-ins on other devices end.
- **Disable** someone for a while: *Disable*. They are signed out at once and their API tokens stop working; *Enable* brings everything back.
- **Remove:** *Delete*. Their sign-ins and API tokens end.

**Good to know:** the last active administrator can be neither disabled nor removed, so the club never locks itself out.

### API tokens

An API token lets a script or an AI agent use every function of Vereinsheim, acting as the administrator who made it. That is how member data from an Excel file is taken over once: an AI reads the file and creates the members through the API.

- **Create:** a name that says what it is for, then *Create token*. Copy the token at once; it is shown only this once.
- **Delete** a token you no longer need: whatever uses it stops working at once.
- The API is described at `/api/docs` on the administration's address.

### My account

Your name, e-mail and language, and your password (the current one is needed to set a new one).
