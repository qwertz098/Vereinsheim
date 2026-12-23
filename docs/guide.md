# User guide

*German version: [de/guide.md](de/guide.md)*

## Getting started

**What you need:** the administration's address (for example `https://verein.example.org:8443/admin`) and a login. The administration holds bank data, so it opens only through the club's VPN (WireGuard) or in the local network. Elsewhere the page says so: switch on the VPN and reload.

**The very first time** the page asks for the first administrator: username, name and password (at least 10 characters, twice). More administrators are added later under *Settings › Administrators*.

**Sign in** with your username and password. You stay signed in on this device for 30 days or until you sign out (top right; on a phone in the menu). After five wrong passwords for a username, sign-in for it pauses for 15 minutes.

**Password forgotten?** Another administrator sets a new one (*Edit* in your row). If you are the only one, the server's operator runs `docker compose exec app python -m app.cli set-password <username>`.

**Finding a page:** the menu at the top shows the pages your account may open, for the parts your club uses (*Settings › Modules*). Up to six pages stand side by side; with more they are in groups: *Members*, *Money*, *Sport*, *Club* and *Communication* (a group with only one page is that page itself). On a phone or a narrow window one button names the open page and opens the whole menu, with help, language and *Sign out* below it. A number says that something waits there. The slider symbol opens the *Settings*.

**Language:** the switch at the top (on a phone in the menu) changes the language at once and keeps it for your account.

## Procedures

*Club › Procedures* leads through four larger tasks, one step after the other: the **first set-up**, a **new coach**, a **change of coach** and a **change of the board**. The board can start all four, member management the two about coaches. Once the first account is created in the browser the first set-up opens by itself.

### How it works

- Every step says what it is about, what is still missing and what to think of outside the app. The right form is in the step or one link away; on the other page a bar at the top leads back.
- Many steps are **ticked by themselves**, because the app sees that they are done (a group is assigned, keys are back, the old link has ended). For the others use *Done, next*. *Not needed* skips a step, *Do later* leaves it open, *Take back* removes a tick, whoever made it.
- The order is free: open any step in the list. If something typed in a step is not saved yet, the page asks before it goes on.
- A procedure can be left at any time. It stays under *Under way* with everything ticked so far, and anybody with the same rights can go on with it. A step your account may not do says so and shows no details; once somebody with the right role has done it, you can tick it.
- Steps for modules that are switched off do not appear.
- *Finish procedure* is the last step, also when something is still open; *Open again* takes it back. Finished procedures are deleted after a year, those nobody touched for two years too. A member who is archived or deleted leaves the procedures; one that is only about this coach (new, or handing over) is deleted with them. Deleting a procedure never undoes what was done in its steps.

### First set-up

Set-up file (see *Switching to Vereinsheim*), name and look, modules, letterhead, departments and groups, members, fees, e-mail, imprint and privacy, accounts, backups. For *Accounts* two people with the role *Board* are expected, so that nobody is locked out.

### New coach

Choose the member, or add somebody who is not a member yet with a few details; they become an ordinary member at once. Then: contact details, proof and licences, groups, payment, keys and equipment, personal link, and a list of what to talk about. *Assign groups* enters the coach from the first day on, and as contact person where a group has none. The personal link can be made from the first day on.

### Change of coach

Choose who hands over and, if known, who takes over; a successor can be added later. *Hand over groups* sets the last day of the one and the first day of the other together, for the groups you tick. Until the last day the old coach keeps the lists. Afterwards they can stay in the group as a participant or helper. The next steps cover contact persons, payment, the last hours, keys, the new and the old link, the message to the group and the talk between the two. Without a successor the groups are given up first; add the successor under *Change people* and tick the groups again. Ticking a group again also corrects its days (groups with different days one after another). Once groups went to a successor the people stay as they are: start another procedure for another pair.

### Change of the board

Choose who leaves and who joins; either side may be empty. The steps cover the offices, the register of associations (in Germany every change of the board that represents the club, with signatures publicly certified, usually by a notary), accounts and roles, backup key, bank, petty cash, contact persons, letterhead and imprint, mail addresses, keys, and everybody else who has to know. The hints about the register are general and no legal advice. Accounts are not tied to members, so only you can tell that this step is done.

## Members

### The member list

*Members* shows today's members, including those who gave notice. Type in the search field and the list follows as you type: parts of a name in any order, the member number, place, e-mail, phone or the name of a contact (a parent); upper and lower case and accents do not matter ("muller" finds Müller). Above the list you choose former members, all members, or one department or group; the address keeps the filter, so the back button and a reload show the same list.

### Adding and changing a member

*New member*: first name, last name and the joining date are enough; the member number is the next one unless you type one (a number is never given twice, also not after a member was deleted). Everything else can follow later. Leaving the form with unsaved changes asks first.

- **Departments** (if your club has them) have their own from and until dates within the membership; fees will follow them. Two memberships in the same department may not overlap.
- **Groups:** a member can be in several groups, in each as participant, coach or helper, *since* a day (empty: from the joining day for a new member, else today). *Leave* ends the membership in the group yesterday instead of deleting it; *Earlier groups* shows the history, so statistics and exports for an earlier day stay right. Removing a group the member was added to today takes it out completely (a correction).
- **Contacts:** parents or guardians of children, emergency contacts and others, each with phone and e-mail. *Gets club messages* means messages to the member also go to this contact (for children: to the parents).
- **WhatsApp:** tick it when the person agreed to messages by WhatsApp; the date of the agreement is kept.
- **Bank and SEPA mandate:** account holder, IBAN, BIC, mandate reference and the date the mandate was signed. The IBAN is checked (country, length, check digits), stored encrypted and shown masked; *Show IBAN* shows it in full and is noted in the audit log. Type a new IBAN to replace it; *Remove bank data* deletes it when you save. The mandate reference is M-<member number> unless you type one; references are unique, also regardless of case.

**Leaving:** enter *Notice received on* and *Member until*. Until that day the member stays in the list marked *gave notice*, then moves to *Former members*; their department memberships end on the same day. Someone who joins later is listed under *Joining later* until their first day. Former members can be **archived** (see *The archive* below). **Delete member** is for someone entered by mistake, or whose data must go entirely: only the board deletes, after typing the member's first and last name.

