# User guide

*German version: [de/guide.md](de/guide.md)*

## Getting started

**What you need:** the administration's address (for example `https://verein.example.org:8443/admin`) and a login. The administration holds bank data, so it opens only through the club's VPN (WireGuard) or in the local network. Elsewhere the page says so: switch on the VPN and reload.

**The very first time** the page asks for the first administrator: username, name and password (at least 10 characters, twice). More administrators are added later under *Settings › Administrators*.

**Sign in** with your username and password. You stay signed in on this device for 30 days or until you sign out (top right). After five wrong passwords for a username, sign-in for it pauses for 15 minutes.

**Password forgotten?** Another administrator sets a new one (*Edit* in your row). If you are the only one, the server's operator runs `docker compose exec app python -m app.cli set-password <username>`.

**Language:** the switch at the top changes the language at once and keeps it for your account.

## Members

### The member list

*Members* shows today's members, including those who gave notice. Type in the search field and the list follows as you type: parts of a name in any order, the member number, place, e-mail, phone or the name of a contact (a parent); upper and lower case and accents do not matter ("muller" finds Müller). Above the list you choose former members, all members, or one department or group; the address keeps the filter, so the back button and a reload show the same list.

### Adding and changing a member

*New member*: first name, last name and the joining date are enough; the member number is the next one unless you type one (a number is never given twice, also not after a member was deleted). Everything else can follow later. Leaving the form with unsaved changes asks first.

- **Departments** (if your club has them) have their own from and until dates within the membership; fees will follow them. Two memberships in the same department may not overlap.
- **Groups:** a member can be in several groups, in each as participant, coach or helper.
- **Contacts:** parents or guardians of children, emergency contacts and others, each with phone and e-mail. *Gets club messages* means messages to the member also go to this contact (for children: to the parents).
- **WhatsApp:** tick it when the person agreed to messages by WhatsApp; the date of the agreement is kept.
- **Bank and SEPA mandate:** account holder, IBAN, BIC, mandate reference and the date the mandate was signed. The IBAN is checked (country, length, check digits), stored encrypted and shown masked; *Show IBAN* shows it in full and is noted in the audit log. Type a new IBAN to replace it; *Remove bank data* deletes it when you save. The mandate reference is M-<member number> unless you type one; references are unique, also regardless of case.

**Leaving:** enter *Notice received on* and *Member until*. Until that day the member stays in the list marked *gave notice*, then moves to *Former members*; their department memberships end on the same day. Someone who joins later is listed under *Joining later* until their first day. **Delete** is for someone entered by mistake, or whose data must go entirely.

### Families

A family brings members together, for example for a family rate; each person stays a member of their own. Under *Families* › *New family* add the members (search as you type) and mark who pays, or *Nobody pays yet*. A member from another family moves into this one; if they paid there, that family has no payer until you choose one. Removing someone from the family keeps them in the club; deleting the family too.

### Structure

Departments and groups are optional: a club can use both, only groups, only departments, or neither. Under *Structure* you add, rename, move and delete them. A department that ever had members cannot be deleted (rename it instead); a group can, its members stay in the club.

**Contact persons:** the club, each department and each group have a contact person and a deputy. What a level leaves empty comes from the level above, shown as "(from the department)" or "(from the club)". *Change* picks a member by typing a name; *Take from above* empties it again, so the one from above applies (shown in italics with where it comes from). Contact person and deputy are two different people.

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
