# Mail server

Vereinsheim sends e-mail (messages, sign-up and confirmation links, tests) through an SMTP server, the club's mailbox at its provider. It is set in the app, not in `.env`: *Messages › Settings › E-mail (SMTP)* with server, port, encryption (STARTTLS on 587 or TLS on 465), username, password, sender and a limit per minute. The password is stored encrypted with `VH_DATA_KEY`. See the chapter *Messages* in the [user guide](../guide/messages.md).

The server must be able to reach the mail server (outgoing port 587 or 465). A login without encryption is refused, unless the mail server runs on the same machine.

An optional mail server of its own, started with Vereinsheim, is being built; its setup will be described here.
