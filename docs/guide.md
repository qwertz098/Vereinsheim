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

**Joining again:** open a former member, enter *Joins again on* (after the last leaving day) and *Join again*. The member keeps their record and member number and gets a new membership; the earlier ones are listed under the dates, with their fees, admission fees and consents. Add the departments again in the form. Entered by mistake? *Take back the joining again* shows what goes (the new membership's departments and open admission fees) and, once confirmed, makes the last membership current again; this is refused once a final fee run charged anything for the new membership (cancel that run first). A new membership can start the day after the leaving day at the earliest. Dates of an earlier membership are corrected with *Correct* beside the list, then *Save*.

### Families

A family brings members together, for example for a family rate; each person stays a member of their own. Under *Families* › *New family* add the members (search as you type) and mark who pays, or *Nobody pays yet*. A member from another family moves into this one; if they paid there, that family has no payer until you choose one. Removing someone from the family keeps them in the club; deleting the family too.

### Structure

Departments and groups are optional: a club can use both, only groups, only departments, or neither. Under *Structure* you add, rename, move and delete them. A department that ever had members cannot be deleted (rename it instead); a group can, its members stay in the club.

**Contact persons:** the club, each department and each group have a contact person and a deputy. What a level leaves empty comes from the level above, shown as "(from the department)" or "(from the club)". *Change* picks a member by typing a name; *Take from above* empties it again, so the one from above applies (shown in italics with where it comes from). Contact person and deputy are two different people.

## Fees and SEPA

*Fees* appears when the module is on (Settings › Modules).

### Settings

- **Periods:** month, quarter, half year or year, and the month the fee year starts. Fees are collected after a period, when joinings and leavings are known.
- **Notice:** weeks before the end of a period. On a member, *Work out the leaving date from the notice* fills in *Member until*: the end of the period if the notice came in time, else the end of the next one.
- **Joining or leaving during a period:** pay per month (a started month in full) or the whole period.
- **Creditor:** the club's name, IBAN, BIC and creditor identifier (from the Deutsche Bundesbank), and the purpose on the statement.

### Rates

A rate is an amount per period from a start date on; a newer rate of the same kind takes over from its day, older ones stay listed. The **base fee** applies to every member; **department rates** come on top for members of that department. **Categories** reduce a rate: with an age range (e.g. children 0–17) by the age on the first day of the period, otherwise chosen on the member. A **family rate** replaces the individual rates of a family's members, and everything a family owes is collected from its payer. On a member, *Fees* sets the category by hand, marks them exempt (honorary members) or as **paying in cash**: what a cash payer owes stays in the fee run as an open item, never in the SEPA file (the receipt comes with the payment feedback). In a family the payer's choice counts: on the other members the box is locked, with a link to the payer.

### Admission fees

A rate of the kind *Admission fee* is charged once: the club's base amount on joining the club, a department's amount on joining that department, each optionally per category (by the age on the joining day). Under *Settings* › *Admission fees* choose from which joining day on they are charged; joinings before were settled before Vereinsheim, empty means no admission fees. They go into the next fee run of the payer (or are paid in cash) and are listed on the fee runs page until then. Someone who joins again owes the admission fee again; coming back to a department within the same membership does not, even if the department's dates are corrected or entered again later. On the member, *Waive* lets you waive it in full or in part, always with a reason; *Take back waiver* undoes it. A charged admission fee can no longer be waived; if its run is cancelled, it is due again. When a run is made final, the admission fees in its SEPA file and those of cash payers count as charged; those of payers with a problem (no mandate and the like) stay due for their next run. Correcting a joining date takes the waiver along.

### A fee run

1. *Fee runs* › pick a day in the period › *Make draft*. Nothing is collected yet. Under *Settings* › *Fee runs* you choose: **by hand** (the default of a new installation: nothing appears by itself) or **make a draft automatically**, from the period starting on a day you give (the start of the current period is suggested; earlier periods were settled before Vereinsheim and never get an automatic draft). Then **the night after a period ends Vereinsheim makes the draft itself** (if the period has no run yet and someone owes something), marked *made automatically*, with a notice on top of the fee runs and a number on *Fees* in the menu; *Later* hides the notice until tomorrow. A draft you delete is not made again.
2. Check the list: who pays how much for whom. Payers without a complete SEPA mandate (IBAN, mandate reference, date signed) are marked; complete the data and *Compute again*, or collect from them another way.
3. Choose the collection date (a bank business day at least two business days ahead; if it does not fit, the first possible day is put in) and *Make final and write SEPA file*. If members, rates or bank data changed since the draft was computed, Vereinsheim asks you to compute it again first. *Download SEPA file* and upload it in the club's online banking (SEPA direct debit, file upload).

**Good to know:** one main run per period; a period that has not ended yet only after a question. Who joins after the main run is collected by a *supplementary run* of the same period (only what has not been collected yet). A final run is never deleted: if the bank refuses the file, *Cancel run* with the reason, correct, and make the period again; the cancelled run stays for the record. Payers who cannot be collected by direct debit stay in the run, marked with the reason (no mandate, a mandate not used for 36 months, an IBAN from outside the EEA without address and BIC, a family without payer); cash payers are listed apart. A run of cash payers only is made final with *Finish (cash payers only, no SEPA file)*, without a collection date. The run list shows each run's total, and for runs with cash payers how much of it is cash and how much direct debit. *Cancel run* asks for the reason right below the button. The SEPA file holds IBANs: it is stored encrypted, and every download is written to the audit log.

## Sign-ups

*Sign-ups* appears when the module is on. **New sign-up link:** write for whom (only you see it), *Make link*, copy it and pass it on by e-mail, chat or in person. It works once, for 30 days; the person can reload the page or come back later in the same browser tab without losing what they typed. The person fills in their data (for children also a parent), the bank account with the SEPA mandate (when the club collects fees by direct debit) and answers the consent texts. Nobody can read anything through the page: it only sends.

**Received sign-ups:** open one, check it, choose the joining date and *Accept as member*: the member is made with contacts, bank data, the mandate (signed on the day of the sign-up) and the consent answers. If the person may already be a member (same name and birth date), the sign-up says so. For a child, the parent who filled it in is recorded as the one who gave the consents and the mandate. After accepting, the sign-up keeps only what proves the declarations (answers, mandate, date); deleting the member deletes it too. *Delete sign-up* removes everything the person entered. Sign-ups not accepted are deleted after 90 days (changeable under *Settings* on the same page), and so are done links; unused links can be *withdrawn* or deleted at once.

**Settings:** how long sign-ups are kept, and whether confirmation links show members their earlier answers (off by default: the page greets them by first name only). The server can fix the latter with `VH_CONSENT_PREFILL`.

## Consents

**Texts:** privacy information, club rules, photos and whatever else members agree to or acknowledge, each in English and German. *Required* texts must be agreed to join. A changed wording is published as a **new version**; old versions stay as proof of what people agreed to (*Versions*), and everyone counts as open for the new one. Only a typo or a better wording? Tick *Only a correction*: the answers given stay valid. A text no longer needed is *no longer asked* (its answers stay; *Ask again* brings it back). On a member, every answer ever given is kept with its version.

**Open answers:** which of today's members have not answered the current versions, or declined. Choose members and *Make confirmation links*: each gets a personal link (60 days) to answer on their phone; send it by e-mail or WhatsApp. For members without e-mail, the coach asks and the answer is recorded on the member (*Received on paper*, with who took it).

**Good to know:** for running the membership itself no consent is needed (contract), only the information; consents matter above all for photos and publications. This is no legal advice.

## Messages

*Messages* appears when the module is on. It sends e-mails and WhatsApp messages to members, and to their contacts who receive club messages (parents of children; *Gets club messages* on the contact).

### Writing a message

1. *New message* › choose who: **groups** or **departments** (search as you type, several possible), **chosen members**, or the **whole club**. Groups, departments and the club mean today's members; members chosen by name get it whatever their status. Untick *Also to contacts* to leave the parents out.
2. Choose the **way**: *E-mail only*, *WhatsApp only*, *E-mail and WhatsApp* (both to everyone), or *WhatsApp, else e-mail* (WhatsApp where it reaches the person, e-mail for the others).
3. Choose the **kind**: *Information* (news, training cancelled …) or *Obligatory* (fees, invitations to the general meeting, anything members must get). Members and contacts who unsubscribed from information do not get information; obligatory messages reach everyone. Use *Obligatory* only for what really is.
4. Write the subject and the text. One text for everyone, there is no translation; e-mails get a short footer in the recipient's language (the member's language, else yours) saying why they get it, and information e-mails a personal link to unsubscribe. Subject and names are one line each (no line breaks).
5. *Show recipients*: the list says who gets it by which channel and who cannot be reached, and why (no e-mail address, no WhatsApp consent, no phone number, no mobile number, a number without country code, unsubscribed from information). Someone who is a contact of two children appears once, and an address shared by several people gets one message that names them all ("Also for: …"). Changing the text afterwards keeps the list; changing who, the way or the kind needs *Show recipients* again. *Send* stays off while a point in red is open (no subject for e-mails, text too long for the WhatsApp template, a way not set up).
6. *Send*. E-mails go out in the background; the page shows the progress and about how long the rest takes, and you can leave it meanwhile. Until you send, the draft stays in the browser tab (also after a reload).