**Joining again:** open a former member, enter *Joins again on* (after the last leaving day) and *Join again*. The member keeps their record and member number and gets a new membership; the earlier ones are listed under the dates, with their fees, admission fees and consents. Departments and groups end with the old membership; add them again in the form. An archived member comes out of the archive when they join again. Entered by mistake? *Take back the joining again* shows what goes (the new membership's departments, groups and open admission fees) and, once confirmed, makes the last membership current again; this is refused once a final fee run charged anything for the new membership (cancel that run first). A new membership can start the day after the leaving day at the earliest. Dates of an earlier membership are corrected with *Correct* beside the list, then *Save*.

**Resting membership:** for a year abroad, parental leave or a long break, press *Let the membership rest* on the member's page, enter *Resting from* and *Resting until* and save (empty: until further notice; both days count). The person stays a member, is marked *resting* in the list and can be found there with the status *Resting*. During that time:

- **Fee:** months in which the membership rests throughout are free; begun ones cost the full fee (the share is a setting, see *Fees and SEPA*). It applies to the base fee and the department fees alike, and the payment request names the months that rested. A fee run pays nothing back, so enter the time before the period is collected; a rest that ends earlier than entered is charged by a supplementary run.
- **Vote:** rests too, a setting of each body; the invitation to the assembly still comes and says that there is no vote. Who holds an office keeps its vote in the board.
- **Work hours:** none for such months (setting). **Anniversaries:** the time counts (setting).
- **Statistics and federation report:** resting members count as members; the statistics say how many they are, the federation report can leave them out (setting).
- **Attendance:** who rests stands at the end of their role on the list, marked *resting*; *Everybody else present* leaves them out. Everybody still gets messages.

No reason is stored. Who leaves and joins again starts without a rest: an open one ends with the old membership, one planned for after the new start stays (taking back the joining again does not reopen it). A rest until further notice reminds nobody: look through the list *Resting* from time to time.

### Confirmation of membership

For a health insurer's bonus programme, an employer or another club: open the member, *Confirmation of membership* in the card *Membership*. It says who is a member since when, earlier memberships and the departments, and also when the membership rests now or ends on a day already known. Fees, groups and notes are not in it. For former members it says from when to when they were one.

- **Download as PDF:** on the club's letterhead, in the member's language. *Sign here* signs it on the screen with mouse, finger or pen, with your name and today's date under it; without that there is room to sign on paper.
- **Send by e-mail:** the same as an attachment, signed on the screen or with the note that it is valid without a signature, to the member or for a minor to a guardian. The button is there with the module *Messages*, a mail server and an address, for today's members. Change the text under *Settings › Texts*; *Sent* lists who got one.
- **Members themselves:** in the [members' area](#members-area) under *My data*, also for their children under 18. Switch it off under *Members' area › Settings*.

Each one is made anew from today's data and not kept, nor is the signature: for an e-mail it waits encrypted until that is sent, for a day at most, after which it has to be signed again; the audit log says who made one for whom.

### The archive

*Members* › *Archive* keeps former members out of sight: they appear in no list, count, search, picker (also on the website), family, message, mail list or export. Their data stays, with documents, consents and fee history, and statistics and the federation report of earlier days still count them, because they were members then. Only a member after their leaving day, or one who withdrew before the start, can be archived: *Archive* at the bottom of their page. *Take out of the archive* brings them back unchanged; *Join again* on their page does that too. The page of an archived member can still be opened (from the archive), but not changed. The archive has a search and filters (left or withdrawn, the day the membership ended, only those past retention) and works on the phone as well. The board and the membership role archive and take out; the member export offers the status *Archived* to them only.

**Always archive instead of deleting:** with this setting (in the archive, board only; off by default) *Delete member* archives a former member instead and says so; deleting a former member for good is then only possible in the archive. A current member cannot be archived; the board can still delete one entered by mistake for good (typing the name), the membership role cannot. A family's payer is neither archived nor deleted until the family has another payer.

**Retention and deleting for good:** the retention period (10 years by default, changeable in the archive) counts from the end of the year in which the membership ended, or the last fee for it was collected if that is later (the half-year's fees are collected after it ends). German law asks to keep books and records for 10 years and booking vouchers for 8 years (since 2025); member and fee records count as records, so 10 is the default. Please check with your tax adviser what applies to your club; this is no legal advice. Each night Vereinsheim marks archived members whose period is over: the archive and the member list show "N archived members can be deleted for good". **Nothing is deleted by itself.** If a part of the nightly job fails, the board sees above the member list which one and since when; the other parts still run, and it is tried again every night. *Delete for good* (board only, type the first and last name) removes the member with documents and their files, consents, contacts, sign-ups and links; the message log keeps the line but shows "(deleted person)", function addresses of the mail server drop the person (a mailbox stays locked until you delete it under *Mail*), prepared exports not fetched yet are removed, and photo tags on the website become an unknown person (the photo stays off the website until the tag is removed). Fee runs keep their lines and SEPA file, as bookkeeping, until the run's own retention period is over (the same number of years, from the end of the year its period ended); then the nightly job replaces the deleted person's name, IBAN, mandate reference, address and purpose with "(deleted person)", keeping amounts and totals. Deleting before the period ends is possible after a warning. Deleting is refused while the member is in a draft fee run, pays for a family, or (for a former member) a fee period of their membership has no final run yet, so no fees get lost. An archived member's page can be read by the board, the membership role and the treasurer; the messages role cannot open it. Backups still hold the person until they expire (14 days and 12 months); see *Backups* for the Git repository. **Restoring an older backup brings deleted people back**: delete them for good again afterwards.

### Families

A family brings members together, for example for a family rate; each person stays a member of their own. Under *Families* › *New family* add the members (search as you type) and mark who pays, or *Nobody pays yet*. A member from another family moves into this one; if they paid there, that family has no payer until you choose one. Removing someone from the family keeps them in the club; deleting the family too.

### Structure

Departments and groups are optional: a club can use both, only groups, only departments, or neither. Under *Structure* you add, rename, move and delete them. A department that ever had members cannot be deleted (rename it instead); a group can, its members stay in the club.

**Contact persons:** the club, each department and each group have a contact person and a deputy. What a level leaves empty comes from the level above, shown as "(from the department)" or "(from the club)". *Edit* picks a member by typing a name; *Take from above* empties it again, so the one from above applies (shown in italics with where it comes from). Contact person and deputy are two different people.

## Fees and SEPA

*Fees* appears when the module is on (Settings › Modules).

### Settings

- **Periods:** month, quarter, half year or year, and the month the fee year starts. Fees are collected after a period, when joinings and leavings are known.
- **Notice:** weeks before the end of a period. On a member, *Work out the leaving date from the notice* fills in *Member until*: the end of the period if the notice came in time, else the end of the next one.
- **Joining or leaving during a period:** pay per month (a started month in full) or the whole period.
- **Fee while a membership rests:** the percentage a month costs in which the membership rests throughout (0 by default: nothing). Where whole periods are charged, it must rest for the whole period. In a family a month rests only when it does for everybody. Admission fees do not change. A changed percentage applies, like changed rates, to supplementary runs of earlier periods too.
- **Family fee at most the members' fees alone:** off by default; see *Family fees* below.
- **Currency and payment:** the club's currency (euro, Swiss franc, pound, US dollar or any other ISO 4217 code), whether fees are collected by **SEPA direct debit** (euro only; can be switched off), and how many days payment requests give to pay. See *Currencies and payment requests* below.
- **Creditor** (with direct debit) or **the club's account** (without): the club's name, IBAN, BIC, address, and with direct debit the creditor identifier (from the Deutsche Bundesbank) and the purpose on the statement. Without an IBAN (a US account, say) enter the account as text; it is printed on the payment requests.

### Rates

A rate is an amount per period from a start date on; a newer rate of the same kind takes over from its day, older ones stay listed. The **base fee** applies to every member; **department rates** come on top for members of that department. **Categories** reduce a rate: with an age range (e.g. children 0–17) by the age on the first day of the period, otherwise chosen on the member. A **family rate** replaces the individual rates of a family's members, and everything a family owes is collected from its payer. On a member, *Fees* sets the category by hand, marks them exempt (honorary members) and chooses **how they pay**: *SEPA direct debit* (only when the club collects by direct debit), *transfer* or *cash*. Transfer and cash payers are never in the SEPA file; they get a payment request when the run is made final (a cash payment recorded under *Open items* gets a receipt). In a family the payer's choice counts: on the other members the choice is locked, with a link to the payer.

### Family fees

A family rate (for the base fee or a department) replaces the individual fees of the family's members there, for every month in which at least one of them belongs. It can happen that the family rate costs more than the members would pay alone, for instance a family of one, a family with one child at a reduced rate, or only one member in a department. A **draft fee run shows each such family** ("Family fee €120.00 > individual €95.00") and a note on top with *Cap family fees at the individual sum*. That button asks once in the page, then turns on the setting **Family fee at most the members' fees alone** (under *Settings* › *Periods and notice*, where it can be switched off again) and computes the draft again.

With the setting on, a family pays the lower of the two, compared apart for the base fee and each department. The individual sum is what each member would pay alone there: their own rate (category first, else the standard rate) for their own months, prorated like any individual fee. Whether the family fee is higher is decided on the exact amounts, so a difference of one cent from rounding is no reason to cap. Exempt members are not part of the family fee at all; admission fees are not affected. Without any individual rate for the base fee or in a department there is nothing to compare and the family rate stays there. If the members would pay nothing alone (all of them in a free category, say), the capped family pays nothing there: the draft says how many family fees were capped to nothing. A capped family fee says so in the run and on payment requests and pre-notifications ("family fee, 6 months, capped at the members' individual fees"), so the payer understands the amount. A family fee that the cap changes against the previous period (the first capped run, another capped amount, or no longer capped) counts as a changed debit: its payer gets a pre-notification. A supplementary run treats a family fee the period's final run capped as settled and only bills what the members' individual fees grew by since (a new member), even if the cap is off by then. The setting applies to drafts computed from then on; final runs keep their amounts. A draft computed with the other setting says so: *Compute again*.

### Admission fees

A rate of the kind *Admission fee* is charged once: the club's base amount on joining the club, a department's amount on joining that department, each optionally per category (by the age on the joining day). Under *Settings* › *Admission fees* choose from which joining day on they are charged; joinings before were settled before Vereinsheim, empty means no admission fees. They go into the next fee run of the payer (or are paid in cash) and are listed on the fee runs page until then. Someone who joins again owes the admission fee again; coming back to a department within the same membership does not, even if the department's dates are corrected or entered again later. On the member, *Waive* lets you waive it in full or in part, always with a reason; *Take back waiver* undoes it. A charged admission fee can no longer be waived; if its run is cancelled, it is due again. When a run is made final, its admission fees count as charged: those in the SEPA file, and those of everyone who gets a payment request (transfer and cash payers, and payers direct debit could not reach, since the request asks them for the whole amount). Only a family without payer keeps them due. Correcting a joining date takes the waiver along.

### A fee run

1. *Fee runs* › pick a day in the period › *Make draft*. Nothing is collected yet. Under *Settings* › *Fee runs* you choose: **by hand** (the default of a new installation: nothing appears by itself) or **make a draft automatically**, from the period starting on a day you give (the start of the current period is suggested; earlier periods were settled before Vereinsheim and never get an automatic draft). Then **the night after a period ends Vereinsheim makes the draft itself** (if the period has no run yet and someone owes something), marked *made automatically*, with a notice on top of the fee runs and a number on *Fees* in the menu; *Later* hides the notice until tomorrow. A draft you delete is not made again.
2. Check the list: who pays how much for whom. Payers without a complete SEPA mandate (IBAN, mandate reference, date signed) are marked; complete the data and *Compute again*, or collect from them another way.
3. Choose the collection date (a bank business day at least two business days ahead; if it does not fit, the first possible day is put in), and the day payment requests ask to pay by, and *Make final and write SEPA file*. Without direct debit (or when nobody in the run pays by direct debit) it is *Make final (payment requests, no SEPA file)*, without a collection date. If members, rates or bank data changed since the draft was computed, Vereinsheim asks you to compute it again first. *Download SEPA file* and upload it in the club's online banking (SEPA direct debit, file upload). The club can have runs wait for a release or a grace period first (*Settings › Release*).

**Good to know:** one main run per period; a period that has not ended yet only after a question. Who joins after the main run is collected by a *supplementary run* of the same period (only what has not been collected yet). If a family is formed or dissolved afterwards, nobody pays twice for that period: whose fee a final run already contains is not charged again, the new division counts from the next period. If a family had no payer in the run, choose the payer and make a supplementary run: it asks for the fee, and the old claim counts as carried over. A final run is never deleted: if the bank refuses the file, *Cancel run* with the reason, correct, and make the period again; the cancelled run stays for the record, its file can no longer be downloaded. If the file was downloaded before, Vereinsheim asks you to confirm that the bank does not collect it (never uploaded, refused, or the order deleted in online banking): else the next run would collect a second time. The next draft of the period reminds you of it. Payers who cannot be collected by direct debit stay in the run, marked with the reason (no mandate, a mandate not used for 36 months, an IBAN from outside the EEA without address and BIC, a family without payer); transfer and cash payers are listed apart. The run list shows each run's total, and for runs with cash payers how much of it is cash and how much direct debit. *Cancel run* asks for the reason right below the button. The SEPA file holds IBANs: it is stored encrypted (unless that is switched off under *Settings › Backup*), and every download is written to the audit log.

### Currencies and payment requests

**One currency per club**, under *Fees › Settings* (board only). It can be changed until the first fee run is made final; amounts keep their value (60.00 stays 60.00, in yen it becomes 60), drafts are computed again. Afterwards it is fixed, because the final runs' amounts are in it. Amounts are shown in the currency and the language (`€12.50`, `12,50 €`); the Swiss franc is written the Swiss way in every language (`CHF 1'234.50`); currencies without cents (yen) or with three digits (dinar) are counted in their own units.

**SEPA direct debit only in euros**, and only when switched on. Without it there is no mandate on members, no SEPA question at sign-up (the person agrees to pay by transfer after a payment request and may give an IBAN of any country or other account details), no creditor identifier and no SEPA file: everyone pays by transfer or in cash. Account details that are no IBAN are stored encrypted like IBANs and shown masked (`•••• 6789`); *Show IBAN* shows them in full (written to the audit log).

**Claims as a file:** every fee run (a draft too) downloads as Excel (XLSX) or CSV: payer, member number, e-mail, for whom, amount, currency, payment method, reference and the day to pay by. Texts that a spreadsheet would run as a formula are made harmless.

**Payment requests** go to everyone in a final run who is not in the SEPA file: transfer and cash payers, and those direct debit could not reach. Each shows what for, the amount, the club's account, a **reference** (an RF creditor reference, the same for the same item every time, so the payment can be matched) and the day to pay by, with a QR code banking apps read:

- **euro:** the EPC QR code (“GiroCode”); the app fills in the transfer;
- **Swiss franc, or euro from a Swiss or Liechtenstein account:** the Swiss QR-bill with receipt and payment part at the foot of the page (needs the club's full address; with a QR-IBAN the reference is a 27-digit QR reference that starts with the customer id your bank gave you, entered under *Fees › Settings*);
- **other currencies:** no QR code (there is no common one); the request says so.

*All as PDF* makes one page per payer for printing in the background (a progress line shows how far it is), then *Save PDF* fetches it once; each payer also has their own PDF in the list. *Send by e-mail or WhatsApp* shows who gets it (the payer, and contacts who receive club messages), who cannot be reached (print theirs) and who has been sent one. The e-mails go out in the background like messages (module *Messages* with a mail server, and the right to send messages), each with its own amount, reference, the PDF and the QR code as a picture. The first button of each way goes only to those who have none yet: whoever was sent one, or is listed to be sent one, by either way is left out; the *again* button asks first. Payers who have paid are not asked, a part payment is taken off, and archived members get no messages (print theirs). If the run is cancelled, requests not sent yet stay unsent. They count as obligatory messages: opting out of information does not stop them.

**By WhatsApp** a payment request is a text: the amount, the day to pay by, the club's account and the reference (for cash payers without the account), without PDF and QR code. It reaches only those who agreed to WhatsApp messages and have a mobile number. Without a club number, *Prepare WhatsApp* makes a list under *Messages*: *Open WhatsApp* opens the chat with that person's own text, you press send and tick them off. Who pays meanwhile, withdraws the consent, or whose run is cancelled is not offered any more. To send the rest by e-mail instead, delete the message first; its ticks go with it, so the e-mail then also goes to those who had it by WhatsApp. Opening, sending and ticking off takes both the right to see the fees and to send messages (the board, or treasurer and messages role together); the messages role alone sees the list without amounts. With the club's number the server sends them itself; with a template the text arrives as one line, and one longer than Meta takes is marked as failed (print it). If you switch to sending from your own phone meanwhile, *Continue sending* turns the rest into a list.

### Payments and returns

Every claim of a final fee run (what one payer owes in it) has a **payment state**, shown under *Fees › Open items*, on the member's page (*Account*) and in the export:

- **expected:** a SEPA debit on its way. A few TARGET business days after the collection date (*Fees › Settings › Payments and returns*, default 5) it counts as **paid** by itself, unless a return was recorded first;
- **open**, **part paid**, **paid**, **credit** (more received than owed), **returned** (the debit came back), **written off**, **carried over** (taken into a later run, see below). **Overdue:** owed and past the day to pay by (a returned debit at once).

Click a claim to see its history (date, way, amount, who, note) and to record by hand:

- **Record payment:** a transfer, **cash** (with a numbered **receipt** as PDF in the payer's language), a direct debit, a **correction** (up or down) or a **refund** (money paid back). Money goes back only out of what was received: a refund or a correction never takes the received amount below nothing. More than owed leaves a credit, less leaves it part paid; *Move credit* puts a credit onto another open claim of the same payer, and the payer's **next fee run uses a credit by itself** (the debit or request is lower).
- **Record return debit** with the SEPA reason code (AM04 insufficient funds, MD06 refund requested by the payer, AC04 account closed …). The claim is owed again. A **return fee** (the bank's fee from the settings or from the statement, at most 100.00, plus an optional extra fee, **real costs only**) becomes a further claim only if the payer caused the return (by default AM04, AC04 and AC06; MS02 and AC01 are not, as a refusal or a wrong number is often not the payer's doing; the list is a setting) **and** the payer's signed mandate held the clause on return fees: a sign-up whose mandate showed the clause sets it on the member; for members entered by hand or imported tick it under *Fees* on the member when their mandate has it. The fee is charged with the payer's **next fee run**, or **asked for at once** with a payment request (an extra run *Further claims of …* under *Fee runs*), as the settings say; per return you can also choose *charge* or *do not charge*. After MD06, AC04, MS02, MD01 and similar codes the payer is not debited again on that mandate until a **new mandate** is entered (*New mandate signed* on the member, see *Mandate changes*): their next run asks them with a payment request. Changing the reference or IBAN of the same mandate does not lift the stop.
- **Write off** with the reason; it then no longer counts as owed.
- **Undo** books a **reversal** (the history keeps both, nothing is deleted): a cash receipt then shows *cancelled* and its number is never used again; a booking from a bank statement stays booked once, so reading the statement again books nothing. Undoing a return also undoes its collection booked with it. Not possible for debits taken as collected (record a return instead), for carry-overs and used credits (cancel the later run) and for a return whose fee a run has charged.

**Bank statement:** under *Fees › Bank statement* choose a file from online banking: **CAMT** (camt.053 statement or camt.054 notification, XML, versions 02 to 13), a **ZIP** of such files (at most 400, 50 MB unpacked) or **MT940**. It is read in the background; then each booking shows the claim it belongs to. **Sure matches are ticked:** the reference of the payment request (RF or QR reference, structured or written in the text, also with text stuck to it), the end-to-end id of a returned or singly booked debit, and the collection of a whole SEPA file **when its amount equals the run's debits still expected** (else the difference is shown and the debits are booked one by one). **Suggestions** (name and amount, mandate and amount, the run's total near its date) and bookings without a claim are left for you: search the claim by name, or **split** one transfer over several claims of the same payer (the parts must add up). A return whose bank charge is above the fee in the settings is not ticked. *Book* writes the entries; nothing happens before. Each booking of the bank is booked **once only**, also when the same statement is read again (from MT940 the content of the booking identifies it: two identical bookings on one day are shown as *twice in the file*); amounts in another currency are shown but not booked; money the club paid out is not booked to claims. A file that cannot be read safely (an amount with more decimals than the currency, a document type declaration, far too many elements) is refused as a whole. The file itself is deleted once read; the preview stays 30 days. In the demo, *Sample statement* gives a made-up file that fits the demo club.

**Reminders:** tick owed claims (or *Choose those due*: overdue for longer than the days in the settings), choose **level 1 or 2** (level 2 only after a level 1 went out), the day to pay by and the way: **by e-mail** (in the background like a message, obligatory, each with their own amount, reference and PDF; needs the module *Messages* and the right to send messages), **by WhatsApp** (as a text, like the payment requests, with the same module and rights) or **to print** (one PDF, fetched once). A reminder asks for what is still open; it counts once it went out (the message sent, from your own phone: ticked off; the PDF fetched), and a message waiting to go out is dropped if the claim is paid meanwhile. While a reminder waits to be sent, no second one of the same level is made; delete the message first to name another day. A tick can be taken back until the claim is settled or a further reminder followed. There is no dunning fee. A single reminder PDF is in the claim's view. The open items export (Excel or CSV) is made in the background and fetched once.

**Carry over** (*Settings*, off by default): the next fee run also takes the open amounts of earlier runs along, per payer; when it is made final, the earlier claims count as *carried over*, and the new claim is what is owed. When open amounts, a credit or a further claim change a direct debit, its payer gets a **pre-notification** by e-mail when the run is made final (day, amount, mandate, what it holds; obligatory message), and *Pre-notifications as PDF* on the run gives the letters to print for those without e-mail. SEPA asks for it in time before the collection date (usually 14 days unless agreed otherwise): choose the collection date accordingly. Cancelling the later run opens the earlier claims again.

**Good to know:** a run whose claims have money booked on them (or were carried over) cannot be cancelled; undo the entries first. If debits of the run already count as collected, *Cancel run* asks once more and reverses their collection. A member whose claims are not settled (owed, a credit) or who has a further claim waiting cannot be deleted for good; nor while a direct debit is not confirmed yet (the message names the day it counts as collected). Payments of deleted members keep their amounts; the name from the bank statement, the note and the notes of further claims go when the fee runs are anonymised after their retention period, preview rows of statements that name them at once. The audit log notes who recorded what, never amounts or names.

### Mandate changes

When the IBAN or mandate reference of a member with a mandate changes, or a later signature day is entered, the member page asks **what changed**:

- **Same mandate, other details:** the member moved to another account (at the same or another bank) or the reference was changed; the signed mandate stays valid. The member's **next direct debit tells the bank what changed** (SEPA amendment details): the earlier reference, the earlier IBAN when the new account is at the same bank, otherwise *SMNDA* (new account, as the SEPA rules ask since November 2016). The debit stays *recurring* (RCUR). The member page and the draft run show which debits carry such details. Several changes before the next debit are told once, against what the bank last saw; a change back needs no details.
- **New mandate signed:** the member signed a new mandate. Give it a **new reference** (one the member never had) and the **day it was signed**. A new mandate is no amendment: no details go to the bank, pending ones are dropped, and it alone lifts a stop after a returned debit. If the signature day is still that of the old mandate, the page asks once whether it is right. If the old mandate was removed from the member first, a reference the member never had counts as a new mandate only together with its signature day, not before the old signature nor before the return that stopped the payer; otherwise it is the old mandate with another reference, and a stop stays.

A change of the club's **creditor identifier or name** (*Fees › Settings*) is told to the bank with the next debit of every mandate it has already seen. A change of only the business code in the creditor identifier (positions 5 to 7, usually *ZZZ*) needs no details. Details count as delivered once a run is made final; if the run is cancelled, the next run carries them again, also when a later run without details has gone out since. Changes before a mandate's first debit need no details.

A mandate reference stands for **one mandate only**: one that another member has or had, or that belongs to a replaced mandate of the same member, is refused.

**What is kept:** the earlier IBAN stays with the member, encrypted, until the change is told and the member was debited twice more without a change. It goes at once when IBAN and mandate reference are removed or the member is archived; if that mandate is used again later, the next debit says *SMNDA*. The earlier references stay, so that a stop after a returned debit still counts.

## Sign-ups

*Sign-ups* appears when the module is on. **New sign-up link:** write for whom (only you see it), *Make link*, copy it and pass it on by e-mail, chat or in person. It works once, for 30 days; the person can reload the page or come back later in the same browser tab without losing what they typed. The person fills in their data (for children also a parent), the bank account with the SEPA mandate (when the club collects fees by direct debit; otherwise they agree to pay by transfer and may give their account) and answers the consent texts. Nobody can read anything through the page: it only sends.

**Received sign-ups:** open one, check it, choose the joining date and *Accept as member*: the member is made with contacts, bank data, the mandate (signed on the day of the sign-up) and the consent answers. If the person may already be a member (same name and birth date), the sign-up says so. For a child, the parent who filled it in is recorded as the one who gave the consents and the mandate. After accepting, the sign-up keeps only what proves the declarations (answers, mandate, date); deleting the member deletes it too. *Delete sign-up* removes everything the person entered. Sign-ups not accepted are deleted after 90 days (changeable under *Settings* on the same page), and so are done links; unused links can be *withdrawn* or deleted at once.

**Settings:** how long sign-ups are kept, and whether confirmation links show members their earlier answers (off by default: the page greets them by first name only). The server can fix the latter with `VH_CONSENT_PREFILL`.

**Confirmation by e-mail:** with *Confirm sign-ups* switched on (*Messages › Settings*, see [Automatic e-mails](#automatic-e-mails)), the person gets an e-mail when their sign-up arrives and a second one when you accept it, with the member number and the mandate reference.

**Signature and PDF:** the person signs on screen (finger, pen or mouse) and enters the name of the person signing: an adult their own name (filled in), for a child a parent or guardian. Who cannot draw types their name and confirms it; the PDF says so. If the person signing is not the account holder, they untick *I am the account holder* and the account holder signs the mandate in the same form (a second signature field). The WhatsApp box appears only with the messages module; the consent is the signer's, to the signer's phone number (an adult's own, a guardian's from the form). When you accept, Vereinsheim files the application as a PDF under the member's *Documents*, in the language the person used: the declarations, the mandate with creditor name, address and identifier, *recurring payment*, mandate reference, date and place of signing, the WhatsApp wording as shown with the number, the answers, the signatures, and when (club time zone) and through which personal link it was signed. Enter the club's address under *Fees › Settings* (creditor); it is printed on the mandate. Names in a script the PDF font lacks (Chinese, Arabic, Hebrew, emoji) are printed transliterated in [brackets]; the document list marks such a PDF, check it against the member's data. The mandate wording says that bank fees for a return debit the member is responsible for are passed on (switch off under the portal's *Settings*).

**A signature on screen is not a handwritten signature on paper** (it is not the written form of § 126 BGB). Whether your bank accepts mandates signed on screen depends on your collection agreement (Inkassovereinbarung): ask your bank. If it insists on paper, have the mandate printed and signed. The texts in the PDF are a developer's reading of what such a record should say, not legal advice.

## Cancellations

The club always starts a cancellation: on the member, *Enter cancellation* (received by letter, e-mail or orally, not in the future; without a last day, the earliest one by the notice rules is taken – without the fees module the end of the month; a last day earlier than the rules allow must be confirmed), or *Cancellation link for the member*: the member opens it, enters the name of the person signing (for a child a parent or guardian), signs on screen and sends. Both set the notice day and the last day, end the department memberships on that day and file the cancellation as a PDF under *Documents*. The link is valid 30 days and once; it stops when the member is cancelled another way, and the member form shows an open link with *Stop it*. Copy a new link with the button; it is shown only once.

**Before the start:** a cancellation before the membership has begun is a withdrawal. The membership never takes effect: no fees, no admission fee, the member counts nowhere (status *Withdrawn before the start*, own filter in the list). The record stays for the documents.

**Taking a cancellation back:** while a signed cancellation is on file, notice day and last day are read-only in the form. *Take the cancellation back* clears them (or the withdrawal), lets department memberships that ended with it run on and marks the document as taken back. After the last day has passed, use *Join again* instead.

**Confirmation by e-mail:** with *Confirm cancellations* switched on ([Automatic e-mails](#automatic-e-mails)), the member gets an e-mail at once with the day it arrived and the last day, also for a cancellation through the link. When you enter one, the form says whom it goes to; untick it to send nothing.

## Consents

**Texts:** privacy information, club rules, photos and whatever else members agree to or acknowledge, each in English and German, with headings, bold, lists, links and tables if you like. *Required* texts must be agreed to join. A changed wording is published as a **new version**; old versions stay as proof of what people agreed to (*Versions*), and everyone counts as open for the new one. Only a typo or a better wording? Tick *Only a correction*: the answers given stay valid. A text no longer needed is *no longer asked* (its answers stay; *Ask again* brings it back). On a member, every answer ever given is kept with its version.

**Open answers:** which of today's members have not answered the current versions, or declined. Choose members and *Ask by e-mail* (with a mail server set up): each gets their personal link (60 days) to answer on their phone, for minors a guardian does. Or *Make confirmation links* and pass them on yourself, for example by WhatsApp. A new link ends the earlier one. Vereinsheim can also ask about new versions by itself ([Automatic e-mails](#automatic-e-mails)). Members without e-mail are asked by their coach at training ([Missing consents in the list](#missing-consents-in-the-list)), or the answer is recorded on the member (*Received on paper*, with who took it).

**Good to know:** for running the membership itself no consent is needed (contract), only the information; consents matter above all for photos and publications. This is no legal advice.

## Messages

*Messages* appears when the module is on. It sends e-mails and WhatsApp messages to members, and to their contacts who receive club messages (parents of children; *Gets club messages* on the contact).

### Writing a message

1. *New message* › choose who: **groups** or **departments** (search as you type, several possible), **chosen members**, or the **whole club**. Groups, departments and the club mean today's members; members chosen by name get it whatever their status. Untick *Also to contacts* to leave the parents out.
2. Choose the **way**: *E-mail only*, *WhatsApp only*, *E-mail and WhatsApp* (both to everyone), or *WhatsApp, else e-mail* (WhatsApp where it reaches the person, e-mail for the others).
3. Choose the **kind**: *Information* (news, training cancelled …) or *Obligatory* (fees, invitations to the general meeting, anything members must get). Members and contacts who unsubscribed from information do not get information; obligatory messages reach everyone. Use *Obligatory* only for what really is.
4. Write the subject and the text; *Text*, *Visual* and *Preview* switch between typing, formatting with buttons and what it will look like. Headings, bold, lists, links and tables are possible. *Add pictures or PDFs* puts pictures into the text, where the cursor is, and attaches PDFs (at most 10 files, 6.5 MB together; pictures are made smaller). E-mails show all of it, with a plain version for programs that show no formatting; the pictures are inside the e-mail, nothing is loaded from elsewhere. WhatsApp gets the text only, with bold and italics. One text for everyone, there is no translation; e-mails get a short footer in the recipient's language (the member's language, else yours) saying why they get it, and information e-mails a personal link to unsubscribe. Subject and names are one line each (no line breaks).
5. *Show recipients*: the list says who gets it by which channel and who cannot be reached, and why (no e-mail address, no WhatsApp consent, no phone number, no mobile number, a number without country code, unsubscribed from information). Someone who is a contact of two children appears once, and an address shared by several people gets one message that names them all ("Also for: …"). Changing the text afterwards keeps the list; changing who, the way or the kind needs *Show recipients* again. *Send* stays off while a point in red is open (no subject for e-mails, text too long for the WhatsApp template, a way not set up).
6. *Send* (*Submit*, when messages to many wait for a release or a grace period first: *Settings › Release*). E-mails go out in the background; the page shows the progress and about how long the rest takes, and you can leave it meanwhile. Until you send, the draft stays in the browser tab (also after a reload), but not its pictures and files.

Right before each message goes out, Vereinsheim checks again whether the person still agrees (WhatsApp consent, *Gets club messages*, not unsubscribed) and whether the address is still the same; if not, they are *not sent* with the reason.

**Unsubscribing:** an information e-mail ends with a personal link (*No more information from the club …*). It opens a page that shows only the first name and a button; one click unsubscribes the member or contact from information (for everyone sharing that address). The link needs the public address of the site (`VH_PUBLIC_URL`); without it the e-mail asks to reply instead. The board can switch it back on the member form (*Unsubscribed from information messages*, also per contact).

**Who gets WhatsApp:** only people with a WhatsApp consent date (on the member or the contact) and a mobile number. Numbers written nationally (0170 …) get the country code of the member's country; for other countries write the number with + and country code. "+49 (0)170 …", "+49 0170 …", "0049 …" and "49 170 …" are all understood; numbers far too short or too long, or with digits of another script, count as unusable.

### WhatsApp without a club number (default)

Coaches and the board send from their own WhatsApp; Vereinsheim sends nothing to Meta. After *Send*, the message lists everyone to reach by WhatsApp with **Open WhatsApp**: on the phone it opens WhatsApp with the text filled in, you only press send. When you come back, the page asks *Sent to …?*: *Yes, tick off* ticks them off. *Only those still open* hides the ones done. A very long text does not fit into the link: then copy it first (*Copy text*) and paste it in each chat. For your own WhatsApp group, *Copy text* and paste it there.

**Coaches** do not reach the administration (it is only open over VPN). They send to their own groups through their personal coach link (see *Attendance*), by the same rules: WhatsApp only to members and parents who agreed to WhatsApp messages, information not to who unsubscribed.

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
### Automatic e-mails

Under *Messages › Settings* the board switches on what goes out by itself. At first everything is off, and without a mail server you keep sending by hand.

- **Confirm sign-ups:** at once when a sign-up arrives, and again when you accept it.
- **Ask about new texts:** after a new version is published, by the next night at the latest. Whoever has not answered yet gets one e-mail with a personal link, also when several texts are new. Everybody is asked once, and only about texts published after switching this on; a correction asks nobody again. About texts published while there was no mail server you ask by hand. Who already has a link from you, made after the newest text, gets no second one. Needs the public address of the site (`VH_PUBLIC_URL`).
- **Confirm cancellations:** at once, with the day it arrived and the last day; before the membership has begun as a withdrawal. If you take it back after that, a second e-mail says so.

**To whom:** the member; for a minor a guardian with an e-mail address who gets club messages (the first one, or whoever signed the sign-up), never the child. Without such an address nothing goes out, nor if the name in a sign-up looks like a web address (against advertising sent through your server). These are obligatory messages; who opted out of information gets them all the same.

Change the texts under *Settings › Texts*. *Sent* lists who got an e-mail; what did not arrive you send again there. If the mail server fails or Vereinsheim is restarted meanwhile, it tries again by itself every night for 30 days, and the start page tells the board. Switching one off also stops what still waits. The generated privacy notice (*Settings › Privacy notice*) names these e-mails: publish it again after a change. When a sign-up is deleted and the person never became a member, its entry there goes too.

## Mail server

With the module *Mail* the club runs its own mail server (Stalwart, in a container of its own). Vereinsheim decides what is on it: **function addresses** (vorstand@, kasse@, tennis@, u12@) that reach whoever holds the role today, **mailboxes** for volunteers (on the phone by IMAP), **distribution lists** (gruppe-u12@ reaches all members of the group and their parents; only allowed senders may write) and Vereinsheim's **own sending account**. Without the module, everything works as before with an SMTP account.

### Setting it up

1. **Domain:** the club needs its own domain (e.g. `tsv-beispiel.de`) and a name for the mail server (e.g. `mail.tsv-beispiel.de`, not the website's name) that points to this server. **The MX record sends all mail of the domain to this server.** If the club already has mailboxes elsewhere (at its web host, say), either move them all here or use a subdomain for this server (`post.tsv-beispiel.de`, addresses then end in `@post.tsv-beispiel.de`).
2. **On the server**, in `.env`: `VH_MAIL_DOMAIN`, `VH_MAIL_HOST`, a random `VH_MAIL_ADMIN_PASSWORD` of at least 24 characters, and `COMPOSE_FILE=compose.yaml:compose.mail.yaml` (on Windows `;` instead of `:`). Then `docker compose up -d` (again after every change of `.env`). The ports 25, 465 and 993 must be reachable from the internet; port 80 stays with Caddy, which passes the certificate check for the mail server on.
3. In Vereinsheim: *Settings › Modules* › switch on *Mail server*. *Mail* appears in the menu.
4. *Mail › Overview* says *waits for its first set-up*: *Set up mail server*, then restart the mail container once (`docker compose restart mail`) and *Sync now*. The first sync makes the domain, its signature keys (DKIM) and the certificate request.
5. *Mail › Settings › Access › Make own account*: Vereinsheim gets an account on the mail server with only the rights it needs. Then remove `VH_MAIL_ADMIN_PASSWORD` from `.env` and run `docker compose up -d`.
6. *Mail › Settings › Outgoing mail*: **through the provider** (recommended at home, on a NAS, or without a fixed IP address: the SMTP server, user and password of your mail or hosting provider) or **directly** (rented server with fixed IP, reverse DNS and port 25 open).
7. *Mail › DNS*: set the records shown at the provider of your domain (copy buttons, tick them off): A record and MX, SPF (merge it with an SPF record you already have: only one `v=spf1` per domain), DKIM (after the first sync), DMARC, autoconfig and SRV for phones, and for direct delivery the PTR record (reverse DNS, set by the server's hoster). Changes take up to a day; check with `nslookup -type=mx <domain>` or an online DNS check.

After that Vereinsheim syncs by itself within a minute of a change and every hour; after failures it waits 5, 15, then 60 minutes. *Sync now* shows the progress; the overview shows what the next sync would change and every warning, the log what was done.

### Function addresses, lists and mailboxes

- **Function addresses:** *New address* for the club, a department or a group (contact person, deputy or both) or a board function with chosen people (e.g. kasse@ → the treasurer). *Add for all departments and groups* also adds postmaster@ and abuse@ (every domain needs them; they go to the club's contact person). When a contact person changes under *Structure*, the address follows. Only today's members get mail; someone who has left is named in a warning. Tick *board* for vorstand@: these people may write to every list. An address that reaches nobody is not set up (mail to it bounces instead of getting lost). Function addresses reach their people even if they opted out of information messages.
- **Forwarding to private addresses:** a function address forwards to the person's own e-mail (gmail, web.de …) unless they have a club mailbox. Some providers refuse forwarded mail, because the original sender's SPF does not fit the club's server (the mail server cannot rewrite the sender for forwarding, there is no SRS). Mail signed by its sender (DKIM, most providers) usually arrives anyway. Where it matters, give the person a club mailbox; the address list warns for each address that forwards outside.
- **Lists:** *New list* for a group (participants, coaches, helpers), a department or the whole club, with the contacts who receive club messages (parents). Lists are information: who opted out of information messages (messages module) is left out, unless the list is ticked as *obligatory*. Choose who may write: contact persons, board, everyone on the list, further addresses. Mail from others is refused (`550 5.7.1`). Senders from the club's own domain must be signed in to the mail server. A list is only set up when the mail server can check its senders; if not, the overview says so and the list stays away.
- **Mailboxes:** *New mailbox* › pick the member › address › *Create mailbox*. The password is shown **once**; Vereinsheim does not keep it. Pass it on in person — or rather send a **password link** (7 days, once): the volunteer chooses the password on their phone. The mail server refuses passwords that are easy to guess; the page says so. Phone settings are on the same page: server `mail.<domain>`, IMAP 993 (SSL/TLS), SMTP 465 (SSL/TLS), user name the full address; most apps find them themselves. Changing the password inside the mail app is not possible; send a new link. *Lock* acts at once on the server (the list shows what the server has), stops sign-ins and keeps the mail. When a member leaves (or is deleted), the mailbox is locked by itself (can be switched off). *Delete* removes the mailbox **with all its mail**; type its address to confirm. A sync never deletes a mailbox. Mailboxes Vereinsheim made but no longer lists appear under *On the server, not in Vereinsheim*: take one over by creating a mailbox with that address, or delete it.

### Vereinsheim sends through its own server

*Mail › Settings › Vereinsheim sends its own mail through this server*: Vereinsheim gets an account of its own (sender `vereinsheim@<domain>`, changeable) for links and messages instead of an outside SMTP account. Messages then go out through it; the SMTP settings under *Messages › Settings* stay stored and apply again when the switch is off.

**Good to know:**
- **Deliverability:** whether other providers accept the club's mail depends on SPF, DKIM, DMARC and, for direct delivery, the reverse DNS and the reputation of the server's address. Home connections and many cheap servers are on block lists: use the provider's relay there. Start DMARC with `p=none`.
- **Backups:** the mail lives in the Docker volumes `mail-data` and `mail-etc`, not in Vereinsheim's database. Back them up like the volume `data` (stop the mail container or use a snapshot); Vereinsheim's own backup does not contain the mail.
- **Changing the domain:** change `VH_MAIL_DOMAIN` (and `VH_MAIL_HOST`) in `.env`, `docker compose up -d`, set the new DNS records, sync. All addresses change with it; the old domain stays on the mail server until it is removed there.
- **Updates:** `docker compose pull && docker compose up -d --force-recreate`. Vereinsheim is built for Stalwart 1.x and warns on the overview when the server names another major version (Stalwart 1.3 names none there; `docker compose logs mail` shows it). If the overview says that Vereinsheim's account lacks rights, follow the steps there once ([Mail server](ops/mail.md)); until then no mailbox can be locked. After an update of the mail server start the mail container once with `STALWART_UPDATE_ROLE_PERMISSIONS=1` (new permissions for roles), then without.
- Objects Vereinsheim made on the mail server are marked `[vereinsheim]`; anything set up there by hand stays untouched. The mail server's management API is only reachable inside its own container network, and that network never reaches Vereinsheim's administration.
## Website

The module *Website* (Settings › Modules, off by default) gives the club its homepage at the public address: a start page, pages for the departments and anything else, a calendar, news with photos, imprint and privacy. Everything is edited under *Website* in the administration. Besides the board, accounts with the role *Website* may do this; they see members' names only to tag photos and to choose contacts.

### Setting it up

1. Switch the module on under *Settings › Modules*.
2. *Website › Photos › Consents the website follows*: choose the consent for photos on the website and the one for being named as contact, or create them from the templates with one click. Without them, no photo with people is shown and no member appears as contact. Then ask members for them under *Consents*.
3. *Website › Pages*: *Create start page* (the club's introduction), *Create calendar page* and *Create blog page*, a page per department (offered with a click) and the free pages. Tick *In the footer* for imprint and privacy.
4. *Website › Design*: layout (*Classic*, *Magazine*, *Compact*), fonts, start picture with title and text, a description for search engines. Colours and logo come from *Settings › Club look*.
5. Publish what is ready: *Save and publish*. Drafts are never public.

### Addresses

The addresses come from your page structure: the start page is `/`, a page `/fussball`, a page below it `/fussball/u12`. A post lives under its page (`/fussball/u12/derby-won`), a date under the calendar page (`/kalender/summer-party-2027-07-01`). The part of the address is made from the title and can be changed (*Address*); it is unique among the pages next to each other. A few names belong to the app itself (such as `admin`, `editor`, `join`, `p`) and cannot be used at the top.

- **Renamed or moved:** the old address keeps working and leads to the new one, including the pages and posts below it. *Website › Pages › Old addresses* lists them; *Delete* stops one. A new page that takes an old address wins.
- **Short links:** every page, post and date also has a permanent short link `/p/<code>` that never changes; it is shown with a *Copy* button in the administration and behind *Share* on each date. Use it for printed flyers and QR codes.
- Deleted or unpublished: the address answers "not found"; a short link never shows unpublished content.

### Pages in two levels

Pages in the menu can have pages below them (a department's page with its groups' pages, or "About us" with "Board" and "History"). *Below the page* puts a page on the second level; the arrows change the order. On phones the menu opens with *Menu* and shows both levels.

Every page has its content and can show a blog below it (*Show a blog below the content*): the posts living under it or put on it, and on a department's page every post of the department, the newest first. The blog page shows all posts.

### Editing text

Texts are written in Markdown or in the visual editor; *Text*, *Visual* and *Preview* switch between them. Headings, lists, quotes, links, tables and the club's own photos (*Insert into text* below a photo) are possible. The same editor writes messages, consent texts, terms and imprint, the exercises of the training plan, the texts of assemblies (agenda, motions, minutes) and the club's own texts for automatic e-mails. HTML written into the text is shown as text, never run; pictures from other sites are not loaded.

### Calendar

*Website › Calendar › New date*: title, date, time (without time it lasts all day), last day for dates over several days, place (becomes a link to OpenStreetMap; no map is embedded), department, description and contact.

- **Photos in the description:** save the date once, then *Add photos* below it. Each new photo goes straight into the description; save the date afterwards. The rules for photos of posts apply: it is shown once everybody on it agreed, or nobody is on it.
- **Attachments:** up to 10 files (PDF or picture, 5 MB each), e.g. an invitation and an entry form. Everybody who sees the date can download them; adding and removing takes effect at once.

- **Contact:** a member chosen as contact is shown on the website (name, e-mail, phone) only if they agreed to being named as contact; otherwise only the text under *Contact for everybody*, e.g. the club's function address.
- **Members only:** such dates never appear on the website or in the calendar subscription. Members see them after signing in to the [members' area](#members-area); without that module only the administration does.
- **Subscribe:** the calendar page shows *Subscribe* with a link and a QR code; the phone's calendar then shows the club's dates and keeps them up to date. The address is `/calendar.ics` (one department: `/calendar.ics?department=<address of its page>`).
- **One date:** *Add to calendar* gives a file for one's own calendar; *Share* shows its short link and QR code.

### News and photos

*Website › Blog › New post*: title, summary, date, department, the page it lives under (automatic: its department's page, else the blog page), further pages that show it, and the text. Save, then add photos below.

- The server makes every photo anew: at most 2600 pixels, a thumbnail, and without the place, time and camera details stored in it. iPhone photos in HEIC: choose them through the phone's photo app (it hands over JPEG), or the app says what to do.
- **Tag everybody who can be recognised**: the line *N tagged* opens the list (untick to remove), type a name, or add a whole group (today's members of it). People given before uploading are tagged on every photo added then; *Tag these people on all photos of the post* copies them.
- A photo is shown only when everybody tagged agreed to photos on the website (or *Nobody on it* is ticked) **and** a published page or post uses it. When someone withdraws consent, their photos disappear at once (browsers may keep a copy up to ten minutes).
- *Website › Photos* lists the pictures for pages (start picture, page pictures) and every photo in a post or date that is not shown, with the reason.

### Coaches write along

Contact persons of departments and coaches or helpers of groups can write news and dates for their own departments on their phone:

1. *Website › Coaches*: choose the person, tick the departments (only those where they are contact person or coach), *Save*. They write through their personal **coach link** (the same link as for the attendance lists, see *Attendance*): if they have none yet, the board or the membership role makes it (*Make link* below, or under *Attendance › Coach links*); send it or show the QR code, it is shown only once.
2. The coach opens the link (`/coach`), taps *Website*, writes a post or a date, adds photos and tags the people of their groups, and taps *Send for review*.
3. *Website › Overview* shows what waits: *Publish*, or *Send back* with a note the coach sees. A decision applies to the version you saw: if the coach changed something meanwhile, reload and decide again.

While a contribution waits, the coach cannot change it; *Take back to change* makes it a draft again. Once published, only the editors change it. The website part closes when the person leaves the club or is no longer contact person or coach in those departments; *No longer writes* ends it at once (the link itself still opens the attendance lists; *Block* stops it entirely). A link has limits (open contributions, photos per post, photos per day), so a lost link cannot do much.

### Own CSS

For advanced users, *Website › Design › Own CSS* changes the look further. It applies only to the public website: every rule is put under `.hp-site`; `@import`, `@font-face`, nesting, addresses other than the website's own photos and backslash escapes are refused. The administration, the sign-up portal and the consent pages are never affected.

**Good to know:** search engines and link previews get the title, description and picture of each page and post; the readable address is the canonical one. Only published content is public; members-only dates and photos without consent never leave the administration.

## Settings

### Club look

Name, short name, two colours and the logo of the club. They appear on the sign-up portal, the attendance lists, in e-mails and on the website. The main colour is used for buttons and lines; text on it turns black or white, whichever reads better.

- **Change:** edit and *Save*; only what you changed is saved. **Remove the logo:** *Remove logo*, then *Save*.
- The logo may be at most 200 KB (PNG, JPEG, WebP or SVG, SVG saved as UTF-8). A PNG, JPEG or WebP picture larger than 1024 pixels is scaled down when you choose it.
- **Your club instead of Vereinsheim:** the app comes as *Vereinsheim* with its own mark (a roof over three people). Your club's name and logo replace it everywhere: page header, sign-in, public pages, the page title and link previews (for example when a sign-up link is shared in WhatsApp), the icon in the browser tab and the app icon on the phone. For the icons Vereinsheim places your logo on a white square, so a wide or transparent logo also makes a proper icon; in the page header the logo sits on a small white background, so a dark logo stays visible in dark mode. Without a logo of your own the club gets the Vereinsheim mark in its two colours: the second colour is the person in the middle; if it is close to the main colour, that person gets an outline. *Preview* shows the header and the icons as they will appear, before you save, and says whether the stored or a newly chosen logo is shown. Once your club has its own name or logo, a small link "Made with Vereinsheim" at the foot of the pages leads to Vereinsheim's source code.

### Texts: Sie or Du, and the club's own words

*Settings › Texts* decides how Vereinsheim's German texts speak to members, parents and coaches: formally (*Sie*, the default) or informally (*Du*). It applies to everything they read: the e-mails the club sends (payment requests, reminders, pre-notifications, coach statements, the footer of every e-mail), the PDFs, the portal's pages (sign-up, confirmation and cancellation links, unsubscribing, the mailbox password), the coach page and the error messages on these pages. The administration keeps its own style, and English texts are not affected.

Below, the club can replace texts with its own words, per language:

- **E-mails:** subject, greeting and text of payment requests, the two reminders and the pre-notification, the coach statement, the automatic e-mails (sign-up, consent request, cancellation), and the footer that says why someone gets an e-mail.
- **PDFs:** the small line at the foot of every PDF.
- **Portal pages:** the intro and the thanks of the sign-up and of confirmation links.
- **Texts with personal links:** what goes with a sign-up, confirmation, cancellation, mailbox password or coach link. Where such a link is shown in the app, *Copy text with link* copies this text with the link filled in, ready for an e-mail or chat.

Choose the text and the language; the default is shown above the field. Placeholders in curly braces (*{club}*, *{name}*, *{amount}*, *{due}*, *{link}* …) are filled in; the buttons under the field add them. Some are required (a payment request needs *{amount}*, a link text needs *{link}*); a placeholder the text does not know is refused, as are braces around anything else. *Preview* shows the text with made-up values; *Back to the default* removes the own text. Longer texts take formatting: bold, headings, lists, tables, links (*[Pay here]({link})*). The e-mails show it, WhatsApp and texts for copying get what they can show. Subjects, greetings, the PDF footer line and the small print under e-mails are plain text. What is filled in, a name for example, is never read as formatting.

### Letterhead

*Settings › Letterhead* is the head and foot of every PDF: payment requests and reminders, cash receipts, pre-notifications, coach statements, the cash book, petty cash vouchers, donation receipts, applications and cancellations.

- **Logo** right, left or none (the logo of the club look; an SVG or WebP logo is replaced by the square icon).
- **Address and contact** of the club, one line each; empty, the club's address of the fee settings is used.
- **Letters in window envelopes:** with *DIN 5008 form B* (or *form A*) every letter with an addressee (payment requests, reminders, pre-notifications) puts the address in the window field (20 mm from the left, 45 mm or 27 mm from the top), the return address in small type above it, the club's address in the information block on the right, and fold and hole marks at the left edge. Papers without an addressee keep the simple head.
- **Footer:** up to three columns, e.g. board, bank, register of associations and tax number. They stand on every page except the page with a Swiss QR-bill (its payment part must stay free).
- **Footer line:** the small line below is the own text *PDF footer line* (*Settings › Texts*); the cash book and the coach statements add what they are after it. A long line wraps and never runs into the page number, and long lines in the columns wrap too.
- **Page numbers** ("Page 1 of 3") and **title and lines in the club's main colour** (black when the colour is too light to read).
- **Receipt numbers:** receipts are numbered without gaps as before; the format says how the number is shown, e.g. *Q-{year}-{number}* with at least four digits gives *Q-2027-0042*. A receipt keeps the number as it was given: a new format applies from the next receipt on. The cash book (list, PDF, Excel/CSV) shows petty cash entries with the same number as their vouchers. Cash receipts of fees may use *{year}*, petty cash vouchers also *{box}*.

*Sample letter (PDF)* shows the saved letterhead. The Swiss QR-bill's payment part keeps its own layout and is set in Liberation Sans, one of the fonts the Swiss style guide allows.

### Terms of use, privacy notice and imprint

*Settings › Terms* publishes the club's terms of use, privacy notice and imprint. Each is either the club's own text (Markdown, per language) or a link (to the club's website, *https://…*, or a page of this site, */…*). Links to them stand at the foot of the portal's pages, the coach page and the website; an own text opens as a page of its own (*/terms/terms*, */terms/privacy*, */terms/imprint*).

- **Templates:** *Load template* fills in a neutral template in every language, clearly marked as a template. It is a start, not legal advice: adapt it, fill in every […] and have it checked before publishing.
- **Privacy notice:** *Settings › Privacy notice* writes one from the modules in use and a questionnaire, and publishes it here (section below).
- **Versions:** every *Publish new version* counts the version up and keeps its day; the pages show "Version 3 of …", and the terms of use list all their versions.
- **Terms of use are agreed to:** who signs up always agrees to the current version; the agreement records the version, like any consent (*Consents*, topic *terms*). With a link instead of a text, the record holds only the address and the version, not the wording behind it: keep your own copy of each version, or publish the text here. For a child, the parent or guardian agrees, as with the other consents.
- **Existing members:** for every version, the first and each later one, choose whom it asks. *Only new sign-ups* (the default): nobody who is a member already counts as open, and earlier agreements stay valid for the version they were given to. *Also ask existing members*: everybody without an agreement to this version counts as open under *Consents*; make their confirmation links there and send them when it suits the club (something goes out by itself only with *Ask about new texts* switched on). On the link the terms can be left open and the other texts answered all the same; who does not answer stays a member. A correction of the wording keeps earlier agreements valid and, unless you change it, the choice of the version it corrects. *Versions* shows the choice of each. The page shows how many members agreed to a valid version.
- **Take off** removes a text from the pages; the versions of the terms of use and every agreement stay for the record.

### Release and grace period

*Settings › Release* (board only) lets the two things that cannot be called back wait before they go out: **fee runs with direct debits** and **messages to many**. For each choose:

- **At once** (the default): it goes out as soon as it is confirmed.
- **Grace period:** it goes out by itself after a time (for fee runs 24 hours to start with, for messages one hour; at most 14 days).
- **Release:** it waits until somebody releases it.
- **Release and grace period:** somebody releases it, then the grace period begins.

Until it goes out, nothing has happened: no SEPA file, no pre-notification, no e-mail. Whoever may use *Fees* or *Messages* can **take it back** or **release** it there; a number in the menu says that something waits.

- **Fee runs:** *Take back* makes the run a plain draft again, to change, compute again or delete. The collection date has to be possible after the grace period. If members, rates, bank data or the club's account changed meanwhile, the run is not made final; it says why and is a draft again. Runs without direct debits do not wait, their payment requests go out in a step of their own.
- **Messages:** from how many addresses on is a setting (20 to start with). Everything sent by hand from the administration counts, also payment requests, reminders and invitations. The text can still be changed while the message waits (not that of payment requests and other e-mails with a text of their own for everyone): a changed text needs a new release, and the grace period begins again. Taken back, the message stays in the log as *not sent*.
- **At once in any case:** automatic e-mails, sign-in links, a confirmation signed on screen, coaches' messages to their groups, and pre-notifications (they go with the run's release).
- **Somebody else releases:** switched on, whoever made the run or wrote the message cannot release it. It needs a second account with the right.
- A program with an **API token** can submit and take back, but never release.
- If the server was off when a grace period ended, it still goes out within a day; later than that, and for everything in a restored backup, Vereinsheim asks for a release again. The invitation to an assembly counts from the day it really goes out.

### Modules

Everything except the member list is a module you can switch off if your club does not use it: fees and SEPA, the sign-up portal, attendance lists, messages. A module switched off disappears from the app; its data stays and is back when you switch it on again.

### Privacy notice

*Settings › Privacy notice* writes a privacy notice for your club in German and English (GDPR Art. 13 and 14). It is a **template, not legal advice**: have it checked by a professional (data protection officer, lawyer, your sports federation) before you publish it.

- **What Vereinsheim knows by itself:** which modules are on and what they process (member records, consents, fees and bank data, sign-ups, attendance lists and coach links, messages by e-mail and WhatsApp, the club's mailboxes, the website, petty cash, coach payments, competitions), how long data is kept (the archive's retention years, sign-ups, the message log, backups once a backup key is set), whether e-mail goes through a provider and who delivers the mail of the club's own mail server, whether WhatsApp runs over the Cloud API (Meta as processor, transfer to the USA) and which Git server holds backups. A module switched off has no paragraph; switch it on and the draft has one.
- **What you answer:** the controller (name, address, e-mail), who represents the club, a data protection officer if you have one, where the server runs, who runs the mail, delivery and backup servers, whether you also write to members on WhatsApp (without the tick WhatsApp is not mentioned), federations and insurance that receive data, and the federal state of your seat: Vereinsheim then names the supervisory authority (for clubs in Bavaria the Landesamt für Datenschutzaufsicht). Tick each recipient outside the EU/EEA and say what the transfer rests on, else a placeholder in […] stays there. Outside Germany choose *Another country* and write the authority yourself. *Further notes* are added at the end as you write them (Markdown). What you type is shown as text: an address cannot add a link or a heading.
- **Draft:** shows the notice in both languages as it is now. The German text addresses the reader the way the club does (*Settings › Texts*: Sie or du). *Still missing* lists what a version needs; placeholders and a text that is too long are shown too. With unsaved answers, *Save as version* waits until you save them.
- **Improve the wording with an AI:** *Copy prompt* copies a prompt with the facts of the app, your answers and the draft, asking an AI assistant to improve the wording without inventing anything and to list open questions. It holds nothing from the member list, but your answers (e.g. the names in *Represented by*). Paste the answer under *Edit text*; *Preview* shows it as on the page.
- **Versions:** *Save as version* keeps the text (generated or edited, with a note) and what it was made from. *Compare* shows the lines added and removed between two versions in the language chosen above. *Edit* opens a version to save it as a new one. A version that was never published can be deleted; published ones stay as the record of what members were told.
- **Publish:** makes the version the club's privacy notice, as the next version of the privacy document that the sign-up portal, the coach page and the website link in their footer. It appears under *Settings › Terms* as the published privacy notice and opens at */terms/privacy*. At most 30,000 characters per language. With the tick that a professional has checked it, the note "Template – not legal advice" is left out in both languages; without it, the note stays. A version with placeholders cannot be published, and each version only once: to publish an earlier one again, *Edit* it and save it as a new version.

Good to know: the notice describes what the app does. It never deletes members by itself: after the retention period it reminds you of archived members, and the board has to delete them. So archive who has left. That the administration is reachable only from the club's network or a VPN and that the server keeps no access logs is true for the installation as shipped; if you run it differently, change these sentences. The notice changes when you switch a module on or off or change a setting it names; save and publish a new version then.

### Administrators

Everyone who works in the administration has their own login and one or more **roles**. The roles decide what the account sees and may change; the server checks every request, the app only hides what would be refused.

| Role | May |
|---|---|
| Board | everything except backups: members (deleting members for good only the board), fees, settings of the club, modules, administrator accounts |
| Treasurer | fees, fee runs and SEPA files; changes bank data (IBAN, account holder, mandate); reads members, families and structure; every petty cash box with reports |
| Membership | members (archive, not delete for good), families, structure, sign-up portal, consents (and documents later), attendance lists and coaches' links |
| Messages | e-mails and WhatsApp (in lists of payment requests and reminders the names, no amounts); reads the member list, no bank data |
| Website | the club's website: pages, calendar, news with photos, coaches' links; members' names only to tag photos and choose contacts |
| Petty cash | only the cash boxes the account keeps: book, reverse, count the cash, their cash book as PDF or Excel; nothing else |
| Secretary | conducts meetings of the module *Assemblies*: check-in, votes, elections counted, minutes and signatures; reads bodies and meetings; nothing else (no member list) |
| Halls and equipment | facilities, occupancy, bookings and coaches' requests, items lent, keys; nothing else (module *Halls and inventory*) |
| Child protection | qualifications and the notes on extended police certificates of coaches and helpers, the letters asking for one and the module's settings; nothing else (module *Qualifications*; the membership role keeps the licences too, without the certificate notes) |
| Backup | backups, downloads of all data, restore, backup key and repository |

- **Add:** fill in username, name, e-mail and a first password (at least 10 characters, twice), tick the roles, then *Add*. Tell the person the password; they change it under *My account*.
- **Change** someone's name, e-mail or **roles**, or give them a **new password** when they forgot theirs: *Edit* in their row. A new password ends their sign-ins. Role changes count at once and are written to the audit log with the roles given.
- Your own row leads to *My account*: you change your own password there, and you cannot disable or remove yourself.
- **Disable** someone for a while: *Disable*. They are signed out at once and their API tokens stop working; *Enable* brings everything back.
- **Remove:** *Delete*. Their sign-ins and API tokens end.

**Good to know:**
- The last enabled board member can neither lose the board role nor be disabled or removed, so the club never locks itself out.
- The first administrator (made at the first start) has every role. Board does **not** include backups on purpose: a backup holds all data and a restore replaces it, so give the backup role only to the one or two people who look after it (the board may give it to itself: *My roles* in its own row).
- An account without any role can only open *My account*.

### API tokens

An API token lets a script or an AI agent use Vereinsheim through its API, acting as the administrator who made it, with that person's roles or fewer. A member list from Excel is imported under *Settings › Setup* (see *Switching to Vereinsheim*), not through an AI service: member data does not belong in a public AI.

- **Create:** a name that says what it is for, the roles it gets (never more than yours), then *Create token*. Copy the token at once; it is shown only this once.
- If the owner loses a role later, their tokens lose it too.
- **Delete** a token you no longer need: whatever uses it stops working at once. You see and delete your own tokens; the board sees all.
- Every function is listed under *Settings › API reference*; scripts read the full description from `/api/openapi.json`.

### Backups

Only accounts with the **backup** role see *Settings › Backup*.

**What a backup holds:** the whole database (members, families, fees and fee runs, consents, settings, the logo, administrator accounts, the audit log) and the file folder (SEPA files and other documents, which stay encrypted with the data key, in the unencrypted backup too, unless that is switched off, see *Documents encrypted or not* below). It does **not** hold the data key `VH_DATA_KEY` from the server's `.env`: without that key the IBANs and encrypted files of a backup cannot be read. A backup file ends in `.vhbak`.

**First: the backup key.** Under *Backup key* set a passphrase (at least 12 characters) or let Vereinsheim make one. Without it there are no backups. Write it down and keep it **outside the server** – in a password manager or a sealed envelope with the board – **together with `VH_DATA_KEY`**. Restoring needs both. Changing the key later does not re-encrypt earlier backups: keep the old key as long as you keep them.

**Every night** (from 02:00 club time unless you choose another hour) Vereinsheim makes a backup into the backup folder and tests it right away (decrypts it, checks every part and opens the database). Only when the test passed it cleans up: it keeps the newest passed backup of each of the last **14 days** and of each of the last **12 months**, backups made by hand for at least 30 days, and every backup marked *Keep*. If a night fails (or the server was off at that hour), it is tried again an hour later. The folder is `/data/backups` in the data volume unless the server's operator sets `VH_BACKUP_DIR` (for example a NAS mounted into the container); if that folder is missing (the NAS is not mounted), nothing is written and the page says so. The list shows each backup with its size and test result; *Test* tests it again (with an earlier backup key if it was made with one), *Keep* protects it from the clean-up, *Delete* removes it. When the last good backup is older than two days, every administrator sees a note at the top of the administration.

**Git repository (optional):** the backups can also go to a private repository on GitHub, Gitea or another Git server, after every nightly backup or with *Push now*. The way of access follows the address (`https://…` with user name and token, `ssh://…` or `git@host:…` with the deploy key); an address with a password in it is refused.
- Create an **empty private repository**. With **SSH** (recommended): *Make deploy key*, then add the public key shown to the repository's deploy keys **with write access**. With **HTTPS**: a user name and an access token that may write to this one repository; it is stored encrypted and never shown again.
- Enter the address (`git@github.com:club/backup.git` or `https://…`), *Save*, then *Test connection*.
- The repository holds exactly the backups of the server folder, as files under `backups/` (large ones in parts of 50 MB). Each push replaces the branch `vereinsheim-backup` with one new commit, on purpose (decided: no history): encrypted files cannot be compressed against each other, so a full history would grow by a whole backup every night. Do not protect that branch against forced pushes. Because a push replaces what is there, it stops when the branch holds a push that was not made from this server, or when there are far fewer backups than at the last push; check, then use *Replace the branch*. *Test connection* shows the fingerprint of the server's host key for SSH: compare it with the one your Git host publishes.
- **A repository with history:** because each push replaces the branch, members deleted for good leave the repository once their backups are gone from the folder. A repository that holds older commits (other branches, a history from before, or copies made with another tool) keeps them: delete that repository at your Git host and create a new, empty one, then push again. Some hosts keep replaced commits for a while; a new repository avoids that too.

**Download now:** *Download encrypted backup* prepares a fresh backup in the background and then downloads it (it is not kept on the server). Under *Unencrypted downloads*, after ticking that you understand, there are an **unencrypted backup** (`.tar.gz` with the database and the files; the documents in it stay encrypted with `VH_DATA_KEY`, unless that is switched off), **documents** (a zip) and a **readable export**: one CSV file per table in a zip, IBANs in plain text, without the files (SEPA files, documents), for using the data in a spreadsheet or another program. Cells that begin with `=`, `+`, `-` or `@` get an apostrophe in front, so a spreadsheet never runs them as formulas. The **documents** zip holds every document of the club decrypted: applications, cancellations, receipts, minutes, donation receipts, qualifications, SEPA files and pictures, in a folder per year and kind (`2026/Petty cash/2026-03-12 Receipt 0012 Balls.pdf`), with a list `index.csv`. It opens without Vereinsheim and without any key, and it cannot be restored from. A file that cannot be read is named in the note and in the zip. On the server the same zip is made by `docker compose exec app python -m app.cli export-documents /data/documents.zip` (add `de` for German names); fetch it with `docker compose cp app:/data/documents.zip .` and delete it there with `docker compose exec app rm /data/documents.zip`. None of these downloads needs a backup key; every one, also from the command line, is written to the audit log. A prepared download can be fetched once; one not fetched is removed after an hour.

**Restoring on this server:** *Restore* in the list, enter the day the backup was made to confirm (and its backup key if it was made with an earlier one). Vereinsheim checks the backup completely first, then backs up the current state (kept, shown as "before a restore") and replaces database and files. The backup settings of this server (key, schedule, repository, whether documents are encrypted), the audit entries written since the backup and your own sign-in stay. If the restore fails half-way, the files are put back and the message names the backup of the state before. A backup from a newer Vereinsheim is refused (update first), and an unencrypted file is restored only on the command line.

**Restoring on a new server** (after a disk failure, a move):
1. Install Vereinsheim as usual, but put the **old** `VH_DATA_KEY` into `.env` before the first start.
2. Copy the backup file to the server (from the repository: `git clone`, then join parts with `cat name.vhbak.part* > name.vhbak`).
3. Stop the app and restore: `docker compose stop app`, then `docker compose run --rm -v "$PWD/name.vhbak:/restore.vhbak:ro" app python -m app.cli restore /restore.vhbak` (add `--replace` if the new installation already has data; its state is backed up first). It asks for the backup key.
4. `docker compose up -d` and sign in with an account from the backup.

`python -m app.cli test-restore <file>` only checks a backup, and `python -m app.cli backup` makes one from the command line.

**Without Vereinsheim:** the format is open. After the header (36 bytes: `VHBACKUP`, version, scrypt parameters, salt, nonce prefix) come chunks of AES-256-GCM, each with a 4-byte length; the key is scrypt of the backup key. This script turns a `.vhbak` into the `.tar.gz` inside (database `db/vereinsheim.sqlite3`, the files, `manifest.json`):

```python
# decrypt.py: python decrypt.py backup.vhbak backup.tar.gz   (needs: pip install cryptography)
import getpass, hashlib, struct, sys
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
src, dst = open(sys.argv[1], "rb"), open(sys.argv[2], "wb")
header = src.read(36)
magic, version, kdf, log2n, r, p, salt, prefix = struct.unpack(">8sBBBBB16s7s", header)
key = hashlib.scrypt(getpass.getpass("Backup key: ").encode(), salt=salt, n=2**log2n, r=r, p=p, dklen=32,
                     maxmem=256 * 1024 * 1024)
aead, i = AESGCM(key), 0
while True:
    sealed = src.read(struct.unpack(">I", src.read(4))[0])
    for last in (0, 1):
        try:
            dst.write(aead.decrypt(prefix + struct.pack(">I", i) + bytes([last]), sealed, header)); break
        except Exception:
            if last: sys.exit("wrong key or damaged file")
    i += 1
    if last: break
```

**Documents encrypted or not:** on a server, applications, receipts, minutes, SEPA files and pictures are stored encrypted with `VH_DATA_KEY`. Under *Documents on the server* the role *Backup* can switch that off (untick *Keep documents encrypted*, *Save*), for instance when the server's disk is encrypted anyway and the files should be readable without Vereinsheim. Anybody who gets at the server's disk, a copy of it or an unencrypted backup can then read them, bank details and signatures in them included. Files that are already there are converted in the background, in both directions; the page shows how many are left. Bank details and passwords in the database stay encrypted in any case, and an encrypted backup is encrypted as a whole. A file that is missing or damaged stays counted; the server's log names its number. If the club publishes the privacy notice made by Vereinsheim, publish it again after a change, once no file is left to convert: its text follows the switch. The desktop app has no such switch, its files are always encrypted.

**Single documents without Vereinsheim:** the documents in the `files` folder (applications, receipts, minutes, SEPA files, pictures) are encrypted with `VH_DATA_KEY`, also inside a backup, encrypted or not, unless that is switched off (then the script only copies them under readable names). While Vereinsheim runs, use *Documents (zip)* above: it gives them decrypted, with readable names. Without it, this script decrypts them from an unpacked backup (`tar -xzf backup.tar.gz`) or a copy of the data folder; it asks for `VH_DATA_KEY` and writes them as number and stored name in a folder per year (`2026/12 application-7-2026-03-12.pdf`):

```python
# decrypt_files.py: python decrypt_files.py <folder> <target folder>   (needs: pip install cryptography)
import getpass, os, re, sqlite3, sys
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken, MultiFernet
os.umask(0o077)  # what it writes is for you only
source, target = Path(sys.argv[1]), Path(sys.argv[2])
database = [p for p in (source / "db/vereinsheim.sqlite3", source / "vereinsheim.sqlite3") if p.is_file()]
if not database:
    sys.exit("no vereinsheim.sqlite3 in this folder")
try:
    keys = MultiFernet([Fernet(k.strip()) for k in getpass.getpass("VH_DATA_KEY: ").split(",") if k.strip()])
except ValueError:
    sys.exit("this is not a VH_DATA_KEY (44 characters)")
good = bad = 0
for number, name, place, encrypted in sqlite3.connect(database[0]).execute(
        "SELECT id, name, location, encrypted FROM stored_file WHERE store = 'folder' AND location NOT LIKE '.%'"):
    try:
        content = (source / "files" / place).read_bytes()
        content = keys.decrypt(content) if encrypted else content
    except (OSError, InvalidToken):
        print("missing, damaged or another key:", place)
        bad += 1
        continue
    new = target / place[:4] / (str(number) + " " + re.sub(r"[^\w.-]+", "_", name))
    new.parent.mkdir(parents=True, exist_ok=True)
    new.write_bytes(content)
    good += 1
print(good, "files decrypted,", bad, "not")
```

Each encrypted file is a [Fernet](https://cryptography.io/en/latest/fernet/) token, an open format that libraries for many languages read. Without `VH_DATA_KEY` nobody can read them, not even with the backup key. The desktop app has its key in the file `data.key` beside the database, and its encrypted backups hold it in `manifest.json` (`data_key`).

### Docs

*Settings › Docs* (board only) connects **Docs**, the club's own document archive. It is optional: without it Vereinsheim works as before. The desktop app does not use it.

**What it does.** Vereinsheim puts readable copies of the kinds of documents you choose into Docs. Docs reads their text, so they can be searched here under *Club › Documents*. The original stays in Vereinsheim; the copy follows it: a replaced document is replaced, a deleted one goes.

**What goes there** is chosen kind by kind. Switched on at first: petty cash receipts, minutes, donation receipts. Off at first: attachments of meetings, membership applications and other papers of members, coaches' declarations, certificates and licences. SEPA files, bank statements, member lists and photos for the website never go to Docs.

!!! warning "Readable means readable"
    Docs stores the copies unencrypted so that they can be searched. Whoever has access to the server or the backups of Docs can read them. Switch on only what that is fine for.

**Connecting:**

1. On the server, let Vereinsheim reach Docs ([Docs](../ops/docs.md) under Operations).
2. In Docs, *Administration › Apps*: create a service token for the app `vereinsheim`. It is shown once.
3. Here, *Settings › Docs*: choose the kinds, paste the token, check the address, *Connect Docs*. The address given fits when both run on the same server. Documents that are there already go too, in the background; the page counts them. Those of a module switched off are not sent.

**Searching and opening.** *Club › Documents* looks for words in the documents and in their names. Everybody finds only what they may open here: the treasurer the receipts, a keeper only those of their own box, and so on. *Open* saves the original from Vereinsheim. Nobody needs an account in Docs for this, and an account there with the same login opens nothing. The menu shows the page to those for whom something could be there. Of each kind the first 20 are shown, out of the 500 best hits; more words make it narrower. The log notes that somebody searched, not the words. New documents are found after a few minutes. While Docs is not running, only the search is missing; every document still opens where it belongs.

**Reading receipts.** While *Petty cash receipts* go to Docs, it also reads a receipt chosen for a new entry in the cash book at once and suggests the amount and date ([Petty cash](#petty-cash), *Booking*). It stores nothing for that; the copy goes there only once the entry is booked. If the club publishes the privacy notice made by Vereinsheim, publish it again: its text mentions this.

**Reading in Docs itself.** Docs' administrators can give a group of theirs read access to Vereinsheim's documents (in Docs *Administration › People › Groups*). Nobody has it at first. Its members find and read all copies in Docs, whatever their role here: all kinds together, also papers of archived members and of modules switched off. They change and delete nothing. The log here does not show what they open. Give it only to people who may see all of this.

**If Docs is not running** nothing is lost: Vereinsheim tries again, first after a minute, later every half hour, and the page says so. *Check and send now* tries at once. Documents Docs does not accept (its check finds active content, for example) are listed with the reason and stay here only; they are tried again once a day, ten times at most. A changed text or name reaches the title in Docs within a day.

**Switching off and disconnecting.** A kind switched off, a deleted document and *Disconnect* send the copies to Docs' trash, where nobody can open them and which empties itself after 30 days. Read access given to groups in Docs ends with *Disconnect*. If Docs no longer exists, *Docs no longer exists* forgets the connection without waiting for it.

**After restoring a backup** the link pauses, because the restored state may be older than Docs. If this is only a trial installation, choose *Forget the connection here*: Docs stays as it is. *Continue* is for the installation the club goes on with; it names how many documents in Docs are not known here before it moves them to the trash there.

**Privacy notice:** once connected, the generated notice names the archive and the kinds. Publish a new version. If Docs runs at a provider and not on the club's own server, name the provider under the other recipients.

### VPN

*Settings › VPN* (board only) lets people reach the administration from anywhere. Because of the bank data it cannot be opened from the internet; the VPN is the closed way there for those you invite. Whoever looks after the server switches it on once ([VPN](../ops/vpn.md) under Operations). The desktop app does not need it.

**Inviting someone:**

1. Choose the account, name the device (“Anna's phone”), *Make QR code*. The account must exist already (*Settings › Administrators*).
2. On the phone: install the free app **WireGuard**, tap “+”, choose the QR code, scan it, switch the connection on.
3. Open the administration's address in the browser and sign in as usual. The page says *Connected* as soon as the phone has reached the VPN.

For a computer, *Save as file* gives the same as a file for WireGuard on Windows, macOS or Linux. Delete the file after importing it.

**One code per device,** shown only once and stored nowhere. Whoever has it gets into the VPN, though not into an account: signing in is still needed. So let the person scan it from your screen and send no photo of it. If it got lost, or there is a new phone, *New QR code* makes another and the old one stops working.

**Blocking.** *Block* cuts the device off within seconds, for example when a phone is lost; *Let in again* takes that back, with the same QR code. *Delete* is for good. An account that is disabled takes its accesses along, a deleted one too. An account without any role counts as switched off here; who leaves the board but keeps another role keeps the access too, until you block it. The first access, made on the server, belongs to no account: choose its account in the list, or it stays when the person goes. *New QR code* lets a blocked access in again with the new code. If you block the access you are using at that moment, you lose the connection yourself.

**Good to know:** the VPN can stay switched on: only Vereinsheim goes through it, everything else on the phone takes its usual way. The list shows when each device last connected, for the board only; what somebody does is not recorded there.

### My account

Your name, e-mail and language, and your password (the current one is needed to set a new one; the new one twice). A new password signs you out on your other devices.

## Switching to Vereinsheim

*Settings › Setup* helps a club move to Vereinsheim and make it its own: name, colours and logo, departments and groups with their contact persons, fee settings and rates, drafts of the consent texts, and the member list. Every part is optional; use what helps and leave the rest.

### The setup file from an AI assistant

1. On *Settings › Setup*, copy the prompt (*Copy prompt*), or take it from below.
2. Paste it into an AI assistant of your choice. It asks for the club's website and for your material: flyers, brochures, the fee rules, the statutes, the privacy notice. Upload or paste what you have.
3. The assistant answers with one setup file (JSON), as a code block and, where it can, as a file `vereinsheim-setup.json` to download. It leaves out what it does not know and lists it as open questions; values it concluded on its own are listed as guesses.
4. Save the answer as a file (or copy it), then in Vereinsheim *Choose setup file* (or paste it) and *Check*. The preview shows what would be created, changed, left unchanged or skipped, and every value that was not understood. Nothing is written yet. Check it before applying:
   - steps the assistant guessed are marked *guessed*, with its reason; its open questions, notes and the logo address are shown too;
   - the club's IBAN is shown in full: compare it digit by digit with the bank statement;
   - values of the example in the prompt are refused (its IBAN and creditor ID) or flagged (its names): the assistant copied instead of reading.
5. *Apply* takes over what the preview shows, through the same checks as the forms. A wrong value (a mistyped IBAN, say) is left out and named; the rest is applied. A fee rate or consent text with any wrong value is left out as a whole (without its department, a department fee would become the base fee); for descriptions and contact persons only the value is left out. A file never clears a value: `null` is ignored. A file with only notes or the logo address can be applied too.

**Afterwards**

- **Logo:** the assistant only names where the logo is (*Logo found at*). Download it and upload it under *Settings › Club look* (at most 200 KB).
- **Consent texts** never go live from the file: they wait as drafts on the setup page. Read and correct each one, then *Publish*; or *Discard* it. Publishing makes a new version that members are asked to agree to (*Consents*); over a text that is already live, Vereinsheim asks first, because every member then has to agree again. Without a `topic`, the key is made from the title. A link to the club's **terms of use** (`terms.terms_url`) waits as a draft in the same way, with the choice whether existing members are asked; the links to privacy notice and imprint are applied at once.
- **Contact persons** are found among today's members by name and shown with member number and year of birth. Names not found, and names several members share, are listed as open; import the member list and apply the same file again, or choose the person under *Structure*.
- **Fee rates without start day** start with the current fee period; the preview says so.
- **Notes and open questions** of the assistant stay on the setup page until you hide them. A later file replaces only what it has itself: its notes replace the notes, but the logo address and the questions of the earlier file stay if it has none; a draft it replaces is named in the preview.
- **Change or undo:** everything the file set is changed or removed as usual (*Structure*, *Fees*, *Settings*). Applying the same file again changes nothing; a corrected file only changes what differs (departments, groups and categories are found by name, rates by kind, department, category and start day).

**The prompt** (the same text is on the setup page, in English and German):

```text
You help a sports club switch to Vereinsheim, its new club management software. Your task: collect what
the club has already published and write ONE setup file (JSON) that Vereinsheim imports. The board checks a preview
before anything is applied.

1. Ask me for the address of the club's website and for any material I can upload: flyers, brochures, the fee rules,
   the statutes, the privacy notice, the club rules, the membership form. Read all of it (also the website's pages
   about departments, training times, contact persons and fees). If you cannot open web pages, ask me to paste their
   text.
2. Take only what is in the material. Never invent anything and never copy a value of the example below: leave out a
   field you do not know, and put the question into "open_questions". If you conclude something that is not written
   plainly (a colour taken from the logo, a fee period worked out from amounts), add it to "guesses" with its path
   (e.g. "fees.rates[2].amount") and a short note. Every section and field is optional.
3. Club: name, short name and colours (#rrggbb). Ask me which currency the club charges its fees in if the material
   does not show it, and give it as "club.currency" (ISO 4217 code: EUR, CHF, GBP, USD, …). In "club.logo_url" the
   full address (https://…) of the best logo file you find (SVG or PNG, at most 200 KB); the board downloads it and
   uploads it in Vereinsheim. "club.address_form": "du" if the club's German texts address members informally (du,
   dein), "sie" if formally (Sie, Ihr); leave it out if the material does not show it.
4. Departments with their training groups; "groups" at the top level are groups without a department. Descriptions
   at most 500 characters (training times, place).
5. Fees ("fees"):
   - "settings": "period_months" is how often fees are collected: every 1, 3, 6 or 12 months. The club's creditor
     name, IBAN, BIC and creditor ID only if they are in the club's own documents (e.g. the membership form).
     "direct_debit": true only if the club collects fees by SEPA direct debit (euro only); otherwise false. Outside
     the euro and without an IBAN, the club's account for transfers goes into "account_details".
     "year_start_month", "notice_weeks", "proration", "remittance" and "admission_from" only if the material says so.
     "family_cap": true only if the material says a family never pays more than its members would pay alone (the
     family fee is capped at the sum of the single fees).
   - "categories": members with rates of their own. By age with "age_from" and "age_to" (whole years; the age on the
     first day of the fee period counts). Categories that are not about age, such as pensioners, students or passive
     members: give only the "name"; the board assigns them to the members.
   - "rates": "kind" is "person" (the fee of one member), "family" (one fee for a whole family instead of the single
     fees) or "admission" (a one-off fee on joining). Without "department" it is the club's base fee; with
     "department" it is the fee of that department, which comes on top of the base fee. "category" names a category
     of the file; without it, the rate is the standard rate. "amount" in the club's currency as written in the
     material, always as text with a decimal point ("60.00"), with "per": "period" (one fee period), "month",
     "quarter", "half_year" or
     "year"; admission fees "once". Vereinsheim converts the amount to the fee period. "valid_from" is the first day
     (yyyy-mm-dd); if the material does not say, leave it out (Vereinsheim then takes the start of the current fee
     period) and ask in "open_questions".
6. Contact persons ("contact", "deputy" of the club, a department or a group): only people the club names publicly,
   written "First Last". Vereinsheim finds them among the members after the member list is imported.
7. Consent texts ("consents"): take the club's privacy notice, club rules and photo consent as drafts, per language
   ("de", and "en" if there is an English version) with "title" and "body". "topic" is a short key such as
   "privacy", "rules", "photos" or "data_use"; left out, Vereinsheim makes it from the title. "required": true only if
   members must agree to it. The drafts are not published automatically; the board reads and publishes them. If the
   club has no text, you may write a short draft and list it in "guesses". This is no legal advice.
8. "letterhead": the club's postal address and contact as printed on its letters ("sender", one line each) and up
   to three footer columns ("footer": board, bank, register and tax number), only as the club publishes them (the
   imprint usually has them). "terms": the addresses of the club's own pages with terms of use, privacy notice and
   imprint, if it has them. "modules" only if I tell you which parts of Vereinsheim the club wants to use.
9. Member data does not belong here. Do not ask for member lists, addresses or bank data of members, and do not use
   them: the member list is imported in Vereinsheim itself (Settings › Setup, with a template for Excel or
   LibreOffice). If I paste personal data of members, remind me of that.
10. Write "notes", "open_questions" and the notes of "guesses" in English. Dates always as yyyy-mm-dd.
11. Answer with exactly one JSON code block that holds the setup file, then list the open questions in plain words.
    If you can make files, also give me the file as "vereinsheim-setup.json" to download. Tell me: "Upload the file
    in Vereinsheim under Settings › Setup, check the preview, then apply it."

The fields (all optional, keys in English):
format "vereinsheim-setup", version 1
source: website (https://…), documents [file names], made_on
club: name (≤ 120 characters), short_name (≤ 40), primary, accent (#rrggbb), logo_url (https://…),
      currency (ISO 4217: "EUR", "CHF", "GBP", "USD", …), address_form ("sie" or "du")
contacts: contact, deputy ("First Last")
departments[]: name, description (≤ 500), contact, deputy,
               groups[]: name, description (≤ 500), contact, deputy
groups[]: name, description, contact, deputy (groups without a department)
fees.settings: period_months (1, 3, 6 or 12), year_start_month (1–12), notice_weeks (0–52),
               proration ("month" or "period"), family_cap (true or false), creditor_name (≤ 70), creditor_iban,
               creditor_bic, creditor_id,
               remittance (≤ 140), admission_from (yyyy-mm-dd), direct_debit (true or false),
               account_details (≤ 200, the club's account when it has no IBAN)
fees.categories[]: name, age_from, age_to (whole years 0–120), sort
fees.rates[]: kind ("person", "family", "admission"), department, category, amount ("60.00"),
              per ("period", "month", "quarter", "half_year", "year"; admission: "once"), valid_from (yyyy-mm-dd)
consents[]: topic (lower case letters, digits, _), required (true or false),
            content {"de" / "en": {title (≤ 200), body (≤ 20 000)}}
letterhead: sender (≤ 8 lines, \n between them), footer [≤ 3 columns, ≤ 4 lines each]
terms: terms_url, privacy_url, imprint_url (https://…)
modules: fees, portal, attendance, messages (true or false)
notes[], open_questions[] (≤ 1000 characters each), guesses[]: path, note

Example (only the shape: its club, people and bank data are made up and never belong in the file):
{
  "format": "vereinsheim-setup",
  "version": 1,
  "source": {"website": "https://www.tsv-beispiel.de", "documents": ["Flyer 2026.pdf", "Fee rules.pdf"]},
  "club": {"name": "TSV Beispielstadt 1898 e. V.", "short_name": "TSV Beispielstadt",
           "primary": "#1f5fa8", "accent": "#f2b632", "logo_url": "https://www.tsv-beispiel.de/logo.png",
           "currency": "EUR", "address_form": "du"},
  "contacts": {"contact": "Erika Mustermann", "deputy": "Max Mustermann"},
  "departments": [
    {"name": "Turnen", "description": "Kinder- und Erwachsenenturnen", "contact": "Erika Mustermann",
     "groups": [{"name": "Kinderturnen 4-6", "description": "Mo 16:00, Halle 1", "contact": "Max Mustermann"}]}
  ],
  "groups": [{"name": "Lauftreff", "description": "Sa 9:00, Parkplatz am Stadion"}],
  "fees": {
    "settings": {"period_months": 6, "creditor_name": "TSV Beispielstadt 1898 e. V.",
                 "creditor_iban": "DE02120300000000202051", "creditor_id": "DE98ZZZ09999999999"},
    "categories": [{"name": "Kinder", "age_from": 0, "age_to": 17}, {"name": "Passiv"}],
    "rates": [
      {"kind": "person", "amount": "60.00", "per": "period", "valid_from": "2027-01-01"},
      {"kind": "person", "category": "Kinder", "amount": "5.00", "per": "month", "valid_from": "2027-01-01"},
      {"kind": "person", "department": "Turnen", "amount": "24.00", "per": "year"},
      {"kind": "family", "amount": "120.00", "per": "period", "valid_from": "2027-01-01"},
      {"kind": "admission", "amount": "20.00", "per": "once", "valid_from": "2027-01-01"}
    ]
  },
  "consents": [
    {"topic": "privacy", "required": true,
     "content": {"de": {"title": "Datenschutzhinweise", "body": "Wir verarbeiten …"}}},
    {"topic": "photos", "required": false,
     "content": {"de": {"title": "Fotos", "body": "Ich bin einverstanden, dass …"}}}
  ],
  "letterhead": {"sender": "Sportplatzweg 1\n12345 Beispielstadt\ninfo@tsv-beispiel.de",
                 "footer": ["Vorstand: Erika Mustermann, Max Mustermann", "Amtsgericht Beispielstadt VR 1234"]},
  "terms": {"privacy_url": "https://www.tsv-beispiel.de/datenschutz", "imprint_url": "https://www.tsv-beispiel.de/impressum"},
  "notes": ["The fee rules of 2024 are the newest found."],
  "open_questions": ["Since when does the department fee for Turnen apply?"],
  "guesses": [{"path": "club.accent", "note": "taken from the logo"}]
}
```

The format is described exactly by its JSON Schema: *Download schema* on the setup page (`GET /api/v1/setup/schema`).

### The member list

Member data is imported in Vereinsheim, never through the AI: do not paste names, addresses or bank data of members into a public AI service.

1. If you start a new list: *Download template* (Excel, opens in LibreOffice and OpenOffice too; or CSV). The sheet *Notes* explains every column and shows an example; the sheet *Members* starts empty, and every row you fill in is imported. In the CSV template the example row starts with `#Example (skipped)`; only that exact row is skipped. When copying from another list, use *Paste special › Values only*, so leading zeros (postcode, phone) survive.
2. An existing list or the export of your old club software also works: CSV (UTF-8, UTF-16 or Windows-1252, separated by semicolons, commas or tabs; Excel's `sep=;` line is understood) or Excel (.xlsx), up to 10 000 rows. Old .xls and .ods files: save them as .xlsx or CSV first.
3. *Choose member list*. Vereinsheim guesses each column from its header (German or English); correct a column with its selector, or pick *(skip)*. Needed are first and last name (or one column with the full name) and the joining day; for rows without one, give a joining day for all.
4. The preview shows the first rows as they will be imported and lists every row that is not plainly fine: problems (missing name or joining day, a date that is no date, a two-digit year, a wrong IBAN, a member number or mandate reference that is taken or twice in the file, a quotation mark that is not closed) and possible duplicates (same name and birthday as a member or an earlier row; a missing birthday counts as "maybe the same"). Rows with problems are skipped; correct them in the file and import again.
5. **Departments and groups** the list names but Vereinsheim does not know are counted ("Football: 212 rows"). *Create them* adds them; *Import without them* takes the rows without these departments. A cell such as "Rehab, heart" is first looked up as one name, then split at commas and slashes.
6. **Families:** rows with the same text in *Family* become one family, but only members of this import (or existing members with the same birthday or member number), and at least two. Make the text unique, e.g. "Mustermann, Musterweg 1". The preview lists each family with its members and who pays (the first with an IBAN) and says when someone's own IBAN is then not used.
7. *Import* creates the good rows, in steps with a progress bar. It cannot be undone as a whole; the imported members are tagged with the import, and *Show imported members* lists them. If the import stops (connection lost), *Continue* goes on where it stopped; rows already imported are never imported twice.

**Good to know**

- Importing the same file again doubles nobody: members already there count as duplicates and are skipped. With *Import possible duplicates too*, a row with the same name, birthday and member number as a member is still never imported twice.
- Dates as `20.12.2026` or `2026-12-20`, years 1900 to 2100. Without an account holder, the member's own name is taken; check it for children. An IBAN without mandate date is imported, but not debited until the date of the signed mandate is entered; the preview counts these rows.
- With mobile and landline, the mobile becomes the phone (WhatsApp, text messages) and the landline goes into the notes.
- Cells that start with `=`, `+`, `-` or `@` are kept as they are; every export of Vereinsheim defuses them (see *Reports*).
- Remove a member imported by mistake on their page (*Delete*).

## Reports

Under **Reports** (module *Exports and statistics*, switched on by default under Settings › Modules) are the statistics of the membership, the federation report and the member export. The board, the treasurer and the membership role read the statistics and the report; the board, the treasurer and the membership role export member lists and change the age bands; bank columns only the board and the treasurer.

### Statistics

Choose the day (*As of*, today by default). The page shows the members on that day, the average age, the average years of membership (all periods together) and the average years of the current membership, then:

- **Joins and leaves per year** as a chart and a table, with the members on 1 January of each year. A membership counts as a join in the year it began and as a leave in the year of its last day.
- **Departments, groups, gender, fee categories, age bands and years of membership**, each as a table with bars. A member in two departments counts in both. Years of membership count all periods together (someone who left for two years and came back keeps the years before); *Years of the current membership* counts only the period since the last joining.
- **Age distribution** in steps of five years (*As a table* shows the numbers).

Counts on an earlier day are right: Vereinsheim counts the membership periods, so someone who left and joined again counts only for the times they were a member, and departments and groups by their own dates. A withdrawal before the start never counts. *Excel* and *CSV* download the tables (counts only, no names).

**Age bands:** under *Age bands* at the bottom (board and treasurer), as lower bounds separated by commas, starting with 0. The default `0, 7, 15, 19, 27, 41, 61` are the bands of the sports federations: up to 6, 7–14, 15–18, 19–26, 27–40, 41–60, 61 and older.

### Federation report

The table most federations ask for once a year (Bestandserhebung of the Landessportbund): members by age band and gender, for the whole club and for each department, as of 1 January by default. Age counts as *year of the day minus year of birth*, as the federations do (everyone born in 2020 is 7 in the report of 2027); under *Age bands and age counting* you can switch to the exact age on the day and set the report's own bands. Members without a birthday stand in their own row, members without gender in the column *not given*. Download it as Excel (a sheet per department) or CSV.

### Member export

1. **Who:** the same filters as the member list (search, status, department, group) and more: fee category, gender, age from/to, an *As of* day (default today), joined or left between two days, the answer to a consent (*agreed*, or *not agreed* including no answer; needs the membership role) and the order. One file shows one day: status, departments, groups, age and fee category are those of the *As of* day (someone born later has no age). *Export* on the member list opens this page with the list's filters (also the filter of a list import). The number of members is shown at once.
2. **Columns:** tick the columns. A **preset** sets them at once; *Report to the sports federation* (birth year, gender, department) and *Contact list* come with Vereinsheim. Save your own choice under a name; a preset can be deleted. Bank columns only the board and the treasurer can export. The **IBAN** is masked (`DE89 •••• 3000`) unless *Full IBANs* is ticked, which only the board and the treasurer can.
3. **File:** Excel (.xlsx), or CSV with UTF-8 (Excel since 2016, LibreOffice) or Windows-1252 (older programs; characters it lacks become `?`), separated by semicolons (German Excel), commas or tabs. Dates are real dates in Excel and `2026-12-20` in CSV.
4. *Export* prepares the file in the background (with progress for long lists); then *Save file* fetches it. The file lies encrypted on the server only until it is fetched (it is never part of a backup), and only the person who asked for it can fetch it; *Save again* saves it once more while the page is open. After reloading the page, *Exports not saved yet* lists your own files of the last hour; a file that is not fetched is deleted after an hour.

**Good to know**

- No cell is ever run as a formula (a name typed as `=HYPERLINK(…)` in the sign-up portal stays text): in Excel files every text is a text cell; in CSV files, which have no types, a cell that starts with `=`, `+`, `-`, `@` (also the full-width forms), a tab or a line break gets an apostrophe in front. That includes phone numbers such as `'+49 170 …`, which Excel would otherwise compute.
- Control characters (from old data) are left out of Excel files; new entries refuse them in address and account fields.
- Every export is in the audit log with the names of the filters and columns (and whether full IBANs were asked for), never with the values or names of members.
- A file with full IBANs holds bank data: keep it on an encrypted drive and delete it when it is no longer needed.

## Attendance

Under **Attendance** (module *Attendance lists*, on by default) the club keeps who was at which training. Coaches enter it on their phone through their personal **coach link**; the board and the membership role set up the plan, correct entries and see the month and the statistics.

### Weekly times

*Attendance › Weekly times*: per group, *Add weekly session* with weekday, time from–to, place and the first day (optionally the last). Every week then has a planned session; nothing has to be created by hand. **Breaks** (holidays, the hall closed) take the planned sessions of those days out, for one group or all. Times are the club's clock times: a session at 18:00 stays at 18:00 when summer time begins or ends.

### Who is on a list

The list of a session holds the members of the group **on that day**: coaches and helpers first, then the participants. Someone who joins the group on the 10th is on the lists from the 10th; someone whose group membership ended is no longer on later lists, but stays on the lists of the days they were there. Members who left the club are on lists only until their last day. Members whose membership rests that day stand at the end of their role, marked *resting*: *Everybody else present* does not mark them, but who comes all the same is marked by hand.

### The coach link

*Attendance › Coach links* lists today's coaches and helpers (and who writes for the website). *Make link* makes the personal link, optionally with a **PIN** of 4 to 8 digits that the phone asks for on every new start; show the QR code or send the link, it is shown only once. One link covers every group the person leads **today**: when their coach or helper role ends, the link stops working, and it works again when they get a role back. *New link* replaces the link (the old one stops), *Block* stops it at once, *PIN* sets, changes or removes the PIN. After five wrong PINs the link waits 15 minutes; after **20 wrong PINs in a row** it is **locked** (shown in the list) until you set a new PIN or make a new link. Links and PINs are made only by the board and the membership role, also when the attendance module is off (a link opens whole groups as soon as it is on); the website's editors choose under *Website › Coaches* who writes about which department.

On the phone the coach opens the link once and adds the page to the home screen: it then opens like an app. The phone keeps the link; opening another working link asks before replacing it, a link that does not work does not touch the kept one, and a link that does not work *at the moment* (blocked, role paused) stays and works again when the board allows it. Only *Remove from this device* removes it, with the entries waiting on the phone. The parts:

- **Attendance:** today's and the last days' sessions, and the coming week. Tap a session, then per person *P* (present), *E* (excused) or *A* (absent); *Everybody else present* fills the rest; *Save*. Coaches enter for **today and 3 days back** (setting); older entries only the board corrects. *Cancel session* marks a session as cancelled, also up to a week ahead; what was entered stays and comes back if it is held after all. A session the board cancelled (or one in a break) only the board holds again. A session past midnight can still be entered the next morning. *Add a session* adds a match or extra training for today, if the club allows it (setting, at most 2 per group and day by default); such sessions are marked "added by a coach" in the month, to be confirmed before coach payments.
- **No network** in the gym: *Save* keeps the entry on the phone and sends it as soon as it can (the page says how many entries wait, *Try again* sends now). Entries also wait while the server is busy or asks for the PIN again; only an entry the server refuses for good (too old by now, no longer the coach's group) is dropped, and the page says so. The phone keeps only group, day, member numbers and the ticks, never names; sending twice does no harm. Honestly: without a connection the page can only show what waits, not the groups and lists – a page installed and opened once with a connection starts offline and offers *Try again*; the lists themselves need the network. When the page comes back to the front, and after midnight, it asks for the day again.
- **Contacts:** the address book of the own groups. Coaches always see the names; **phone and e-mail** (also of guardians and emergency contacts, not of other contacts) only of members who agreed to the consent *Contact details for coaches* (choose or publish it under *Attendance › Settings*; without it: names only). *To the phone* saves a person, *All to the phone* the group as a contact file (vCard). Addresses, birthdays and bank data are never shown.
- **Message:** to the own groups (and their parents), by e-mail and/or WhatsApp, as *Information*; *Club duty* only if the club allows it (setting, off by default). Helpers send only if the club allows it (setting, off by default). The same rules as for the board: WhatsApp only to who agreed, information not to who unsubscribed. The coach sees names and who is not reached, not the addresses. Without a club WhatsApp number the coach sends from their own phone, one tap per person – then the number lands on the coach's phone, so only members who agreed to *Contact details for coaches* (and their contacts) get it; the others are "not reached" (the message log says why) and need e-mail or the board. At most 10 messages per coach in any 24 hours (a new link does not reset it); every message is in the board's message log.
- **Statistics:** the own sessions and hours per month, and per group how often each member on today's list was there, counted from the day the coach began to lead the group.
- **Website:** if the person writes for the website (see *Website › Coaches write along*).

### Saying ahead that one cannot come

With the module *Members' area* on, members and parents see their coming trainings there and press *Cannot come* until the training begins, or take it back. No reason is asked. In the coach's list and in the month the person then carries the tag **will not come**, and the button that marks the rest as present marks them as excused. It is no attendance by itself: the coach still enters who was there. The club can switch this off under *Attendance › Settings*. What was told ahead is deleted 90 days after the training.

### Missing consents in the list

Whoever has not answered a current text under *Consents* carries the tag **Consent missing** in the coach's list. A tap shows the open texts: the coach explains them or lets the person read them, chooses *agrees* or *does not agree* for each, and saves. For minors a parent or guardian answers, and their name goes with it. On the member the answer stands with the way *coach*, the coach's name and the time.

- Only **coaches** of the group see the tag, not helpers, and only for people who are in the group today.
- Who has answered already, also with no, is not asked again; the coach does not change an answer given. The board does that on the member, or the member through their link.
- A *required* text can only be entered as agreed. If somebody does not agree, it stays open and the board settles it.
- The consent that opens **phone and e-mail in the coaches' address book** is not asked by coaches, because they would open that access for themselves. It comes through the confirmation link or the board.
- Recording needs the network. All of it can be switched off under *Attendance › Settings*.

### Month, corrections and export

*Attendance › Month*: choose the group and the month. The table shows people by sessions (✓ present, e excused, ✗ absent, · not in the group on that day) with sums; *Excel* and *CSV* download it. Tap a session to correct it on any day, change its times or place, cancel it or hold it after all; *Add a session* adds a single one. Deleting a recorded session brings a planned one back as planned.

### Statistics

*Attendance › Statistics*: per year the hours of each coach and helper by month (sessions they were entered as present in; the base of the coach payments later; the hours of deleted coaches stay, as "(deleted person)") and per group the sessions held and cancelled (sessions in a break are not counted as cancelled), the average present and each member's attendance.

### Good to know

- **Deleting a member** for good keeps their attendance without the name ("(deleted person)"), so counts and hours of past sessions stay right. **Archiving** a member stops their coach link and their website departments; attendance of archived members cannot be entered or changed (take them out of the archive first). **A group with attendance** cannot be deleted; end its members' group memberships instead.
- Every entry is in the audit log with who made it (an administrator or a coach link), never with names.
- The module can be switched off under *Settings › Modules*; its data stays. With it off, coach links open only the parts of the other modules that are on (website, competitions, halls).

## Petty cash

The module *Petty cash* (Settings › Modules, off by default) keeps simple cash books: income, expenses and the balance of each cash box, with the receipt as a photo or PDF. A club can have several boxes (the main cash, a department's, the kiosk, a summer party), each kept by one or more people.

**Who does what**

- The **board** and the **treasurer** see every box, add and change boxes, keepers and categories, and get the reports and files.
- **Keepers with an account** book in the boxes they keep. Give them the role *Petty cash*: they then see nothing but their own boxes (not even the member list). A keeper who holds another role (treasurer, board) books as well; an account whose roles cannot book is not taken as keeper. Keepers work on the administration site, so their phone needs the club's VPN or LAN like every administrator's.
- **Keepers without an account** (a member who runs the kiosk) are named on the box as responsible; someone with an account books the receipts they hand in. When such a member is archived or deleted for good, they are taken off the box.
- A box without keepers is marked *no keeper* in the list: name at least one.

### Boxes

*Petty cash › Cash boxes › New cash box*: name, department if it belongs to one, the opening balance (what is in the box today) and the day, the keepers. The first box also adds a list of categories to start with; change it under *Settings*.

- **Change** a box: *Edit*. The opening balance and day only change while the box has no entries and no cash count.
- **Below zero:** normally a box cannot spend more than is in it (cash cannot be negative, not even for a moment: an expense is refused when the book would go below zero after it, in the order of the book; book the income first). Tick *The balance may go below zero* for a box whose keeper pays out of their own pocket first.
- **Close** a box that is no longer used: first move what is left to another box or the bank, then *Close*; its book stays readable and *Open again* brings it back. A box with entries is never deleted; one made by mistake (no entries) can be.
- **A box that was lost or stolen:** count it with 0 (*Count the cash*: the missing amount is booked as a cash count difference), then close it.

### Booking

*Petty cash › Cash book*, made for the phone: choose *Expense* or *Income*, type the amount and what it was for, pick a category, take a photo of the receipt (or choose a PDF) and *Book*. The date is today unless you change it.

- **Date and amount from the receipt:** where the club uses *Docs* and receipts go there, the amount and date are filled in a moment after you choose the photo or PDF, only in fields you have not filled in or changed yet (the date starts as today). **Compare them with the receipt before you book:** a crumpled or tilted receipt can be misread, for example with the net amount instead of the total. You can go on typing and book at any time. If nothing is found or Docs is not running, fill in the fields yourself. A receipt added to an entry later is not read.
- **Receipts:** a receipt is optional, but every entry without one (income too) is marked and counted in the report. Photos are made anew on the server (smaller, turned the right way, without location or camera data); PDFs are kept as they are, and only taken when they are a plain document: not password-protected, at most 50 pages, without scripts, actions or attached files. At most 10 MB. Receipts are stored encrypted unless that is switched off under *Settings › Backup*. A receipt handed in later: tap the entry, *Add receipt*. A wrong photo can be replaced on the day of booking (*Other receipt …*); after that a receipt stays, and it is never removed.
- **To another box:** *To another box* books the amount out of this box and into the other one, linked to each other. Keepers move cash only between boxes they keep; the board or the treasurer move it elsewhere.
- **Bank:** cash paid into the club's account, or taken from it, is booked under *To or from the bank*.
- The list shows the month (or the whole year) with the balance before and after and the **running balance** after each entry; tap an entry for its actions. Below it, *Cash book as PDF* and *Cash book as Excel* make the book of this box for the period chosen (keepers too, for their own boxes).

### Correcting

Entries are never deleted and their date and amount never change, as for any book of a club. For a few days after booking (*Settings › Days for changes*, default 7) the text and the category can still be changed, until the cash is counted or the entry reversed. The days count as they were set when the entry was booked: raising them later opens no older entry. Every change is kept (*changed* on the entry, and in the PDF).

A wrong entry is **reversed**: tap it, *Reverse*, give a reason. The reversal books the same amount the other way, on today's date; both stay in the book, crossed out. Then book the right entry. Reversing a transfer reverses it in both boxes, so only someone who keeps both boxes (or the board and the treasurer) can do it.

### Counting the cash

*Count the cash*: type what is in the box and who counted. If it differs from the book, the difference is booked as an entry of its own (*Cash count difference*). Everything up to the count is fixed from then on, and nothing can be booked on an earlier day. Count at least at the end of each year, and whenever the box changes hands.

A **wrong count** is not reversed: count again. The new count books the difference to the wrong one, and both stay in the book.

### Reports and files

**Voucher of an entry:** in the cash book, tap an entry and *Voucher (PDF)*: a cash receipt for income or a payment voucher for an expense, with the club's letterhead, the number in the club's format (*Settings › Letterhead*) and lines to sign, for example where a shop gave no receipt.

*Petty cash › Reports* (board and treasurer): a month or a year, one box or all, with the balance before and after, income and expenses per category (transfers, bank and cash count differences apart) and the entries without a receipt. The total of all boxes leaves transfers between boxes out of income and expenses and shows them on a line of their own.

The files are made in the background (a year of receipts takes a moment): the button shows the progress, then *Save* fetches the file. It can be fetched once, by who asked for it, within an hour; it is not part of backups.

- **Cash book as Excel or CSV:** every entry with box, number, date, kind, text, category, income, expense, running balance and receipt, amounts with the digits of the club's currency. The CSV is separated by semicolons in German and by commas in English. Texts a spreadsheet would run as a formula are made harmless, as in every export.
- **Cash book as PDF:** one box with the club's letterhead, balance brought forward, every entry (the table head on every page), totals and the cash counts; for the files or the auditors.
- **Receipts as ZIP:** the receipts of the period, a folder per box (its number and name), named by number and date, with an index.

**Good to know**

- **Keeping:** in Germany cash books are kept 10 years and receipts 8 years, from the end of the year (§ 147 AO, since 2025). Vereinsheim never deletes entries or receipts by itself. Check with your tax adviser; this is no legal advice.
- **Restoring a backup** puts the whole club back as it was then, the cash books included: entries booked after that backup are gone and must be booked again.
- The currency is the club's (*Fees › Settings*). Once anything has been booked or counted in the petty cash, it can no longer be changed; before that, the opening balances follow it.
- Every booking, change, reversal, count and download (each receipt, each file) is in the audit log with the names of the fields, never amounts or texts.

## Coach payments

The module *Coach payments* (Settings › Modules, off by default) pays coaches and helpers from the attendance lists by bank transfer and keeps the yearly tax allowances in view. It is for the **board** and the **treasurer**; coaches see their own payments on their coach link.

**What is paid:** every session of the period that was held (not cancelled) for each person entered as *present* as **coach** or **helper**, on a day they were a member of the club. A person is on a session's list once, in the role of that day: someone who is coach and helper of a group is paid once, as coach. A session a coach **added on the phone** (a match, an extra training: not in the plan) is paid only once the board confirmed it. Sessions of people **deleted for good** are not paid (the run says how many there are).

### Rates

*Coach payments › Rates › Add a rate*: for whom (the club, a department, a group or one person), the role (coach or helper), per **session** or per **hour**, the amount and the day it is valid from.

- **The most specific rate wins on a day:** the person's over the group's, the group's over the department's, the department's over the club's. Set the club's first; add others only where they differ.
- **A new rate from a day** replaces the older one of the same scope and role from then on; sessions before keep the old one. A rate changed in the middle of a period pays each session at the rate of its day.
- **Per hour**, a session pays its clock length times the rate, rounded to the cent for each session (45 minutes at €12.50 = €9.38).
- A rate a final run paid with stays as it is (*paid with: stays*); add a new one from a later day. Others can be changed or deleted; drafts follow at once.

### Runs

*Coach payments › Runs › Make the draft* settles the next period (month, quarter, half-year or year: *Settings*): the last one that has ended and has no run yet, else the current one. One run per period.

- Tap a person for their sessions with date, group, role, length, rate and amount. **Warnings** tell what to look at: no bank account, no rate, close to or over the yearly allowance, no declaration for the year.
- **Correct** adds an amount by hand, plus or minus (travel costs, a session paid in cash), always with a reason. *Correction for someone not in the list* pays someone who led no session.
- The draft is computed again whenever rates, confirmations, allowances or its corrections change; when attendance changes, the run says so: *Compute again*. Computing again always gives the same result for the same lists.
- **Make final** once the period has ended (a run of the current period says *The period runs until …*: attendance may still come). Choose the pay day: by default the next banking day; for euros only a TARGET business day (no weekend, 1 January, Good Friday, Easter Monday, 1 May, 25/26 December), at most 15 days ahead. The run is computed once more; if who gets what differs from what you see, you are asked to look again. Everyone paid needs a bank account at the member (an IBAN that SEPA reaches, for euro clubs); an account outside the EEA (Switzerland, UK …) also needs the person's town, country and BIC, and the club's address under *Fees › Settings*. Sessions still waiting for confirmation or without a rate need the tick *Make final although …*; each person beyond the yearly allowance needs their own tick. The run is then locked; it keeps the accounts as they were (a later change at the member does not change its list or file).
- **Sessions entered late:** attendance entered or confirmed after a period's run was final (an entry sent late from a phone without network, a session confirmed later) is paid with the next run, as lines of their own with their date (*from an earlier period*). Only periods that have a final run are carried; nothing is paid twice.
- **Not a member that day:** sessions on days the person was no member of the club (a leaving day entered later) are not paid; the run lists them with person and day. Pay them by a correction if right.
- **Delete draft** removes a draft. A final run is not deleted: **Cancel run** (with a reason) only if its transfers were not made or were taken back; it then no longer counts, and the period can be settled again.

### Confirming sessions coaches added

*Coach payments › To confirm* lists sessions coaches added on their phone, with who added and who led them. The **board** ticks and **confirms** or **rejects** them (the treasurer sees the list but pays, not confirms). *Decided* shows earlier decisions; a decision can be taken back while no final run paid the session. Nor can a paid session be deleted (cancel the run first): entered again, it would be paid once more. A decision holds for the session as it was: if its times or the people who led it change later, it is *Changed since the decision* and waits again.

### Paying

- Each run shows when its transfer file was last downloaded and by whom. A cancelled run's file comes only on purpose (tick, named *CANCELLED-…*): it must not go to the bank.
- **SEPA transfer file** (euro clubs): one file per final run (pain.001.001.09, the format German banks take since 2023) for the upload to online banking. It pays from the account under *Settings* or, left empty, the club's account under *Fees › Settings*. Purpose: *Settings › Purpose* with the placeholders {club}, {period} and {name}.
- **List as Excel or CSV** (every currency): name, account holder, IBAN or account, amount, purpose and pay day, for paying by hand, other currencies or the books. A draft's list shows today's bank data; a final run's list the accounts as they were when it was made final.
- **Statements:** one PDF per person with every session, rate, correction and the allowance of the year, with the club's letterhead; *All statements* as one PDF for printing; *Send statements by e-mail* (final runs, module *Messages* with a mail server, and the right to send messages): each person gets their own as an obligatory message, also those who opted out of information. People without an e-mail address are counted: print theirs.

### Allowances

*Coach payments › Allowances*: German tax law leaves payments for training and supervising in a non-profit club tax-free up to the **Übungsleiterpauschale** (§ 3 No. 26 EStG: €3,000 a year until 2025, €3,300 from 2026), other voluntary work up to the **Ehrenamtspauschale** (§ 3 No. 26a: €840, from 2026 €960). Both amounts are shipped for euro clubs and can be changed per year (click an amount; *Default* goes back).

- Per person, choose which allowance applies (or *No allowance*, for example when the club pays through a mini-job). The list shows what final runs paid in the year, what drafts plan and what is left, with a bar; a draft warns from the share set in *Settings* (default 90 %) and when it would cross the allowance.
- The year of a payment is the year of the run's pay day. When the period ends in another year than the pay day (December paid in January), *Counts for the allowance of* lets you choose the year; the figures and warnings follow the choice before you tick anything. Check with your tax adviser which year is right.
- The shipped amounts are German tax law; clubs elsewhere enter their own amounts or none.
- **Declaration:** the allowance holds once a year for all such activities together, so clubs ask each person to declare that they do not claim it elsewhere. *Record the declaration* notes the day, a note and, optionally, the signed paper (photo or PDF, stored encrypted unless that is switched off). Once a final run paid under the allowance of that year, the declaration is its voucher and cannot be removed.

### On the coach link

With the module on, the coach link has a tab **Payments**: the own sessions of a year with their state (*waits for confirmation*, *not confirmed*, *being settled*, *paid*, *not settled yet*), the own payments, and how much of the allowance is used. It only shows; nothing can be changed there. Amounts appear once a run is final. **Former coaches** (who no longer lead a group, or left the club) keep this tab while they have sessions or payments of this or last year: their link then opens only it.

### Good to know

- **Bookkeeping:** final runs keep their amounts, rates and names. A member who is in a **draft** cannot be deleted for good (delete or finalize the draft first). After the final deletion, final runs keep the name until their own retention ends (the archive's years, from the end of the run's year); then the daily job removes name, payee and account from the run and its transfer file, the amounts stay. The person's rates go with them; declarations a final run relied on stay (without the person) until that run's retention ends, others go.
- The **currency** is the club's. Once a run is final, it can no longer be changed; before that, rates and the allowance table follow it. In other currencies than the euro there is no SEPA file and no shipped allowance amount.
- **Department rates** follow the department the group belongs to today (moving a group to another department changes the rate of drafts).
- Everything that changes something, and every download of a file or statement, is in the audit log with the names of the fields, never amounts, reasons or accounts.
- This is no tax advice: check the allowances and the declaration with your tax adviser.

## Competitions

The module *Competitions* (Settings › Modules, off by default) keeps who started at which competition and how it went: league matches, tournaments, championships, races. It counts medals and personal bests, keeps the club records and evaluates a season for the club, a department or a group. Coaches enter the starts and results of their groups through their coach link. The **board** and the **membership role** do everything else.

### Disciplines

*Competitions › Disciplines › New discipline*: name, what is measured and which way is better:

- **Time** (lower is better), typed as `12.34`, `1:02.35` or `1:02:03`; the decimals (0 to 3) say how exact.
- **Distance**, **points** or a **number** with a unit (`m`, `P`, `kg`) and decimals; higher is better unless you choose otherwise. *Values below zero* allows penalties (points and numbers only).
- **Place only** (a tournament, a match): no value, only the place.
- **Team discipline** (relay, match): only teams start in it.

Results are typed with a point or a comma; more decimals than the discipline has are refused, never rounded. After a colon come two digits (`1:02.35`, not `1:2.35`); a time of nothing is refused. Three digits after the separator a language uses for thousands are refused as unclear (`1,234` in English, `1.234` in German): type `1.234` or `1234`. A discipline with results keeps how it measures; switch it off (*In use*) instead of deleting it.

### A competition and its results

*Competitions › New competition*: name, first day (and last day of several), venue, kind and level (the lists of the settings), the group whose coaches look after it (its department follows) and a note. Then *Enter a start*: who starts (a member of the group on that day, or *Find a member* for any member of the club on the first day; archived members are not offered), discipline, an optional category ("women", "open", a weight class), state (*planned*, *registered*, *started*, *did not start*, *disqualified*) and for a start the place and the result. The **entry fee** is for information only (it does not go into fee runs). Categories match whatever their case ("Women" and "women" are one; the field suggests those used before). The list is sorted by discipline, category and result; places 1 to 3 are marked (shared places count for each), **PB** marks a personal best.

- **Age class:** worked out from the birth date on the first day, by the federations' rule "year of the competition minus year of birth" (an U12 athlete stays U12 all year, whatever the birthday) or by the exact age (setting). It follows when the first day moves, and for competitions from today on also when the class list, how the age is counted or a member's birth date changes (earlier competitions keep the classes they were held in); tick *Set the age class by hand* to keep one of your own. Without a birth date there is none.
- **Teams:** *New team* with a name, the participants of the group on that day (*Add the participants of …*) and/or members ticked one by one. A team starts like a member; its places count for each of its people in the ranking.
- **Personal best:** a result that is better than every earlier one of the member in that discipline (an equal one is no new best; the very first result counts as a personal best too); teams have none.

### Coaches

In the coach link a coach sees, under *Competitions*, the competitions of the groups they lead today (the last season and everything ahead), enters starts, results and teams of members who were in the group on the competition's day, and may add competitions for their groups (setting). They can change entries until 30 days after a competition (setting); older ones only the board corrects; the days of a competition that has begun stay as they are. Coaches see names, age classes and results, never birth dates; **entry fees and notes** are the board's (coaches neither see nor change them), as are results on the website and the calendar. Switching off *Coaches enter starts and results* hides the part in the link. With the attendance lists off, the links are made under *Competitions › Coach links*. *Statistics* in the same part shows the season of each own group: competitions, starts, places, personal bests and the ranking of today's members. A coach link works with only this module on, too.

### Evaluation and club records

*Competitions › Evaluation*: a season (calendar year, or from the month of the settings, "2026/27") for the whole club, a department or a group: competitions, starts, members who started, places 1/2/3, personal bests and the **ranking of members** (by first, second, third places, then starts). Tap a name for the member's history with their best per discipline. *Results as Excel*, *Ranking as Excel* and *CSV* make the files (texts a spreadsheet would run as a formula are made harmless).

*Competitions › Club records*: per discipline and category the **overall** best and the best per age class (entries without an age class count only overall), who set it and who equalled it later; as Excel or CSV. The files are made in the background: the button shows the progress, then *Save* fetches the file once (within an hour).

### On the website

With the module *Website* on, a competition can get its **date in the website's calendar**: *Make a date from it* adds a draft that the editors publish (a date with the same title on the same day is linked instead; never a second one; if the calendar has other dates on those days, they are offered first and *Make a new date anyway* makes one). *Choose an existing date* links one; a date more than 7 days away from the competition is linked only after *Link it anyway*. One date belongs to one competition; unlinking takes *Show the results on the website* back. The membership role can make such drafts; nothing is public until the website's editors publish the date **and** the results are ticked. Tick *Show the results on the website* under *Edit*: the date's page then shows the results of who started (disqualified starts are left out). **Members are named only with their consent** to the topic chosen under *Competitions › Settings* (the shipped text *Competition results on the website*, with first and last name); everybody else, archived and deleted members too, appears as "participant". A **team** appears by its name only when every member agreed, else as "Team"; age classes only when they are classes of the settings. In a small field an anonymous result can still point to a person; leave the results off the website there.

### Good to know

- **Deleting a member** for good keeps their results without the name ("(deleted person)") and without the note, so result lists, medal counts and club records stay right; such a result can still be corrected, never given to somebody else; they leave every team. **Archived** members keep their results but cannot be entered anew.
- Deleting a group or department keeps its competitions (without the group).
- Every entry is in the audit log with who made it (an administrator or a coach link) and the names of the fields, never results or names.
- The module can be switched off under *Settings › Modules*; its data stays.

## Training plan

The module *Training plan* (Settings › Modules, off by default) plans the sessions of the attendance lists: which exercises in which part, how long, and afterwards how it went. Coaches plan and report the sessions of their groups through their coach link; the **board** and the **membership role** do everything else.

### Exercises

*Training plan › Exercises › New exercise*: title, category (the list of the settings), usual minutes, intensity, ages (from, up to), department, equipment, a description in Markdown (**bold**, lists, links; no raw HTML, no pictures from other sites), tags, links (only `http://` or `https://`; videos are **linked, never embedded**, so no other site learns who reads the plan) and a picture. The picture is made anew on the server (at most 1200 pixels, without metadata); a drawing of the set-up is best, people should not be recognisable. With the module *Competitions* on, an exercise can name a discipline. The search finds words in title, equipment, category and tags (accents and capitals do not matter), filters by category and tag; *Show exercises switched off* lists the others. An exercise that a plan or template uses is switched off (*In use* unticked) instead of deleted; plans keep it.

### Plans of a week

*Training plan › Plans* lists the sessions of a week (from the attendance lists, with their breaks and cancellations) for one group or all, each with the state of its plan. Tap a session to plan it:

- *Find an exercise* and *Add “…”* puts an exercise into the phase chosen under *Add to* (warm-up, main part, cool-down, or the phases of the settings) with its usual minutes; *Free part* adds a part without exercise (a water break, a talk). Change the minutes and the note of each part, move parts within their phase with ↑ ↓, give a part another phase with the choice before its title, remove it with ✕. The total is shown; a hint appears when the parts take longer than the session.
- *Copy last week* takes the parts of the same weekly time one week earlier (else the group's plan of that day); *Use template* takes a template's parts. A plan with parts, saved or only on the screen, is replaced only after *Replace*. The copy is independent: changing it leaves the source as it is.
- *Led by*: who leads the session (coaches and helpers of the group that day); a coach who plans through the link leads their plans.
- The goals of the **season** (below) for that day are shown at the top.
- *Plan another time* plans a time that is not in the attendance lists (a match, an extra session) with group, day and times; without the attendance lists this is the only way. Templates and *Copy last week* work there too.
- Leaving a plan that is not saved asks first. If somebody else planned the session while it was open and empty, saving says so instead of replacing their plan.
- *Delete plan* asks and names what goes with it: the coach's feedback and the participants' answers cannot be restored.

A cancelled session takes no new plan; a plan made before the cancellation stays, takes no feedback and counts as not held. Times are the club's clock times: summer time moves nothing, and "last week" is seven calendar days back.

### Templates

*Training plan › Templates*: a template has a name, parts and a note and is used for any group. Given a **weekly time**, it is that time's template: its sessions offer it first. *Keep as template* (under *Plans*, in a plan) keeps a plan as a new template. Deleting a template leaves the plans made from it.

### Season

*Training plan › Season*: per group **macro cycles** (a season, a half year) and **meso cycles** inside them (a few weeks with one focus), each with days and goals. Macro cycles of a group do not overlap, nor do meso cycles of one macro cycle; a macro cycle cannot be shortened past its meso cycles. Deleting a macro cycle deletes its meso cycles.

### Feedback

From the session's day on, *How did it go?* takes a rating from 1 (poor) to 5 (very good), what worked and notes. Under *Minutes done per part* enter the minutes only where they differed from the plan; empty means as planned. *Take the feedback back* removes it again.

**Participants' feedback** (setting, off by default): *Ask the participants* (from the session's day on, not for a cancelled session) makes a short link for the session, shown once to copy and share with the group (participants from the set age, or their parents, as the setting says). The page asks for a rating and an optional comment, **no name**; it is anonymous: no address of the sender and no time of day are stored (nor does the audit log mention answers), and each device answers once (sending again changes its answer). Comments with web addresses are refused, and more than 100 answers from one network within an hour wait. The link stays open until the end of the last of the set days after the session (and closes when the session is cancelled); *New link* stops the earlier one, *Close the link* ends it (answers stay). Average and comments are shown only from the set number of answers on (default 3), the comments sorted by their text, not by when they came. In a small group a comment can still point to a person: say so when sharing the link.

### Coaches

In the coach link the tab *Training* lists the sessions of the groups the coach leads today, from the set days back to the set days ahead (default 7 and 14). The coach plans them like the board (library, free parts, templates, last week; another time within the same days), gives feedback after the session and, if the club allows it, opens the participants' link. Planning is **online only**: without network the plan is not saved and stays on the screen (unlike attendance, there is no queue). The texts for coaches and participants follow the club's address form (Sie or Du, German only). Switching off *Coaches plan … through their link* hides the part. A coach link works with only this module on, too; with the attendance lists off, the links are made under *Training plan › Coach links*.

### Statistics

*Training plan › Statistics* for a period, a group and a coach:

- **Minutes per category, tag and phase**, planned and done. A plan counts once its day has come and its session was not cancelled; *done* counts only plans with feedback. The categories and tags are those of the exercises as they are now; an exercise with several tags counts for each; free parts count as "other".
- **Per month**: plans, minutes, the coaches' average rating and the participants' average with the number of answers. Only sessions with at least the set number of answers count here, so the table never shows a single participant's rating.
- **Attendance per group** (with the attendance lists on): sessions with attendance entered, the average present with and without a plan, and the correlation of the coach's rating with the number present (from 5 sessions with both; it shows going together, not cause).
- **Per coach**: plans, with feedback, minutes, average rating.

### Good to know

- **Deleting a member** for good keeps the plans they led, led by "(deleted person)"; the statistics keep them.
- Deleting a group deletes its plans and season; deleting a weekly time keeps its plans: those of sessions with attendance entered stay with them (as single sessions), the others become plans of a free time. A plan whose weekly time was moved to another day stays on its own day.
- Every change is in the audit log with who made it and the names of the fields, never texts or ratings; the participants' anonymous answers are not in it.
- Notes, feedback and comments stay until their plan is deleted: better write nothing about injuries or other private matters of a person.
- The module can be switched off under *Settings âº Modules*; its data stays.

## Sports Badge

The module *Sports Badge* (Settings › Modules, off by default) helps members on the way to the **German Sports Badge** (Deutsches Sportabzeichen): who achieved what this year, what is still missing, and how many badges the club gave per year. The examination card, the performance tables and the confirmation stay with the sports federation and its examiners.

### How the badge works

- There are four areas: **endurance, strength, speed and coordination**. In each area one exercise is enough. The official performance table for age and sex says whether a result is bronze (1 point), silver (2) or gold (3).
- Every area needs at least one point. Together 4 to 7 points are bronze, 8 to 10 silver, 11 and 12 gold.
- On top comes a **proof of swimming**. A child's counts until the end of the year they turn 17, an adult's for its own year and the four after. For somebody's first badge it has to be from the same year.
- It is possible from the calendar year in which somebody turns 6. What counts is the age reached in that year.

### Entering

*Sports Badge › People* lists everybody with an entry in the year, or a whole group. A click on a name opens the person; *Add somebody* finds anybody else.

- *Enter a result*: area, exercise (with the official ones suggested, free text works too), the result as you wrote it down, and what it is enough for. The app does not contain the performance tables: look the result up there. Several tries are fine, the best one of an area counts; *not enough yet* keeps a try without points.
- *Enter swimming*: the day and how it was shown.
- *Enter badge*: once the examination card is confirmed. Badges of earlier years, also from other clubs, can be entered with their year, so the count is right.

**Coaches** enter results and swimming for the people of the groups they lead today in their coach link, under *Sports Badge*, for this and the last year. Badges are entered by the board and the role *Members* only. The setting *Coaches enter results* switches the coaches' part off.

### What members see

In the members' area the tab *Sports Badge* appears as soon as there is an entry: the points per area, what is missing for the next badge, how long the swimming counts, and earlier badges. Parents see it for their children under 18. Nobody sees other people, and nothing is published.

### Good to know

- Enter only people who want to take part.
- Coaches see the progress and the age of everybody in their groups, because the requirements depend on the age.
- Archived members stay as they are and are hidden here; when a member is deleted for good, their results, proofs and badges go too.
- The module can be switched off under *Settings › Modules*; its data stays.

## Donations

The module *Donations* (Settings › Modules, off by default) records who gave the club what and issues the receipts German donors need for their tax return (*Zuwendungsbestätigungen*, after the official samples of the Federal Ministry of Finance). The **board** and the **treasurer** use it. The receipts are German tax forms: they are printed in German whatever the language of the app, and only in euros (a club in another currency can record donations but issues no receipts). This is no tax advice; in doubt ask your tax adviser.

### The club's tax data

*Donations › Settings*, once, exactly as the latest notice of the tax office says:

- **Issuer**: the club's name (empty: the name of Settings › Look) and address.
- **Tax office** (its place, as printed after "Finanzamt"), **tax number**, the **kind of the latest notice** and its **date**: the *exemption notice* (Freistellungsbescheid, or the annex to the corporation tax notice) with its **last assessment period** ("2021 bis 2023"), or, for a new club, the *notice under § 60a AO* that the statute meets the requirements.
- **Purposes promoted**, as they complete "zur Förderung …" on the receipt and as the statute says, e.g. "des Sports (§ 52 Abs. 2 Satz 1 Nr. 21 AO)". With a § 60a AO notice a second field asks for the same purposes in another case, because they also complete "Wir fördern nach unserer Satzung …": "den Sport (§ 52 Abs. 2 Satz 1 Nr. 21 AO)".
- **Membership fees are not deductible**: always ticked for a sports club. Membership fees of a club that promotes sport are no donations (§ 10b Abs. 1 Satz 8 EStG); every receipt then confirms that it is no membership fee, and the module has no way to certify one.
- **Place of issue**, who signs and their function.

The top of the page says **until when receipts may be issued**: five years after the date of an exemption notice, three years after a § 60a AO notice, counted to the day (§ 63 Abs. 5 AO). From the number of days in the settings (180) before that day a warning shows; after it, issuing is refused until the newer notice is entered. A notice dated in the future is refused, and so is a receipt dated before the notice it cites.

**Receipts made by machine:** receipts for money donations may carry a printed signature once the club has told its tax office that it issues them this way (R 10b.1 Abs. 4 EStR). Enter the day you told the tax office and draw the signature once (*Draw signature*); then tick *Make receipts for money donations by machine*. Such receipts carry the signature and the note that they were made by machine and are valid without a handwritten signature. Receipts for donations in kind and expense waivers are always signed by hand.

### Donors and donations

*Donations › New donation*: who gave — a **member** (name and address come from the member list), a **known donor**, or a **new external donor** (a person or company that is no member: only name and address, the least a receipt needs; *Donors* lists and changes them) — then the kind:

- **Money**: day, amount and how it came (transfer, cash, direct debit, other). Up to €300 paid through a bank (transfer, direct debit), a simplified proof is enough for the donor's tax return: the bank's confirmation of the booking and a slip made by the club that states the purpose, the club's exemption and whether it is a donation or a membership fee (§ 50 Abs. 4 EStDV). The list marks such donations; a receipt can still be issued. A cash donation needs a receipt.
- **In kind**: the **exact description** (what, age, condition, purchase price), the **value**, the **origin** (private assets: what it would sell for today; business assets: the value of the withdrawal plus VAT; or the donor gave none although asked), how the value was found and whether documents (invoice, appraisal) are kept. Only goods count, never work or the use of something.
- **Expense waiver** (*Aufwandsspende*): somebody waives the reimbursement the club owes them, e.g. for travel. It counts only if the claim was **granted beforehand by the statute or a contract** (or a board resolution), **in earnest and not on condition of the waiver**, the **club could have paid** it, and the waiver came **soon after it fell due**: within three months, or within a year for a regular activity (BMF letter of 24 August 2016). The form asks for these; the day of the donation is the day of the waiver. The receipt says "Verzicht auf Erstattung von Aufwendungen: Ja".

A donation that a receipt certifies can be neither changed nor deleted: cancel the receipt first.

**From the bank statement:** in *Fees › Bank statement*, an incoming transfer that is no fee payment shows *Book as donation*. The donation form opens with the bank's day and amount (they stay as booked) and suggests the donor or member all of whose names are in the sender's name; it is a guess, so check it. If several fit, the form names them and you choose. The row then shows "booked as a donation" and is never booked as a fee payment too, also when the same statement is read again; deleting the donation offers the row again. A row that belongs to a membership fee by its reference is refused; one that only looks like a fee (a word with "Beitrag" in it or the word "fee", or name and amount of an open fee) needs the tick *It is a voluntary donation, not a membership fee*.

### Receipts

- **One donation:** *Issue receipt* in the list (money, in kind, expense waiver). The page asks before it issues: the number is used up for good, a receipt can only be cancelled.
- **A year of a donor:** *Without a receipt in …* lists the donors whose money donations and expense waivers of the year have no receipt yet; *Collective receipt* certifies all of them on one receipt (*Sammelbestätigung*) with an annex listing each donation, its day, the amount and whether it is a waiver. A collective receipt covers exactly one calendar year (a donation of 31 December goes on that year's receipt, one of 1 January on the next). Issued within the year, its period runs from 1 January to the day of issue; a later one of the same year starts on 1 January again and holds only the donations not certified yet. Donations in kind always get a receipt of their own.

Receipts are **numbered per year of issue** without gaps ("2026-0001"). Each is drawn once from the data of that moment and **stored** (encrypted unless that is switched off) as the club's copy, which the club must keep (§ 50 Abs. 7 EStDV); *Club's copy (PDF)* fetches it. The texts follow the official samples word for word; only the passages that apply are printed (the kind of notice, the origin of a donation in kind). A donation is certified **only once**: as long as a receipt is valid, a second one for it is refused (the database refuses it too).

A receipt carries the logo, colour, footer columns and page numbers of the club's letterhead (*Settings › Letterhead*); above the title stands the issuer from the donation settings, and the footer names the receipt instead of the club's own footer line. An official receipt may take **one A4 page** at most and carry neither thanks nor advertising on its front: keep such texts out of the footer columns. Long texts are set smaller, then the footer columns are left out; if it still does not fit, issuing is refused until the purposes, the description or the address are shorter.

- **Duplicate:** a donor lost the receipt: *Duplicate for the donor* gives the stored copy marked "DUPLIKAT … ausgestellt am …" on every page; the receipt counts its duplicates.
- **Cancel:** a receipt was wrong (amount, donor): *Cancel receipt* with a reason. It keeps its number and copy, marked cancelled; its donations can be corrected and certified again with a new number. Ask the donor to return the original: whoever issues a wrong receipt is liable for the tax lost (§ 10b Abs. 4 EStG).

### Good to know

- **Retention:** receipts and donations are records. They are kept for the years of the archive settings (default 10, from the end of the year), then the daily job removes the stored copy, the donor's name and address and the reason of a cancellation (amounts and numbers stay); external donors and members deleted for good who have nothing younger lose their name and address too.
- **Deleting a member** for good keeps their donor record with the name and address of then, so the receipts stay complete until the retention is over; a member without donations simply goes.
- **Currency:** once donations are recorded, the club's currency is no longer changed.
- Every change is in the audit log with who made it and the names of the fields, never amounts or names; fetching a copy or a duplicate is logged too.
- The module can be switched off under *Settings › Modules*; its data stays.

## Work hours

The module *Work hours* (Settings › Modules, off by default) keeps the hours members owe the club each year: festivals and working days with **shift lists** that members sign up for on their phone, the hours they did, and at the end of the year a **substitute fee** for missing hours, charged with the next fee run. The **board** and the **membership role** do everything; closing a year (the money) is the board's alone.

### What members owe

*Work hours › Settings*: the hours per member and year (10 by default), the ages (the age reached in the year counts: year minus year of birth, so whoever turns 18 owes the whole year; without a birth date a member owes hours, and the year's overview says so), hours of their own per fee category (0 for none), whether members exempt from fees (honorary members) owe nothing, and whether a member who joins or leaves within the year owes only for their months (each begun month counts, like the fees). **Families** do their hours together by default: the family owes what its members owe together, at most the *limit per family*, and every hour any of them did counts, a child's too. *Exemptions* (tab *Year*) set what one member owes in one year instead of the rules (0 for exempt), with a reason: illness, an office in the club. Archived members are left out. Months in which a membership rests throughout do not count (can be switched off).

### Tasks and shift lists

*Work hours › Tasks and shifts › New task*: name, day (and last day), place, a note for helpers, a **lead** and whether members sign up through their link. Then the **shifts**: what (grill, cake stall, clearing up), day, from and to (a shift may run past midnight), how many helpers it needs and the hours it counts per helper (default: its length). The list shows per shift who signed up, who waits and how full it is. *Add a member* puts someone on a shift; when it is full they go on the **waiting list**, unless *Even when full* is ticked (the shift then shows "overbooked"). Fewer places keep everybody; more places, or someone leaving, move the first one waiting up, until the shift begins. *Edit the shift* corrects what, day, times, places and counted hours (sign-ups stay, the counted hours follow the new times unless set by hand) and gives a shift a lead of its own; once somebody is confirmed for it, its day and times stay (take the confirmation back first). *Delete the shift* asks first. *Shift list as PDF* prints the list to hang up, with empty lines for the free places.

After a shift the lead (or the board, under *Who helped*) says who **helped** and who **did not come**; the hours of those who helped are booked with the shift's day, once, whoever confirms. Taking it back takes the hours back.

### Helper links

*Work hours › Helper links*: a personal link per member (`/helper#…`, shown once; a new one stops the older; *Block* for a lost phone). With it a member, on the phone and without an account:

- signs up for shifts of open tasks, for themselves or anybody of their family; a full shift puts them on the waiting list;
- cancels up to the hours before the shift the settings say (24 by default); later they tell the club. The waiting list can be left until the shift begins. This also works when the task takes no sign-ups any more;
- sees the year's account (owed, done, missing) and hours: of the family together, or of each person where families do not do their hours together. Last year stays on the page until the board closes it (when the club kept hours in it);
- reports hours done without a shift (where the settings allow it); they count once the board confirms them under *Hours* (*Reported, to confirm*). At most 50 reports per person wait at a time, and only days of the membership count;
- as a task's or shift's lead, confirms who helped.

Each link takes at most 30 changes in 15 minutes. A coach who leads a task confirms its shifts in their **coach link** too (part *Shifts*).

The list of links shows *no longer a member* for somebody who left: their link does not work any more.

### Hours

*Work hours › Hours*: the year's hours with who, what and how long; *Book hours* for anything done without a shift (hours as `2`, `1,5` or `1:30`). *Edit* corrects day, time and note, *Delete* asks first; hours from a shift are changed at the shift. Hours count in the year of their day: a shift on 31 December counts for that year, even when it is confirmed in January.

### Closing the year

*Work hours › Year* shows per member or family what they owe, did and miss and what the missing hours cost (missing hours × the rate of the settings, rounded to the cent); *Who* lists the people of a family with why they owe what they owe. *Statements as PDF* and the row's *PDF* make the statement of an account; *Excel* (hours and amounts as numbers) and *CSV* the year.

When the year is over, the board closes it: *Close the year…* shows how many further claims it makes and their total, *Close and charge* makes them. Each claim goes to the family's payer (without a payer: the member who owes most) or the member and is charged by their next fee run (*Fees*, further claims), or asked for at once there. The module *Fees* must be on. A year is closed once; if the hours changed since the page was opened, closing is refused (look again). In a closed year nothing changes any more (hours, shifts' confirmations, exemptions); its statements keep who belonged to each account, what each owed and did, and the currency of then. *Open the year again…* deletes its claims, but only while no fee run has charged them. More hours than owed are not carried into the next year.

### Good to know

- Archiving a former member stops their helper link and takes them off shifts still ahead (who leaves is taken off the shifts after their last day in the night after it); a closed year shows them as "(former member)" on the page, in statements and exports, until they are taken out of the archive. **Deleting** a member for good deletes their shifts and hours; a closed year keeps its account and what they owed and did without the name. A further claim that waits for a fee run holds the deletion back (as every further claim does).
- Everything that changes something, and every file, is in the audit log with the names of the fields, never hours, names or amounts.
- The module can be switched off under *Settings › Modules*; its data stays.

## Honours

The module *Honours* (Settings › Modules, off by default) lists the year's **anniversaries of membership** and **round birthdays**, keeps the honours given (pins, honorary membership) and makes **certificates** and the **list for the general assembly**. The **board** and the **membership role** use it; birthdays only the board sees.

### Kinds of honours

*Honours › Kinds*: name, kind (pin, honorary membership, other), the anniversary it is for (25 for the silver pin: the list of anniversaries suggests it) and order. *Offer the fee exemption* marks honorary memberships: when honouring, *Exempt from fees from now on* sets the member's fee exemption (only for those who manage fees, with the module *Fees* on). A kind that was given is switched off (*In use*) instead of deleted.

### Anniversaries and birthdays

*Honours › Anniversaries* lists, per year, the members who reach one of the settings' anniversaries (10, 25, 40, 50, 60, 70 by default). **All memberships count together**, like the statistics: a member who left for a year and joined again celebrates a year later (the anniversary moves on by the days away); the membership must still run on that day. Joined on 29 February: the anniversary is on 28 February in other years. Each row says whether the member agreed to congratulations in public (the consent topic of the settings). *Honour* opens the form with the anniversary and the suggested kind; an anniversary of the same years is honoured once. Times in which a membership rests count; with that setting off they move the anniversary on like a break. The statistics count that time in any case.

The **board** also sees the year's **round birthdays** (the settings' ages, and with *Every birthday from age* each one after; born on 29 February: on 28 February in other years) of today's members, with the honour given; a birthday, too, is honoured once.

### Honours, certificates and the general assembly

*Honours › Honours*: the honours of a year or of all years; *Honour a member* for other occasions too (a birthday with the age, another reason); *Edit* corrects an honour. *Certificate* makes the PDF: the settings' title and the text of the occasion (anniversaries, birthdays, other occasions; each has a shipped text) with `{name}`, `{honour}`, `{years}`, `{date}`, `{club}` and `{reason}` (an empty line starts a paragraph; one that stays empty, such as a reason not given, is left out; other placeholders are refused, `{years}` also in the text for other occasions, which have none), the club's name and logo and lines for the signatures with place and date. *List for the general assembly* (PDF or Excel) holds the honours given in the year and the year's anniversaries not honoured yet.

### Congratulations in public

Birthdays and anniversaries are internal. Whether the club may congratulate somebody on the notice board, in the club magazine or on the website follows the consent topic chosen under *Honours › Settings*; *Publish the shipped text* publishes the ready-made consent *Congratulations on birthdays and anniversaries* (choosing the topic needs the right to manage consents).

### Good to know

- **Deleting** a member for good deletes their honours; archived members leave the lists, and their certificates are no longer made.
- Everything that changes something, and every certificate and list, is in the audit log with the names of the fields, never names or reasons.
- The module can be switched off under *Settings › Modules*; its data stays.

## Assemblies

The module *Assemblies* (Settings › Modules, off by default) runs the meetings of the club's bodies as the statutes say: the general assembly, the board, a department's or the youth's assembly, committees. It invites in time, keeps the check-in list on the day, counts quorum, votes and elections, writes the minutes with the results inserted, has them signed and stores them as PDF; the offices of the club with their holders and terms come along. The **board** does everything; the role **Secretary** conducts the meeting and writes and signs the minutes. Your statutes decide: Vereinsheim carries out what you set; no legal advice.

### Bodies and offices

*Assemblies › Bodies and offices › New body*: name, kind, department, and the rules of the statutes:

- **Who may vote:** the club's members, a department's members, or the holders of the body's own offices (the board). On top: **from age** and **up to age** (on the meeting's day: who turns 18 that day votes; a new general assembly starts with 18, other bodies with 16, empty means no limit), **months of membership**, **only active members** (in a group on the day). Members without a birth date count as old enough; the invitation says how many. Members whose membership rests on the day are invited like the others, but do not vote (the invitation tells them; when a rest is entered or ended after inviting, *Invite those still missing* sends them the right one), unless *Members whose membership rests vote too* is ticked; please compare with your statutes. Who comes is added as a guest.
- **Minors:** not invited, **guardians invited too** (a copy for the guardians of members under 18, no vote of their own), or **guardians vote for them** (members below the age vote through one guardian; the guardians get the invitation). Guardians are the member's contacts of the kind *guardian* who receive club messages.
- **Invitation:** days of notice, forms (e-mail, letter, website), the deadline for motions in days before the meeting.
- **Proxies** allowed and how many one present member may carry; **quorum** (none, a number present, or a percent of those entitled, rounded up); whether **abstentions count** as votes cast (usually not); whether meetings go into the website's **calendar** (general and departments' meetings yes, the board's no).

Each body has **offices** (chair, deputy, treasurer, secretary, youth warden, auditor …) with seats, the years of a term (0: open) and whether a holder **stays in office until a successor** is chosen. *Add a holder* records somebody by hand (appointed, co-opted, from before Vereinsheim); *Edit* shows what changes an office and its terms: *End the term* when somebody resigns or is removed; *Correct* changes the days of a term, *Remove* takes one away that was entered by mistake; *History* shows who held the office when and why it ended (a term ended by mistake: *Take the end back*). **Terms ending soon** (within 90 days, setting) and terms past their end are listed on top.

### A meeting and its invitation

*Meetings › New meeting*: body, title, ordinary or extraordinary, day, times, place and/or an online link, a note for the invitation. Under *Preparation*: the **agenda** (information, resolution, change of the statutes, election with its office and seats; the majority each needs: simple, absolute (more than half of the votes present, so abstentions work like *no*), two thirds, three quarters, which a change of the statutes starts with; secret ballot), files for the agenda (PDF or picture, up to 10 MB each), and the **motions** with the day they came in (later than the deadline: marked *late*). An item's **text** and the motion it deals with are printed in the invitation: write the new wording of the statutes there. The note, the items' texts, the motions and the minutes take formatting, tables and links, in the e-mail and in the PDF. *Add a picture* below a text attaches a picture to the meeting and shows it where the cursor stands; one that is there already is inserted by its name. Pictures the invitation shows do not go along as separate files too; in PDFs they are at most as wide as the text.

*Invitation* shows the **latest day** per form and how many get an e-mail or a letter. The deadline is counted carefully: “14 days” means 14 full days between the day the invitation goes out and the meeting's day, neither counted; a letter adds the days it travels (setting, 3). A last day on a Saturday, Sunday or holiday moves to the working day before (Germany's nationwide holidays; under *Settings* those of your state, every year, and single days of your own). Days are those of the club's calendar, so summer time changes nothing. *Invite now* sends the e-mails through the outbox (an obligation: also to those who unsubscribed from information; each in their language with the agenda and the invitation as PDF) and lists the others as **letters to print** (*Letters to print*: one PDF with your letterhead, each in the member's language, marked printed; it holds only those not printed yet, *All letters again* the whole stack). Files go with the e-mail up to about 6.5 MB together, because many mail servers refuse more; the e-mail names those left out. The preview counts letters without a complete address. After the latest day Vereinsheim warns and invites only after *Invite anyway*: a late invitation can make the meeting contestable. *Invite those still missing* reaches members who joined since and those whose e-mail failed (by letter, or at an address corrected since). Moving an invited meeting means inviting again; the new invitation says which day it replaces. With the website on, the meeting gets a **draft date** in its calendar (the editors publish it); cancelling takes a draft away. **Cancelling** a meeting stops the e-mails still waiting; those who were invited already are told when you press *Tell those invited by e-mail* and print the *Letters that say so*.

### On the day

*Open the meeting* (before its day the app asks once more, because nobody can be invited afterwards; opened by mistake? *Take the opening back* works while nothing is recorded yet): those entitled on its day are counted for the quorum, and the body's **rules of that moment** (name, who may vote, proxies, quorum, abstentions) are fixed for this meeting: changing the body later changes no meeting already opened. **Check-in** is made for a phone: votes present against the quorum on top, a search, one tap on *Here*. *Proxy* gives an absent member's vote to a present one (refused beyond the body's limit); for a minor whose guardian votes, *Guardian here* with the guardian's name; *Leaves* takes the vote (and the proxies carried) away; guests have no vote. Who is checked in and turns out not to be entitled (a birth date corrected) is listed apart and can be taken off.

**Votes:** yes, no, abstentions and invalid, as counts (never who voted how), and the wording decided; the outcome follows the item's majority. A tie is rejected; more votes than present are refused, also when nobody is checked in: a body that does not use the check-in fills in *Votes present* with the count. Without a **quorum** the page warns, and a vote is recorded only after *Record anyway*; the minutes then say so. Once counted, the majority of an item is fixed; *Take back* the result to change it. **Elections:** candidates (members, or a name), votes per candidate, for several seats the number of valid ballots; equal votes for the last seat elect nobody: *A further ballot* keeps the first in the minutes, and *Further ballot between …* leaves only those with equal votes. Whoever is elected already keeps the seat and does not stand in the further ballot: it fills the seats still open, and only its own votes count. Elected candidates *accept*; then *Apply to the office …* shows the new terms (from the meeting's day for the office's years) and the terms that end the day before (with several seats the longest-serving, or whom you choose), and *Apply* makes them, also after the minutes are signed. Only the board applies.

### Minutes

*Minutes*: chair and minute taker, opening, notes per item, the wording decided, closing; attendance (with proxies, guardians, guests and who left), quorum, votes and elections come into the PDF by themselves. *Draft (PDF)* any time. *Close the meeting* allows the signatures; check-in, votes and texts can still be corrected until both signed. Then chair and minute taker **sign** on the screen (or type their name). Once both signed, the PDF is stored (in the language of the one who signs second) and the meeting is **locked**: nothing of it changes any more; a correction is a resolution of the next meeting. A change before the second signature, also of votes, attendance or the agenda, takes the first one back. Afterwards the board sends the minutes by e-mail (to those present or everybody entitled, for minors to their guardians, not to those who unsubscribed from information; a second time only after asking; needs the module *Messages*) and makes a **summary for the website** (a draft post with the resolutions as written, without the meeting's pictures; names of those elected only when ticked).

### Good to know

- Members who **leave** end their terms on their last day (nightly), **archived** members on the day they are archived. Deleting a member for good keeps their name in offices, candidacies, motions and the attendance of held meetings: these are records of the association; invitations go.
- A meeting with invitations or held is kept: cancel it (with a reason); queued invitations of a cancelled meeting do not go out.
- The audit log names the command and the fields, never names, texts or results.
- The module can be switched off under *Settings › Modules*; its data stays.

## Halls and inventory

The module *Halls and inventory* (Settings › Modules, off by default) keeps the club's halls, pitches and rooms with who uses them when, bookings of matches, events and external renters, coaches' requests, the inventory with lending, and the keys with their holders. The **board** and the new role **Halls and equipment** (a hall or equipment manager) do all of it; that role sees members' names only to lend items and hand out keys.

### Facilities and their parts

*Halls › Facilities › New facility*: name, kind (hall, pitch, room, lane), owner (the club's own or municipal), capacity, address and the **opening hours** per weekday (or *Always open*; type 00:00 as the end for midnight, **+** adds a second opening time after a lunch break). *Add a part* divides a facility, e.g. a hall into *Third A*, *Third B* and *Third C*. A part may **span** other parts (*Thirds A+B*): it then overlaps them. Two bookings are in each other's way when their facilities share a part: the whole hall and any third, two thirds and the third they span; two different thirds are not. Parts follow the hall's opening hours and closures. A facility that has bookings is not deleted: untick *In use* instead. It then takes no new bookings and its calendar link rests; what is booked stays and can still be changed or cancelled. A part that another part spans cannot be moved to another facility.

### Closures and school holidays

*Closures* close a facility (with its parts) or every facility on some days (floor sealed, a municipal closure). **School holidays** are an editable list per federal state: add each holiday period with its state (BW, BY, BE … or any code). They close the facilities ticked *Closed in the school holidays* while the club's state under *Halls › Settings* is that one. Vereinsheim ships no holiday dates: type them from your state's ministry once a year.

### Trainings of the groups

The groups' weekly trainings come from the **attendance plan** (module *Attendance*), with cancelled sessions and breaks. Their facility is found by the place text of the plan (*School Street hall* finds the facility of that name, case and accents do not count; a part by its full name *School Street hall – Third A* or its own name if no other part has it). Under *Facilities › Trainings of the groups* each training can be **linked** to a facility or a part instead; the place text stays for the attendance lists. *Link those found by their place* links all at once, when the module is new.

### Occupancy

*Halls › Occupancy* shows a **week** (seven columns on a wide screen, the days one below the other on a phone) or a **month** (tap a day for its list) for one facility, with the parts and halls that share a part with it, or for all. Trainings, bookings, requests (dashed) and closures are shown; a **conflict** (⚠) is the same part at the same time, a closed day or a time outside the opening hours.

### Bookings

*Halls › Bookings › New booking*: facility, kind (match, event, rental, extra training), title, group, an external renter with a contact, the day (or several days), times, and **Repeats** every week or every other week until a last day (at most about two years; a single booking at most 31 days). Times are the club's clock: a booking at 18:00 stays at 18:00 when summer time begins or ends. A recurring booking leaves out closed days (holidays, closures) unless you untick it; *Check* lists the days it takes place and what is in its way. Saving is refused while something is in the way; tick *Save anyway* when a shared use is agreed. *Take out a day* frees a single day of a recurring booking (tap the day under *Days taken out* to take it back in). *Cancel booking* asks first and keeps it in the list as cancelled; that cannot be undone.

### Coaches' requests

In their coach link coaches see, under *Halls*, a facility's week (groups, bookings and closures; their own groups and requests marked) and **ask for a facility** for one of the groups they lead today: once or weekly, from today up to the settings' days ahead (default 180; the last day of a weekly request too), at most 20 open requests. *Check* shows what is in the way. The request waits under *Halls › Bookings › Coaches' requests* (and as a number on *Halls* in the menu); *Decide …* shows the conflicts, then *Approve* (refused while something is in the way unless *Save anyway*) or *Decline* with a reason the coach sees. Coaches can withdraw open requests. Untick *Coaches may ask for facilities through their link* in the settings to hide the part. With the module *Attendance* off, the board makes the coaches' links under *Halls › Coach links*.

### Calendars and the website

*Calendar link* under each facility makes a link to subscribe to in a calendar program (bookings and trainings with their titles, closures; 30 days back to a year ahead). It is shown once and stored only as a hash; a new link stops the old one, *Stop the calendar link* ends it. The link leads to the public address, so phones outside the club's network reach it; a change shows there after a few minutes, as soon as the calendar program asks again.

With the module *Website* on, tick *Show the occupancy on the website* for a facility: the website's calendar page then shows its week (and its parts') with **occupied** and **closed** only, never who uses it, plus a calendar feed of the same.

### Inventory and lending

*Halls › Inventory*: a **single item** with an inventory number (unique), or **stock** with a quantity (balls, bibs), with category, facility and location, department, value per piece, purchase date and condition. *Lend* gives pieces to a member of today (not archived; found by name) or a group, due back after the settings' lending days (14) unless you choose a day. *Take back* closes a lending: pieces missing (for a single item: *Not given back*) become a loss (stock gets fewer, a single item is lost), a damage is noted (a single item is then damaged). *Details* show the item's lendings and notes; add damage, loss, repair or notes there. Items **overdue** are listed on top; *Remind by e-mail* sends one e-mail per overdue lending to its member (module *Messages* with a mail server; groups and members without an address are reminded in person and do not count as reminded). An item entered by mistake is removed with *Edit › Delete item* (with its lendings and notes, only while nothing is lent); usually set it to *retired* instead, so its history stays. *Excel*, *CSV* and *PDF* (with the club's letterhead) make the inventory list in the background; the button then saves it once.

### Keys

*Halls › Keys*: each key with its number, the doors it opens, a facility and the usual **deposit** (information only; nothing is booked). A new key starts with the usual deposit of the settings. *Hand out* gives a key to a member of today, who **signs on the screen** (or types their name and confirms it); the deposit and whether it was paid are noted (an empty field: no deposit). *Take back* is signed again and notes whether the deposit went back. *Report lost* ends the issue and marks the key lost, also on the receipt (set it *in use* again if it turns up). *Edit › Delete key* removes a key nobody holds, with its history; usually set it to *retired* instead. *History* lists everyone who held a key with a **receipt as PDF** (terms and signatures). *List as PDF* or Excel shows who holds which key.

**Members who leave:** keys of members who have given notice, left, withdrawn or were archived are listed under *Keys to collect* (and counted on *Halls* in the menu); *Ask for them back by e-mail* writes to them (archived members get no e-mails: ask in person). A member who still holds a key **cannot be deleted for good**: take the key back or report it lost first.

### Good to know

- Deleting a member for good keeps their lendings and key records as "(deleted person)"; their signatures and notes go.
- The currency is the club's (*Fees › Settings*). When it changes, values and deposits keep their amount (20.00 stays 20.00, in yen it becomes 20).
- Every change is in the audit log with the names of the fields, never titles, renters, numbers or names.
- The module can be switched off under *Settings › Modules*; its data stays.

## Qualifications

The module *Qualifications* (Settings › Modules, off by default) keeps the licences, cards and courses of coaches and helpers with the day they run out, and the **extended police certificates** that work with children and young people needs (§ 72a SGB VIII). It reminds in time, shows a dashboard with traffic lights and checks when somebody becomes coach or helper of a group with minors. The **board**, the **membership role** and the new role **Child protection** keep qualifications; certificate notes are only for the **board** and **Child protection** (a small, fixed circle).

### Kinds of qualifications

*Qualifications › Kinds*: *Add the usual kinds* adds the coaching licences C, B and A of the DOSB (valid four, four and two years, 15 hours of further training per renewal), the youth leader card Juleica (three years), first aid and lifeguard (two years) and referee (unlimited), named in the language of the administration. Adjust them to your federations' rules (the years are the DOSB's maximum: basketball and badminton, for example, give the B licence three; some count to the end of a quarter, type that day by hand) or add your own: name, group, validity in years (empty: unlimited), hours of further training per renewal, and *Coaching licence* to show it with the coach payments. A kind somebody holds is switched off instead of deleted.

### A person's qualifications

*Qualifications › Overview* lists today's coaches and helpers and everybody with a qualification, each with a traffic light: **green** fine, **amber** from the days ahead (setting, 60) before the last valid day to that day, **red** from the day after, or a proof that is missing. Tap a person, or *Find a person* for somebody new.

- *Add a qualification*: kind, obtained on, number, issued by, hours of further training done, a note and a **scan** (photo or PDF; photos are made anew without their metadata, PDFs checked strictly and kept as they are; stored encrypted unless that is switched off, every download in the audit log). *Valid until* comes from the kind: obtained on 1 March 2024 for four years is valid until 29 February 2028 (the day before; the card's own day can be typed instead).
- *Renew*: a new entry from the day of the renewal. Renewed **in time** (on or before the last valid day), the new validity continues from the previous end, so nothing is lost (a coaching licence ends at most its years and 92 days after the renewal, the most the DOSB allows); **late**, it counts from the day of the renewal. The earlier one stays as history. Deleting a renewal makes the earlier one current again. *Earlier ones* lists the history, where entries can be changed or deleted too; the kind stays the same within a history, and its days stay in order.

### Extended police certificate

Whoever leads a group as coach or helper in which at least one participant is **under 18 today** needs the proof the settings ask for (coaches and helpers: the certificate by default; helpers can be set to a **self-declaration**). Somebody without a group, such as the youth officer, is set by hand under *What this person needs*.

The club notes **only** what § 72a (5) SGB VIII allows: that a certificate was seen, its **date of issue**, when and **by whom** it was seen, and whether it has **relevant entries**. Give the certificate back; Vereinsheim has no field for its content and no upload for it. A certificate must be at most **three months** old when shown, and counts for **five years** from its date of issue (both settings, as most agreements with the youth welfare office ask). The notes go by themselves **six months** after the person's last activity as coach or helper (setting, at most six; § 72a (5)); leaving the club ends the activity too, and at once by hand when somebody does not take up the activity. Notes seen after that (somebody comes back), and notes of somebody who never led a group, go the same time after the day they were seen. People set by hand under *What this person needs* keep their notes while they are in the club. The notes are deleted on time also while the module is switched off.

*Letter asking for a certificate (PDF)* makes the request the registration office needs (§ 30a (2) BZRG): the person, the activity with minors, the club's confirmation and, for a voluntary activity, the request to waive the fee. It is always in German, whatever language you or the person use, because a German authority reads it. The day of the last letter is shown.

### When somebody becomes coach or helper

When a member is made coach or helper of a group with minors without a valid proof, the member page warns and asks (*Save anyway*). With the setting *Refuse*, saving is refused until the proof is noted: note the certificate first, then add the group. Groups of adults and leads somebody has already are never refused. The warning says only that a proof is missing, nothing of the notes.

### Reminders

With the module *Messages* and a mail server, the daily job e-mails each person about their **own** qualification or certificate once when it becomes due (the days ahead) and once when it has expired; the administrators with this module get a **digest** (certificate lines only for the board and Child protection; a missing certificate only there). Each item is reminded once per stage and valid-until day; a renewal starts anew. People without a language of their own get the language of the settings.

### Coaches, coach payments, the rest

- In the **coach link**, *Qualifications* shows the coach their own qualifications and when their certificate is due again (read only; nothing of others, no notes; with relevant entries it only says that something is to be clarified with the board).
- With the **coach payments** on, valid coaching licences appear beside the person and their own rate, so a "licensed" rate can be checked.
- **Deleting a member** for good deletes their qualifications with the scans, the certificate notes and their reminders. Archived members are hidden here.
- Every change is in the audit log with the names of the fields, never numbers, notes or names. The module can be switched off under *Settings › Modules*; its data stays, except certificate notes past their time.

## Members' area

The module *Members' area* (Settings › Modules, off by default) lets members and parents sign in on the club's public site, at `/my`. They see their own data, their children's and the club's dates, also those only for members. The only thing they can enter is that somebody cannot come to a training; bank data, fees and notes do not appear. Every public page then links to the area at the bottom.

### Who sees what

- **Members** from an age you set (14 unless changed) see their own data.
- **Parents** see the data of their children **under 18**. Parents are the contact persons of the kind *Parent or guardian* on the child's member page, and the member who pays for the family. Whoever appears with the same name and the same e-mail address (or in the same family) with several children has one access for all of them. A parent who is a member has one access for themselves and the children when the e-mail address is the same in both places and they are at least 16 years older than the child; the name alone does not count, because father and son may share it. When a parent's name is put right or changes by marriage, the access stays as long as first name, e-mail address and child do.
- Of the child's other contact persons a parent sees only name and relation, not phone and e-mail: parents may live apart.
- A child without a birth date is not shown to parents: add the birth date.
- All of this is worked out anew each time: on the child's 18th birthday, when a contact person is taken out, or when a membership ends, the access ends by itself.

### Trainings, results, Sports Badge

More tabs appear by themselves when their module is on and there is something to show for a person. Each shows only that person, never others.

- **Training** (module *Attendance lists*): the trainings of the own groups in the next four weeks with cancellations and holidays, *Cannot come* until the training begins, the last four weeks with what the coach entered, and how often somebody was there this year and the last. The next training also stands on the start page. Notes on a session are never shown.
- **Training plan** (module *Training plan*): under *Training*, *Show plan* opens the plan of a training. Only plans a coach or the board opened, with *Participants may see this plan in the members' area* in the plan are there. They show the parts and exercises, never notes, ratings or feedback.
- **Competitions**: coming starts, personal bests, all results, and from two results in a discipline on a line that shows the progress. Entry fees and notes are never shown.
- **Sports Badge**: see the chapter *Sports Badge*.

### Ways to sign in

*Members' area › Settings* chooses the ways, at least one of the first two:

- **Personal link:** opens the area without a password, again and again, for the days you set (365). Good for people who do not want a password. Whoever has the link sees the data, so give it only to the person.
- **Password:** after the first sign-in people choose a sign-in name and a password themselves (*Access*). Without personal links an invitation carries a link that works once for this.
- **Sign-in link by e-mail:** with the module *Messages*, an e-mail account and the club's public address, the sign-in page also sends a link that works once, for one hour, to the address the club has. This is also the way back after forgetting the password. By default everybody whose address you have may ask for one; switch that off, and only people you invited or gave a link (or who already used the area) may ask. After 20 such e-mails to one address within a day there is only one more each hour. The page never says whether an address is known.

### Invitations, links, blocking

*Members' area › Access* lists everybody who may sign in, with the state of their access.

- *Invite everybody without access* sends each person an e-mail with their own link; *Invite* does it for one person. Links they already have keep working.
- *Make link* shows a link once, to print or send yourself. Links made before stop working, every device is signed out and a chosen password no longer works: this is what to do when a link got into the wrong hands.
- *Block* signs out every device and ends links and password; the person cannot ask for a new link either. *Allow again* lifts it; the person then needs a new link. A block stays when the member is archived and comes back.

Board and the role *Members* manage the area. Archiving or deleting a member ends their access; an account that has had nothing to show for 90 days is removed. After five wrong passwords from one connection the sign-in waits up to 15 minutes; the link by e-mail still works meanwhile.