Right before each message goes out, Vereinsheim checks again whether the person still agrees (WhatsApp consent, *Gets club messages*, not unsubscribed) and whether the address is still the same; if not, they are *not sent* with the reason.

**Unsubscribing:** an information e-mail ends with a personal link (*No more information from the club …*). It opens a page that shows only the first name and a button; one click unsubscribes the member or contact from information (for everyone sharing that address). The link needs the public address of the site (`VH_PUBLIC_URL`); without it the e-mail asks to reply instead. The board can switch it back on the member form (*Unsubscribed from information messages*, also per contact).

**Who gets WhatsApp:** only people with a WhatsApp consent date (on the member or the contact) and a mobile number. Numbers written nationally (0170 …) get the country code of the member's country; for other countries write the number with + and country code. "+49 (0)170 …", "+49 0170 …", "0049 …" and "49 170 …" are all understood; numbers far too short or too long, or with digits of another script, count as unusable.

### WhatsApp without a club number (default)

Coaches and the board send from their own WhatsApp; Vereinsheim sends nothing to Meta. After *Send*, the message lists everyone to reach by WhatsApp with **Open WhatsApp**: on the phone it opens WhatsApp with the text filled in, you only press send. When you come back, the page asks *Sent to …?*: *Yes, tick off* ticks them off. *Only those still open* hides the ones done. A very long text does not fit into the link: then copy it first (*Copy text*) and paste it in each chat. For your own WhatsApp group, *Copy text* and paste it there.

**Coaches** do not reach the administration (it is only open over VPN). They will send to their own groups through their personal coach link (with the attendance lists, step 5), only to members and parents who agreed to WhatsApp messages.

### WhatsApp over the club's own number

Under *Messages › Settings* choose *Over the club's own number* and enter the **phone number ID** and the **access token** of the club's WhatsApp Business account (Meta Business Suite › WhatsApp › API setup). The server then sends each message itself, in the background like e-mail. A "group" message is a single message to each person; there are no WhatsApp groups.

The access token is checked when saved (letters, digits and `_ - . |` only); it is stored encrypted and never shown or logged.

**Good to know:** Meta delivers free text only within 24 hours after the person last wrote to the club's number. Otherwise it takes only **approved templates**: create a template with one text parameter in the body (for example "News from the club: {{1}}"), have it approved, and enter its name **and its language** exactly as approved at Meta (for example `de` or `en_US`; Meta keeps a template per language, so the language is required with a template). The message then goes in as that parameter; line breaks become " · ", and 900 characters with the subject is the limit (a longer text cannot be sent). Meta charges per conversation, see Meta's price list.

Errors that would hit every further recipient stop the message (token or number wrong, template missing or in another language, Meta's rate limit, Meta not answering); the rest stays open for *Continue sending*. Switching WhatsApp back to *From your own phone* also stops sending over the club number. The Graph API version is built in and raised with Vereinsheim's releases; the field *Graph API version* only overrides it.

### The log

*Sent* lists every message with its state, 50 per page (*Older*, *Newer*). Open one to see each recipient with channel and status (sent, failed with the reason, not sent with the reason, to send by hand, opened in WhatsApp, sent by hand). **Continue sending** tries again everyone who failed or was left when sending was stopped; **Stop sending** stops a running message at the next recipient, **Delete from log** removes it (after a stop, once the last recipient is done). Several messages being sent at the same time take turns.

If the server was stopped or restarted while sending, the message shows *interrupted*; continue it by hand (so nobody gets it twice). Recipients the server was just handing over when it stopped are *unclear*: they may have got it. *Continue sending* then asks: *count them as sent* or *send to them again*.

**Retention:** the text of a message, the addresses and the error texts are deleted after 90 days (*Settings › Retention*), checked at start and every hour; who got it and when stays in the log.

### Settings

- **E-mail (SMTP):** server, port and encryption (STARTTLS on port 587 or TLS on 465), username and password of the club's mailbox, the sender address and name, an optional reply address, and how many e-mails per minute (most providers limit this). The password is stored encrypted and never shown again; leave the field empty to keep it. A login without encryption is refused unless the mail server runs on the same machine (localhost). Addresses with special characters in the domain (bücher.de) work; special characters before the @ only if the mail server supports them (SMTPUTF8), otherwise that recipient fails with this reason.
- **Send a test** to your own address before the first message (save changes first; at most five tests in ten minutes). Connection problems are shown as "no connection to the server" without the server's own words.

## Settings

### Club look

Name, short name, two colours and the logo of the club. They appear on the sign-up portal, the attendance lists, in e-mails and on the website. The main colour is used for buttons and lines; text on it turns black or white, whichever reads better.

- **Change:** edit and *Save*; only what you changed is saved. **Remove the logo:** *Remove logo*, then *Save*.
- The logo may be at most 200 KB (PNG, JPEG, WebP or SVG, SVG saved as UTF-8). A PNG, JPEG or WebP picture larger than 1024 pixels is scaled down when you choose it.
- **Your club instead of Vereinsheim:** the app comes as *Vereinsheim* with its own mark (a roof over three people). Your club's name and logo replace it everywhere: page header, sign-in, public pages, the page title and link previews (for example when a sign-up link is shared in WhatsApp), the icon in the browser tab and the app icon on the phone. For the icons Vereinsheim places your logo on a white square, so a wide or transparent logo also makes a proper icon; in the page header the logo sits on a small white background, so a dark logo stays visible in dark mode. Without a logo of your own the club gets the Vereinsheim mark in its two colours: the second colour is the person in the middle; if it is close to the main colour, that person gets an outline. *Preview* shows the header and the icons as they will appear, before you save, and says whether the stored or a newly chosen logo is shown. Once your club has its own name or logo, a small link "Made with Vereinsheim" at the foot of the pages leads to Vereinsheim's source code.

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
