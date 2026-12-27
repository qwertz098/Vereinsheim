# Tests

How Vereinsheim is tested, how to run the tests, and which test covers each finding of the reviews. Kristian
(2026-12-21): "ergänze die tests immer entsprechend der entwicklung und den erkenntnissen aus den reviews" – every
review finding gets a regression test that fails without its fix, and a row in the table below.

## Running them

| What | Command | Time (2 cores) |
|---|---|---|
| Everything before a push | `./ci.sh` | about 2.5 min (more on a busy machine) |
| Backend tests | `cd backend && uv run pytest -q -n auto` (one worker per core) | about 1.5 min |
| One backend file or test | `uv run pytest tests/test_scenarios.py -k restart` | seconds |
| Slowest backend tests | `uv run pytest --durations=25` | |
| Frontend unit tests | `cd frontend && npm test` (vitest) | 2 s |
| Browser tests | `./ci.sh e2e` (builds the web app, then `npm run e2e`) | 20 s |

The browser tests use the Google Chrome installed on the machine, no browser download: `E2E_CHROME` names a
browser, else `/usr/bin/google-chrome` (Linux, GitHub's runners), else Playwright's `chrome` channel (Windows,
macOS). They start the server themselves (`frontend/e2e/global-setup.ts`: uvicorn on a free port, a throwaway data
folder, the built web app from `frontend/dist`).

`./ci.sh` also checks the desktop window (`desktop/src-tauri`, `cargo test` and `clippy`) where cargo and WebKitGTK are
installed; the server side of the desktop app is in `test_local.py`. On GitHub, `.github/workflows/image.yml` runs `./ci.sh` on every push to `main` before it builds the
image; nothing else runs by itself.

## How they are organised

**Backend** (`backend/tests`, pytest). `conftest.py` gives every test its own data folder, database and data key in
development mode; `client` is the app as Caddy's administration site would pass it, `admin` the first
administrator signed in with the CSRF header the web app sends. Under test, scrypt for passwords runs with a small
cost factor and the API routes are built once per process (they come from the registry, which never changes during
a run); both only make the suite faster.

- **Per module** (`test_members.py`, `test_feeruns.py`, `test_portal.py`, …): the behaviour of one area through the
  API, with the review findings of that area (sections "review of step …").
- **Pure rules without a database**: `test_fees.py` (periods, proration, families and the family cap, categories), `test_sepa_days.py`
  (TARGET days, SEPA texts), `test_iban.py`, phone numbers in `test_messages*.py`.
- **Scenarios** (`test_scenarios.py`): a club's life through the HTTP API as the web app calls it, set-up to
  restore, plus edge cases: 1 January, 29 February, 31 December, both daylight-saving days in Europe/Berlin, names
  in other scripts, very long and odd input, two sessions writing at once, a restart in the middle of sending,
  expired and wrong links, spreadsheet formulas from an import.
- **Properties of every command** (`test_registry.py`), generated from the registry, `roles.py` and `modules.py`, so a
  new command is covered without a test of its own: the rights matrix (each role, an account without roles and an
  API token call every command; refused exactly where `roles.py` says, before the input is read). The matrix
  checks that the server *enforces* `roles.py` on every route; whether `roles.py` itself grants what Kristian
  decided is checked apart, with hand-written expectations, in `test_decisions_about_roles_hold` (a wrong entry in
  `roles.py` would pass the matrix but fail there). Further: every
  administration route refuses the public site and other networks, every public route answers there, every
  change needs the CSRF header, no command answers 500 to empty or odd input, every list works on an empty
  database, every change is audited (or listed in `NOT_AUDITED` with its reason), the audit log holds no values,
  every error code has a text in every language, every module's commands stop at `modules.require` when it is
  off. A new tag or an unaudited change fails these tests until it is classified there on purpose.
- **Regression tests for findings that had none** (`test_review_gaps.py`).
- **The stacks as files** (`test_stacks.py`): the compose files and Caddy's configuration are read, no container is
  started; `./ci.sh image` starts the image alone.
- **Fakes instead of the outside world**: SMTP (`FakeSmtp` in `test_messages.py`), WhatsApp's Graph API, Stalwart's
  JMAP API (`FakeStalwart` in `test_mailserver.py`), Docs (`FakeDocs` in `test_docslink.py`, a small HTTP server in
  `frontend/e2e/docs.spec.ts`), a bare Git repository for backups. Nothing leaves the machine.

**Frontend** (`frontend/src/*.test.ts`, vitest): money, colours, the mark, the signature rules, input patterns.

**Browser** (`frontend/e2e`, Playwright): sign-in with a wrong and a right password, language switch, sign-out;
creating and changing a member at 390 px and on the desktop (with a slow server, so nothing reloads over typed
input); a draft fee run, and one that proposes capping a family fee; the public sign-up with a drawn signature (and a reload in the middle); a cancellation link
used once, confirmed in the page; the website's administration tabs and public pages; open items with a payment
recorded, a bank statement read and booked, and the member's account (desktop and 390 px); no sideways scrolling on
the main pages at 390 px. Every page fails its test on a console error, an uncaught exception, a browser dialog or a
Content-Security-Policy violation (`e2e/fixtures.ts`; 4xx answers of the API are not errors, the app shows them).
All tests run against one server, so each sets up what it needs and may run again (checked with
`npx playwright test --repeat-each 10`).

## Writing a test for a finding

1. Write the test first and see it fail on the code with the finding.
2. Name it after the behaviour, not the finding ("test_rejoin_only_after_the_leaving_day"); the docstring or the
   section says which review it comes from.
3. Add a row below. Findings that only the web app can show go into `frontend/e2e` (or a vitest).

## Findings and their tests

Files are in `backend/tests` unless they start with `frontend/`. "Not covered" names what is still open.

### Step 1 (sign-in, access, look)

| Finding | Test |
|---|---|
| Audit log with field names, never values; sign-ins and failures logged | `test_auth::test_audit_log_has_field_names_only`, `test_registry::test_audit_entries_hold_field_names_never_values`, `test_scenarios::test_club_life_from_setup_to_restore` (end) |
| First administrator through a first-run page | `test_auth::test_first_run_setup` |
| Forgotten password: `python -m app.cli set-password` | `test_review_gaps::test_set_password_from_the_command_line_ends_sessions_and_enables` |
| Administration without Caddy's header refused outside development | `test_auth::test_admin_needs_caddy_outside_development`, `test_registry::test_admin_routes_refuse_the_public_site` |
| Lock-out per login (5) apart from per address (30), counted before the check | `test_auth::test_throttle_per_login`, `test_others_behind_the_same_address_can_still_sign_in`, `test_success_does_not_count` |
| Passwords never trimmed, length limits | `test_auth::test_passwords_are_not_trimmed`, `test_long_login_refused` |
| At most 4 scrypt runs at once | `test_review_gaps::test_at_most_four_password_hashes_at_once` |
| A new own password ends the other sessions; own account only through "My account" | `test_auth::test_password_change_needs_current_and_ends_other_sessions`, `test_own_account_only_through_me` |
| Logo at its own cacheable address | `test_settings::test_logo_is_served_apart_and_cached` |
| Error texts only from the server, in the reader's language | `test_registry::test_every_error_code_has_a_text_in_every_language`, `test_errors_come_in_the_readers_language`, `test_basics::test_every_message_has_every_language` |
| API reference in the app, not FastAPI's page (CDN) | `test_basics::test_every_command_is_documented`, `test_registry::test_openapi_builds_and_names_every_route` |
| Link colour from the club colour, contrast-safe | `frontend/src/theme.test.ts`, `test_brand::test_contrast` |
| Cookie `__Host-`, Secure outside development | `test_review_gaps::test_session_cookie_outside_development_is_host_only_and_secure`, `test_auth::test_cookie_flags` |
| No access log (tokens in addresses) | `test_review_gaps::test_no_access_log_and_no_build_tools_in_the_image` |
| Read sessions cannot write | `test_basics::test_read_sessions_cannot_write` |

### Step 2 (members, families, structure)

| Finding | Test |
|---|---|
| Ids and member numbers never reused | `test_members::test_numbers_never_reused_and_mandate_safe`, `test_scenarios::test_two_sessions_writing_at_once` |
| Deleted members leave the contact persons | `test_members::test_deleted_contact_person_does_not_pass_to_a_newcomer`, `test_delete_member_clears_references` |
| Mandate reference default also when the IBAN comes later; unique regardless of case | `test_members::test_numbers_never_reused_and_mandate_safe` |
| Family payer freed when leaving the family | `test_members::test_family_payer_cleared_when_payer_moves` |
| Leaving ends department memberships; they lie inside the membership and do not overlap | `test_members::test_leaving_ends_departments_and_counts`, `test_department_overlap_and_bounds` |
| One definition of "current on a day" | `test_members::test_status_and_list_filters`, `test_cancellation::test_upcoming_member_withdraws` |
| List rows keep their ids | `test_members::test_list_items_keep_their_ids` |
| `null` clears a field everywhere | `test_members::test_null_clears_and_required_stays` |
| Search ignores accents and word order, also in contacts | `test_members::test_search_folds_umlauts_and_word_order`, `test_scenarios::test_names_in_other_scripts_are_found_and_transliterated` |
| Slim member search without contact and bank data | `test_members::test_search_folds_umlauts_and_word_order` |
| Status "joining later" | `test_members::test_country_lowercase_and_status_upcoming` |
| Key change with `rotate-key` | `test_feeruns::test_rotate_key_reencrypts_files`, `test_backup::test_restore_carries_backup_settings_and_rotate_key_reencrypts_them` |

### Step 3 (fees and SEPA)

| Finding | Test |
|---|---|
| Final runs are cancelled, never deleted; file and items stay | `test_feeruns::test_finalize_writes_valid_pain008` |
| Supplementary run per period | `test_feeruns::test_unfinished_period_and_supplementary_run` |
| Finalising only if nothing changed since the calculation | `test_feeruns::test_finalize_refuses_changed_data` |
| Collection day only on TARGET business days, two days ahead | `test_sepa_days::test_target_days` |
| The collection day the web app proposes is one the server takes, also around New Year and Easter (found by the browser tests on 2026-12-27) | `frontend/src/findings.test.ts` |
| End-to-end id, mandate reference, IBAN hint stored on the item | `test_feeruns::test_finalize_writes_valid_pain008` |
| Mandates unused for 36 months lapse; mandate date not in the future | `test_feeruns::test_unused_mandate_lapses_after_36_months`, `test_mandate_date_and_rates` |
| IBANs outside the EEA need address and BIC | `test_feeruns::test_problems_are_marked_per_payer`, `test_sepa_days::test_texts_and_countries` |
| Names in other scripts transliterated | `test_sepa_days::test_texts_and_countries`, `test_feeruns::test_problems_are_marked_per_payer`, `test_scenarios::test_club_life_from_setup_to_restore` |
| Remittance text with fixed placeholders only | `test_feeruns::test_purpose_template` |
| Leaving and rejoining a department, families: each month once | `test_fees::test_leaving_and_rejoining_a_department_pays_each_month_once`, `test_family_months_are_the_union_of_its_members` |
| Families without payer stay apart | `test_feeruns::test_problems_are_marked_per_payer`, `test_fees::test_family_without_payer_is_marked` |
| Duplicate rates refused | `test_feeruns::test_mandate_date_and_rates` |
| Categories can be changed | `test_review_gaps::test_fee_categories_can_be_changed` |
| `rotate-key` re-encrypts files | `test_feeruns::test_rotate_key_reencrypts_files` |
| File and database row written and deleted together | `test_review_gaps::test_file_and_row_are_written_and_deleted_together` |
| Dates in server texts by language | `test_scenarios::test_year_and_leap_day_boundaries`, `test_documents::test_pdf_in_the_signers_language` |
| Category by age on the period's first day, around 29 February | `test_fees::test_categories_by_age_and_by_hand`, `test_scenarios::test_fee_category_by_age_around_a_leap_day` |
| New rates start with the period by default | Not covered (default of the web form) |
| Open point 7 decided (2026-12-21, "Familienbeitrag zur deckelung vorschlagen"): family fee against the members' fees alone per scope, cap off/on, proration, joining mid-period, exempt members, categories, rounding, family of one, no person rate | `test_fees::test_family_cap_off_keeps_the_family_fee_and_tells_the_difference`, `test_family_cap_on_pays_the_individual_sum`, `test_family_cap_leaves_a_cheaper_family_fee`, `test_family_cap_per_scope`, `test_family_cap_with_proration_and_joining_mid_period`, `test_family_cap_leaves_exempt_members_out`, `test_family_of_one_and_free_members`, `test_family_cap_needs_a_person_rate_to_compare` |
| Draft shows dearer families; the setting caps them after computing again; finalizing needs the new computation; cheaper families keep their stored lines | `test_familycap::test_draft_shows_the_dearer_family_and_the_setting_caps_it`, `test_finalize_needs_the_draft_computed_again_after_the_cap`, `test_cheaper_family_fee_stores_nothing_extra` |
| Payment requests and pre-notifications say "capped" | `test_familycap::test_payment_request_says_capped` |
| Hint per family, banner with the button and its confirmation in the page, at 390 px | `frontend/e2e/app.spec.ts` ("a draft proposes capping a family fee …") |
| Family cap review 1: cap on, final, cap off: a supplementary run bills only what the individual sum grew by | `test_familycap::test_supplement_after_a_capped_run_bills_only_growth` |
| Family cap review 2: "over" decided before rounding (16.67 against 8.33 + 8.33) | `test_fees::test_family_cap_decides_before_rounding` |
| Family cap review 3: a debit changed by the cap (first capped run, other amount, no longer capped) is pre-notified, with "capped"; a second period with the same amount is not | `test_familycap::test_capped_debit_is_prenoticed_once` |
| Family cap review 4: families capped to nothing are counted on the run and settled for supplementary runs | `test_familycap::test_family_capped_to_nothing_is_counted_and_settled`, `test_fees::test_family_of_one_and_free_members` |
| Family cap review 5: `family_cap` in the setup file and both prompts | `test_setup::test_family_cap_from_the_setup_file`, `test_prompt_lists_every_field` |
| Family cap review 6: the draft says when it was computed with the other setting (cap off but capped, on but over) | `frontend/e2e/app.spec.ts` ("a draft proposes capping a family fee …") |
| Family cap review 7: leaving mid-period, department with proration, category by hand, family without payer, a second draft of another period, a long family name at 390 px | `test_fees::test_family_cap_with_a_member_leaving_mid_period`, `test_family_cap_in_a_department_with_proration`, `test_family_cap_with_a_category_by_hand`, `test_family_cap_without_payer`, `test_familycap::test_capped_debit_is_prenoticed_once`, `frontend/e2e/app.spec.ts` ("a draft proposes capping a family fee …") |
| Family cap review 8: exempt members are left out of the family fee (test named for it) | `test_fees::test_family_cap_leaves_exempt_members_out` |

### Step 3c (admission fees, automatic drafts, joining again)

| Finding | Test |
|---|---|
| 1: department admission once per membership | `test_review3c::test_earlier_stint_added_after_the_charge`, `test_row_sent_again_without_id_and_another_day`, `test_first_of_two_stints_deleted`, `test_new_membership_owes_the_department_again` |
| 2: gross, waiver and charged amount kept | `test_review3c::test_partial_waiver_keeps_gross_and_charged` |
| 3, 4: cash-only run without collection day; list shows cash and direct debit | `test_review3c::test_cash_only_run_needs_no_collection_date`, `test_mixed_run_shows_both_parts` |
| 5, 6: joining again only after the leaving day; undo refused once charged | `test_review3c::test_rejoin_only_after_the_leaving_day`, `test_rejoin_undo_refused_when_fees_of_it_were_charged`, `test_admission::test_rejoin_closes_departments_and_can_be_undone` |
| 7: audit target of a waiver | `test_review3c::test_waiver_audit_names_the_member` |
| 8: fixed number of queries per run | `test_review3c::test_run_computation_query_count` |
| 9: admission of a problem payer stays due | `test_review3c::test_admission_of_a_problem_payer_stays_due` |
| Nightly work wakes hourly and catches up | `test_autodraft::test_job_timing`, `test_scenarios::test_daylight_saving_days_in_berlin` |
| Notice counts only drafts of ended periods | `test_autodraft::test_notices_count_only_ended_periods` |
| 13: earlier memberships can be corrected | `test_review3c::test_correct_an_earlier_membership` |
| Cash at a family member: the payer decides | `test_admission::test_family_payer_in_cash_pays_the_admission` |
| 17: a department with charged admission fees stays | `test_review3c::test_department_with_charged_admission_cannot_be_deleted` |
| Confirmations in the page instead of browser dialogs | vitest `confirm.test.ts` "nowhere with the browser's dialog …" |
| "Later" on the notice | Not covered (web app) |

### Step 4 (portal, consents)

| Finding | Test |
|---|---|
| Consents from the sign-up dated on the sign-up day | `test_portal::test_consents_are_dated_on_the_sign_up_day` |
| Form takes only guardians and emergency contacts (two at most); a child needs a guardian | `test_portal::test_strangers_cannot_set_other_contact_fields`, `test_child_needs_a_guardian` |
| Board sees the versions answered and possible duplicates | `test_portal::test_board_sees_the_versions_answered`, `test_review_gaps::test_board_sees_possible_duplicates_of_a_sign_up` |
| Text versions and answer history readable; retiring; corrections keep answers; topic key from the title | `test_portal::test_editorial_correction_keeps_answers_and_retired_topics_are_not_asked` |
| A valid link always gets through, only failures count; IPv6 per /64; table bounded | `test_portal::test_valid_link_passes_a_full_guess_limit`, `test_review_gaps::test_link_guesses_count_per_ipv6_64_and_the_table_is_bounded`, `test_link_guess_limit_over_http_per_64` |
| A reload loses neither link nor input | `frontend/e2e/app.spec.ts` ("sign up through a personal link") |
| A repeated send counts as received | `test_portal::test_repeated_send_is_received` |
| Refused input named with its fields; errors in the reader's language | `test_auth::test_unknown_field_is_an_error`, `test_portal::test_required_text_message_in_the_readers_language` |
| Confirmation links only for today's members, no duplicates | `test_portal::test_confirmation_links_and_page` |
| Old sign-ups deleted after 90 days | `test_portal::test_old_sign_ups_are_deleted` |
| Expired, used, revoked links and links of another kind | `test_scenarios::test_expired_used_and_revoked_links`, `test_portal::test_revoke_and_module_off` |

### Step 4b (messages)

| Finding | Test |
|---|---|
| Control characters in names, subject, sender refused | `test_messages_review::test_control_characters_refused` |
| IDNA domains; non-ASCII before the @ only with SMTPUTF8; one bad recipient fails alone | `test_messages_review::test_one_bad_recipient_does_not_block_the_job`, `test_real_smtp_exchange` |
| Consent, address and opt-out read again before each send | `test_messages_review::test_consent_withdrawn_before_sending`, `test_by_hand_link_gone_after_withdrawal` |
| Errors that hit everyone stop the job | `test_messages::test_fatal_error_stops_and_cancel`, `test_messages_review::test_server_error_stops_the_job`, `test_template_text_too_long_blocks` |
| Error texts as codes only, never the foreign server's words | `test_messages_review::test_connection_errors_are_generic`, `test_whatsapp_token_validated_and_never_in_reasons` |
| Retention deletes texts and error texts | `test_messages::test_texts_cleared_after_retention` |
| Access token checked on save; never answered or logged | `test_messages_review::test_whatsapp_token_validated_and_never_in_reasons`, `test_messages::test_secrets_never_answered_or_logged` |
| Sign-in without encryption only to localhost; template language required | `test_messages_review::test_cleartext_login_refused_and_template_language` |
| Test send audited, at most 5 in 10 minutes | `test_messages_review::test_test_send_audited_and_limited` |
| Worker starts with the server, housekeeping at start | `test_messages_review::test_housekeeping_on_fresh_start` |
| Jobs take turns, shared throttle, stop at shutdown | `test_messages_review::test_jobs_take_turns_and_stop_on_shutdown` |
| Restart mid-sending: interrupted, continued by hand, "unsure" asked | `test_messages::test_interrupted_jobs_are_marked_on_start`, `test_messages_review::test_unsure_recipients_need_a_decision`, `test_scenarios::test_restart_mid_job_is_resumed_by_hand_and_sends_nobody_twice` |
| Channel per message, information vs. obligation, unsubscribe link | `test_messages_review::test_channel_choice`, `test_info_opt_out_and_unsubscribe_link` |
| Shared address named once | `test_messages_review::test_shared_address_named_once_with_member_footer` |
| Phone numbers (0 after the country code, digits of other scripts, lengths) | `test_messages_review::test_phone_table`, `test_messages::test_international`, `test_mobile` |

### Set-up file and member import

| Finding | Test |
|---|---|
| A rate (or `required`) with an invalid field is dropped whole | `test_setup::test_invalid_rate_field_drops_the_rate`, `test_invalid_values_reported_not_applied` |
| `per` with quarter/half year, `once` only for admission; optional `valid_from`, `topic` | `test_setup::test_rate_without_start_day`, `test_apply_and_again` |
| A file never clears a value | `test_setup::test_null_never_clears` |
| The prompt's example values refused or marked; web addresses http(s) only | `test_setup::test_examples_of_the_prompt`, `test_web_addresses_only` |
| Preview with guesses, questions, notes, logo address, club IBAN | `test_setup::test_preview_writes_nothing` |
| A second file replaces only its parts; publishing over a live text asks | `test_setup::test_memory_keeps_what_a_later_file_does_not_have`, `test_draft_over_a_live_text_is_said` |
| Contact persons with member number and birth year; namesakes as questions | `test_setup::test_contacts_ambiguous`, `test_contact_shows_which_member` |
| Prompt and guide agree; example valid; every field listed | `test_setup::test_guide_holds_the_prompt`, `test_example_in_prompt_is_a_valid_file`, `test_prompt_lists_every_field` |
| Import batch and line per member; a retried step makes nobody twice | `test_member_import::test_retry_of_a_batch_makes_nobody_twice` |
| Families only of this import, 2 to 30 members | `test_member_import::test_families_only_of_this_import`, `test_too_big_family_reported` |
| Numbers and mandate references checked in file and database | `test_member_import::test_numbers_and_references` |
| CSV variants (`sep=`, UTF-16, separator, one column, open quotes) | `test_member_import::test_csv_variants`, `test_open_quote_and_too_large_field` |
| Departments with comma; unknown ones counted | `test_member_import::test_departments_with_comma_and_unknown` |
| One duplicate rule for file and database | `test_member_import::test_duplicate_rule_same_for_file_and_database` |
| Limits (rows, XLSX size, shared strings, empty rows) | `test_member_import::test_xlsx_guards`, `test_xlsx_stops_after_many_empty_rows` |
| Formula-like values kept; every export defuses them | `test_scenarios::test_formulas_from_an_import_are_defused_in_every_export`, `test_backup::test_downloads_plain_encrypted_and_export` |

### Step 4c (signature, PDFs, cancellations)

| Finding | Test |
|---|---|
| Signer's name required; "for <child>"; place of signing | `test_documents::test_application_pdf_says_what_was_declared`, `test_signature_is_required` |
| The PDF holds the declarations, WhatsApp text, mandate details, proof with time | `test_documents::test_application_pdf_says_what_was_declared`, `test_mandate_mentions_return_fees_unless_switched_off` |
| PDF in the language of the sign-up | `test_documents::test_pdf_in_the_signers_language` |
| Scripts IBM Plex lacks transliterated with a note | `test_documents::test_other_scripts_are_transliterated` |
| Long words and labels wrap; last section and signature never split | `test_documents::test_long_words_and_labels_wrap`, `test_signature_stays_with_its_section` |
| Logo PNG/JPEG, else the square icon | `test_documents::test_logo_svg_uses_the_icon` |
| Signature rules (points, length, 5000 points, ratio), typed name marked | `test_documents::test_signature_rules`, `test_typed_signature_is_printed_as_such`, `test_signature_box_follows_the_ratio`, `frontend/src/signature.test.ts` |
| Account holder signs too | `test_documents::test_account_holder_signs_too` |
| WhatsApp consent only for the signer, only with a phone, only with messages | `test_documents::test_whatsapp_only_for_the_signer_and_only_with_a_phone`, `test_whatsapp_box_only_with_messages` |
| Notice not in the future; earlier last day only confirmed | `test_cancellation::test_future_notice_and_early_last_day` |
| Open cancellation links end with each cancellation; show and revoke | `test_cancellation::test_link_after_club_cancellation_and_revoking` |
| A repeated send gets the same answer | `test_cancellation::test_repeated_send_gets_the_same_answer` |
| Taking a cancellation back marks the document | `test_cancellation::test_taking_a_cancellation_back` |
| Withdrawal before the start: never a member, owes nothing | `test_cancellation::test_upcoming_member_withdraws`, `test_withdrawn_member_pays_nothing`, `test_scenarios::test_club_life_from_setup_to_restore` |
| One way to the leaving day | `test_feeruns::test_leaving_date` |
| Audit of sign-up and cancellation with target; download as member/document | `test_documents::test_document_download_audit_target` |
| Cancellation link in the browser, used once | `frontend/e2e/app.spec.ts` ("cancel through a personal link") |

### Mail module

| Finding | Test |
|---|---|
| Reload after changes; a failed reload is a failed sync | `test_mailserver::test_sync_creates_everything_reloads_and_is_idempotent`, `test_direct_delivery_removes_relay_after_the_strategy` |
| Lists with allowed senders only when the check works (fail closed) | `test_mailserver::test_lists_are_not_set_up_without_a_working_sender_check` |
| Own API account instead of the recovery administrator (24+ characters) | `test_mailserver::test_own_api_account_replaces_the_recovery_admin`, `test_short_recovery_password_is_refused` |
| API address only from the environment | `test_mailserver::test_api_address_cannot_be_changed_in_the_app` |
| Mail container never reaches the administration | `test_mailserver::test_mail_network_never_reaches_the_administration` |
| Back-off after failures, same errors as one line | `test_mailserver::test_repeated_failures_are_collapsed_and_back_off` |
| Only today's members, bad addresses warned | `test_mailserver::test_former_members_and_bad_addresses_are_left_out` |
| Opt-out respected by information lists | `test_mailserver::test_opt_out_is_respected_by_information_lists` |
| Locking at once; left members' mailboxes locked | `test_mailserver::test_mailbox_create_lock_password_delete`, `test_left_member_mailbox_is_locked` |
| Domain and server name from `.env` read-only; name differs from `VH_SITE` | `test_mailserver::test_domain_from_env_is_read_only_and_host_differs_from_site` |
| postmaster@ and abuse@ | `test_mailserver::test_sync_creates_everything_reloads_and_is_idempotent` |
| Adopting and deleting orphaned mailboxes; sync never deletes a mailbox | `test_mailserver::test_mailbox_create_adopts_and_orphans_can_be_removed`, `test_sync_never_deletes_a_mailbox` |
| Password link (7 days, once) | `test_mailserver::test_password_link` |
| Secrets never answered or logged | `test_mailserver::test_secrets_are_never_returned_or_logged` |
| Module off: everything refuses, data stays | `test_mailserver::test_module_off_by_default`, `test_scenarios::test_mail_module_off_and_on_with_a_fake_mail_server`, `test_registry::test_module_commands_refuse_when_switched_off` |

### Roles and backups

| Finding | Test |
|---|---|
| Every command has a right; rights checked before the input | `test_roles::test_every_command_has_a_known_right`, `test_registry::test_role_matrix_for_every_command` |
| Treasurer: bank data and fees, rest read-only; messages role sees no bank data | `test_roles::test_treasurer_reads_members_but_cannot_change_them`, `test_messages_role_sees_no_bank_data`, `test_registry::test_decisions_about_roles_hold` |
| Board does not include backups | `test_backup::test_only_the_backup_role`, `test_registry::test_decisions_about_roles_hold` |
| Tokens never more than their owner | `test_roles::test_tokens_carry_roles_never_more_than_the_owner` |
| The last board member keeps the role; the board may change its own roles | `test_roles::test_last_board_role_stays` |
| Downloads as a background job in `<data>/.tmp`, fetched once | `test_backup::test_download_builds_without_holding_the_write_lock`, `test_downloads_plain_encrypted_and_export` |
| Unencrypted downloads need "understood" on the server too | `test_backup::test_downloads_plain_encrypted_and_export` |
| Every stored file is encrypted, pictures of the website too | `test_docexport::test_every_file_is_encrypted_pictures_too` |
| All documents out readable: names, doubles, unreadable ones named, deleted meanwhile, no room, only the backup role, command line | `test_docexport`, `e2e/documents.spec.ts` |
| The day in a document's name and in the list is the club's, also shortly after midnight (found by a run at that hour) | `test_docexport::test_the_day_is_the_clubs_not_the_servers` |
| Files stored open before are encrypted by the background run | `test_docexport::test_files_that_lie_open_are_encrypted_later` |
| Encryption of the files switched off and on: files turned over both ways, downloads stay encrypted, restore keeps this server's choice, not in the desktop app, privacy notice follows; stopped half-way no copy stays, a backup gets its turn, full disk, busy database, files read while they move, a worker that is stopping | `test_fileencryption`, `e2e/documents.spec.ts` |
| A photo's note wraps on a phone | `e2e/layout.spec.ts` with the photos of `e2e/documents.spec.ts` before it |
| The shared folder is swept only where readable documents lie | `test_shared::test_what_is_never_readable_there_is_not_swept` |
| The guide's script reads documents without Vereinsheim | `test_docexport::test_the_guides_script_reads_the_documents_without_vereinsheim` |
| Restore and test in the app only for encrypted files | `test_backup::test_unencrypted_files_are_restored_by_the_command_line_only` |
| Manifest at most 1 MB; scrypt parameters bounded | `test_backup::test_scrypt_parameters_from_a_file_are_bounded`, `test_wrong_key_cut_off_and_tampered_files_are_refused` |
| Restore keeps backup settings, newer audit entries and the own sign-in; puts files back on failure | `test_backup::test_restore_replaces_data_and_keeps_the_state_before`, `test_restore_failing_half_way_puts_the_files_back` |
| Every backup, failed too, in the state; a night only done after a passed test | `test_backup::test_failures_are_recorded_and_retention_waits_for_a_passed_test`, `test_nightly_failure_is_retried_later` |
| Warning without a good backup for two days | `test_backup::test_overdue_banner_for_every_admin` |
| Manual backups kept 30 days; copied and marked ones never pruned | `test_review_gaps::test_prune_keeps_manual_backups_30_days_and_never_touches_copied_ones`, `test_backup::test_retention_keeps_14_daily_and_12_monthly` |
| A missing `VH_BACKUP_DIR` is never made | `test_backup::test_missing_backup_folder_is_not_created` |
| Repository: foreign head, shrinking, passwords in addresses | `test_backup::test_repo_guards_foreign_head_shrinking_and_passwords` |
| Nightly backup on the daylight-saving days | `test_scenarios::test_daylight_saving_days_in_berlin` |
| Unpacking only up to the free space; SSH keep-alive, HTTPS time limit, 3 h per push; host key fingerprint | Not covered (needs a full disk or a slow remote) |

### Public demo

| Finding | Test |
|---|---|
| Every visitor is the demo board with fixed full rights; accounts, cookies and tokens do not count | `test_demo::test_the_demo_board_keeps_every_right_whatever_its_row_says`, `test_the_demo_board_has_every_role_and_the_mail_addresses` |
| Sign-in, first run, accounts, roles, tokens, own name and password, club name and logo, new links refused | `test_demo::test_visitors_cannot_touch_accounts_or_sign_in` |
| Only the demo's invented IBANs, `example.org`, reserved phone ranges | `test_demo::test_the_demo_domain_is_no_place_for_real_data`, `test_the_seed_data_is_clearly_invented` |
| Reset is a public command, at most every five minutes for everyone | `test_demo::test_visitors_reset_publicly_at_most_every_five_minutes`, `test_registry::test_public_routes_answer_on_the_public_site` |
| Backups switched off in the demo | `test_demo::test_backups_stay_closed_in_the_demo` |
| Data folder limit; 60 changes a minute per address; bodies counted as they arrive | `test_demo::test_a_full_demo_takes_no_more_changes_but_can_be_reset`, `test_writes_are_throttled_per_address`, `test_bodies_are_counted_as_they_arrive` |
| Reset replaces everything, keeps the backup lock, refused while a job runs, never touches the live database while building, atomic swap | `test_demo::test_reset_replaces_everything_and_clears_leftovers`, `test_no_reset_while_a_job_runs`, `test_building_never_touches_the_live_database`, `test_swap_is_atomic_for_an_open_reader` |
| A seeded sample is no demo; the demo refuses a real database; reset refused outside demo mode | `test_demo::test_a_sample_club_is_no_demo`, `test_demo_refuses_a_real_database`, `test_reset_is_refused_outside_demo_mode` |
| Nothing leaves the server (datagrams, name lookups, programs) | `test_demo::test_nothing_leaves_the_server` |
| Own compose settings and internal network; HSTS only for a real domain, `noindex` | `test_demo::test_the_demo_stack_keeps_to_its_own_settings_and_network`, `test_caddy_of_the_demo_sends_hsts_only_for_a_real_domain_and_noindex` |
| Administration networks open to all only in the demo | `test_demo::test_admin_nets_open_to_all_only_for_the_demo`, `test_without_demo_the_administration_needs_a_sign_in` |
| The seed is valid, deterministic and works on any day | `test_demo::test_seed_fills_an_empty_database_with_valid_data`, `test_seed_is_deterministic`, `test_seed_works_on_any_day` |

### Exports and statistics

| Finding | Test |
|---|---|
| XLSX: every text a string cell, no apostrophe; control characters left out, refused on input and import | `test_exports::test_export_xlsx_with_dates_and_formula_text`, `test_control_characters`, `test_import_refuses_control_characters` |
| CSV: apostrophe before `= + - @`, tab, line break, full-width forms, phone numbers with `+` | `test_exports::test_defuse`, `test_export_csv_defuses_and_is_fetched_once`, `test_scenarios::test_formulas_from_an_import_are_defused_in_every_export` (also the backup's readable export) |
| Windows-1252 and tab as separator | `test_exports::test_export_windows_1252_and_tab` |
| File fetched once by who asked; own unfetched exports of the last hour listed | `test_exports::test_rights`, `test_search_text_not_kept_and_mine` |
| Export files never in a backup | `test_exports::test_export_files_not_in_backups` |
| Search text not kept | `test_exports::test_search_text_not_kept_and_mine` |
| Rights: lists for board, treasurer, membership; bank columns and full IBAN only board and treasurer; consent filter only with `members` | `test_exports::test_rights`, `test_iban_masked_unless_ticked_and_allowed`, `test_consent_filter_needs_member_right`, `test_registry::test_export_column_rights_for_every_role`, `test_registry::test_role_matrix_for_every_command`, `test_registry::test_decisions_about_roles_hold` |
| Preset names unique, also against the shipped ones | `test_exports::test_preset_names_unique` |
| One day per file: status, departments, groups, age, category on that day | `test_exports::test_one_day_per_file`, `test_group_history_and_counts_by_day` |
| Import filter of the list; order as the member list | `test_exports::test_import_batch_filter`, `test_export_order_is_the_member_lists` |
| Sheet titles (no apostrophe, not "History", unique, 31 characters) | `test_exports::test_sheet_titles` |
| Statistics before the first joining; withdrawn never counted; historic counts | `test_exports::test_statistics_before_first_joining`, `test_statistics_withdrawn_never_counts`, `test_statistics_historic` |
| Old files expire, also an expired export until housekeeping | `test_exports::test_old_files_expire`, `test_expired_export_stays_until_housekeeping` |
| Module off | `test_exports::test_module_off`, `test_registry::test_module_commands_refuse_when_switched_off` |

### Website (two reviews)

| Finding | Test |
|---|---|
| Pictures made anew by the server: size and pixel limits, no metadata, preview from the large picture, HEIC refused; 16-bit, colour profiles to sRGB, 25 megapixels | `test_homepage::test_pictures_are_made_anew`, `test_pictures_16_bit_and_colour_profiles`, `test_pictures_pixel_limit_and_colour_profile` |
| Consent topics chosen by the editors, nobody agreed while none is chosen; chosen only with the right `members` | `test_homepage::test_photo_consent_and_use`, `test_homepage_role_cannot_choose_consents` |
| Photos public only when published content shows them and everybody tagged agreed; verdicts follow tag changes at once | `test_homepage::test_photo_consent_and_use`, `test_only_published_content_is_public`, `test_verdicts_follow_tag_changes_at_once` |
| Group tag means today's members; leavers of the group left out; a deleted member blocks until removed | `test_homepage::test_group_tag_means_todays_members`, `test_group_tag_leaves_out_who_left_the_group`, `test_deleted_member_blocks_until_removed` |
| Markdown safe (no raw HTML, own links and photos only), with tables | `test_homepage::test_markdown_is_safe`, `test_markdown_pictures_tables` |
| Coach posts locked while reviewed; decisions name the state (`updated_at`, else 409); status audited with kind and id | `test_homepage::test_status_audit_names_kind_and_id`, `test_coach_link_only_own_department` |
| Coach links of leavers or without a coach role are invalid; club-wide only with a coach role; only own department | `test_homepage::test_ended_coach_role_makes_the_link_invalid`, `test_club_wide_needs_a_coach_role`, `test_coach_link_only_own_department` |
| Limits per link (open posts, photos per post, bytes per day, attachments counted); coaches see only their own photos; unknown tags can be dropped | `test_homepage::test_photo_quota_per_post`, `test_coach_attachments_count_towards_the_allowance`, `test_coach_shows_only_own_photos_and_counts_bytes`, `test_coach_can_drop_unknown_tags` |
| Caddy takes large bodies only for uploads | `test_homepage::test_caddy_takes_large_bodies_only_for_uploads` |
| Deleting an event deletes its attachment; event contacts | `test_homepage::test_event_contact_attachment_and_delete` |
| Own CSS scoped and checked (no nesting, `@scope`, `image()`, `//`) | `test_homepage::test_own_css_is_scoped_and_checked` |
| Addresses from the page structure; two levels, page blogs; group pages stay on two levels | `test_homepage::test_addresses_come_from_the_structure`, `test_two_levels_and_page_blogs`, `test_group_page_stays_on_two_levels` |
| Renaming, moving, deleting keep every old address below (301); redirects only for what was published; a draft on an old address keeps the redirect | `test_homepage::test_rename_and_move_keep_old_addresses`, `test_renamed_parent_taken_over_keeps_child_redirects`, `test_deleting_a_page_keeps_its_posts_addresses`, `test_draft_on_old_address_keeps_the_redirect`, `test_page_head_redirect_and_not_found` |
| A post's page fixed at its first save; a draft department page keeps its posts online | `test_homepage::test_draft_department_page_keeps_posts_online` |
| One check "address free" for all slugs, also automatic ones; reserved names | `test_homepage::test_automatic_slugs_avoid_every_collision`, `test_addresses_come_from_the_structure` |
| Short links, calendar feed and single events | `test_homepage::test_short_links`, `test_ics_feed`, `test_calendar_text_helpers` |
| Photo list in pages | `test_homepage::test_photo_list_pages` |
| Module off: public website 404 (nothing tells strangers its state), administration and coach links 409 | `test_homepage::test_module_off_refuses`, `test_registry::test_module_commands_refuse_when_switched_off`, `test_registry::test_public_routes_answer_on_the_public_site` |
| Role "Homepage": board and that role; member names only through the module's own search | `test_registry::test_decisions_about_roles_hold`, `test_registry::test_role_matrix_for_every_command` |
| Coach link reads audited (who looked at people and photos), previews store nothing | `test_registry::test_every_change_is_audited` |
| Administration tabs and public pages at 390 px without errors | `frontend/e2e/app.spec.ts` ("the website") |
| Answers of the public site cached one minute (ETag), photo releases cached in memory | Not covered |

### Archive (and its review)

| Finding | Test |
|---|---|
| Only former members are archived (left before today, or withdrawn); refused on the leaving day | `test_archive::test_only_former_members_are_archived`, `test_archive_on_the_leaving_day_is_refused_and_the_day_after_allowed`, `test_withdrawn_member_can_be_archived` |
| Archived members hidden from lists, counts, searches, families, messages, contact persons, exports and the website; data kept | `test_archive::test_hidden_from_lists_counts_and_searches`, `test_hidden_from_families_but_kept_in_them`, `test_hidden_from_messages`, `test_message_audiences_leave_archived_out`, `test_hidden_as_contact_person`, `test_hidden_from_exports_unless_chosen`, `test_hidden_on_the_website` |
| Statistics and federation report count archived members on earlier days | `test_archive::test_statistics_and_report_count_archived_members_on_earlier_days` |
| Unarchive, and joining again unarchives with the same number | `test_archive::test_unarchive_brings_the_member_back`, `test_rejoin_of_an_archived_member_unarchives_with_the_same_number` |
| "Always archive" turns delete into archive; the board still deletes a current member entered by mistake | `test_archive::test_always_archive_turns_delete_into_archive` |
| Deleting for good: board only, typed name (case, accents, spaces, ß as ss) | `test_archive::test_delete_needs_the_typed_name_and_the_board`, `test_purge_only_archived_board_only_with_name`, `frontend/src/names.test.ts` |
| Every forget hook on final deletion; all or nothing | `test_archive::test_final_deletion_runs_every_hook`, `test_a_failing_hook_keeps_member_and_files` |
| Retention from the end of the calendar year (or the later final fee run), boundary day, setting marks and unmarks, never deletes | `test_archive::test_retention_boundary_day`, `test_retention_counts_from_a_later_fee_run`, `test_retention_setting_marks_and_unmarks`, `test_daily_job_marks`, `test_finalising_a_run_updates_the_marks`, `test_one_job_failing_does_not_stop_the_other` |
| Fee runs of deleted members anonymised after the run's own retention (lines, payer, SEPA file still valid) | `test_archive::test_fee_runs_are_anonymised_after_their_retention` |
| Rights: board and membership archive, only the board deletes and sets the settings | `test_archive::test_rights_matrix`, `test_registry::test_decisions_about_roles_hold` |
| Review 1: every change of an archived member refused by one guard (cancel, withdraw, links, consents, fees, waiver, rejoin undo, mailbox, edit) | `test_archive::test_every_change_of_an_archived_member_is_refused`, `test_archived_member_gets_no_mailbox` |
| Review 1: archived members are charged for the period they left in, not later | `test_archive::test_archived_member_is_still_charged_for_the_period_they_left_in` |
| Review 2/6: the archived page is read only; treasurer reads, messages role does not | `test_archive::test_archived_page_reading_rights`, `test_archived_member_cannot_be_changed` |
| Review 4/5: no deletion while fees are open, in a draft, or as a family's payer; no archiving of a payer; a missing payer stops finalising | `test_archive::test_delete_refused_while_fees_are_open_or_in_a_draft`, `test_family_payer_is_neither_archived_nor_deleted`, `test_admission::test_member_deleted_while_draft_waits` |
| Review 7: the message log forgets by stored id, also an old name; a message to the person alone loses its text | `test_archive::test_message_log_forgets_by_id_also_an_old_name` |
| Review 11/12: archive list with mailbox and one department query; duplicates of archived members marked | `test_archive::test_archive_list_shows_the_mailbox_and_one_query_for_departments`, `test_duplicates_of_archived_members_are_marked` |
| Review 8: header one row (since 2026-12-22 on every width); archive page on the phone | `frontend/e2e/app.spec.ts` ("no sideways scrolling …", archive page) |

### Attendance lists (step 5)

What the step's task asked for, each with its test; the review's findings follow below.

| Requirement | Test |
|---|---|
| Plan rules: weekdays, end date, breaks per group or all, wall-clock times over summer time, sessions past midnight | `test_attendance::test_plan_days_breaks_and_lengths`, `test_summer_time_keeps_the_clock`, `test_breaks_cancel_planned_sessions` |
| A session's list is the group of that day (first day in, day after leaving out, left the club), entered people stay | `test_attendance::test_list_follows_group_membership_of_the_day` |
| Board corrects any day, times and notes; month table; ad-hoc sessions; no attendance ahead | `test_attendance::test_board_corrects_any_day_and_month_table`, `test_list_follows_group_membership_of_the_day` |
| Export defused (CSV apostrophe, XLSX text cells) | `test_attendance::test_export_is_defused` |
| Coach link: own groups only, today and `back_days` back, names only, no times changed, own sessions per setting | `test_attendance::test_coach_link_window_and_own_groups` |
| Ended coach role, left club, blocked or renewed link: invalid; hashes only | `test_attendance::test_link_ends_with_the_role_and_is_blocked_and_renewed` |
| PIN asked, 5 wrong then 429 (also for the right one), stored salted (lock after 20: review below) | `test_attendance::test_pin_and_its_throttle` |
| Offline queue: sent twice without doubles; a phone's key reused for another day refused; one item per session | `test_attendance::test_offline_queue_sends_twice_without_doubles`, `frontend/src/coachQueue.test.ts` |
| Address book by consent (also guardians), vCard escaped, topic unset: names only | `test_attendance::test_address_book_follows_consent`, `test_vcard_escapes` |
| Messages to own groups only, opt-out and WhatsApp consent respected, no addresses, limit per day, module off | `test_attendance::test_coach_messages_reach_own_groups_by_consent` |
| Hours per month and attendance rates | `test_attendance::test_statistics_hours_and_rates` |
| Deleting a member keeps attendance nameless; a group with attendance is not deleted | `test_attendance::test_deleting_keeps_attendance_without_the_name` |
| Module off; the coach link then opens only the website part; rights of roles (links only with the right `attendance`: review below) | `test_attendance::test_module_off`, `test_rights`, `test_registry` (tags `attendance`, `coaches`) |
| Coach page installable (manifest only on /coach) | `test_attendance::test_coach_page_installs_as_an_app` |
| Coach page at 390 px: enter, contacts, message, statistics; the token leaves the address and stays on the device | `frontend/e2e/app.spec.ts` ("the coach's link on the phone") |

### Missing consents in the coach's list

| What | Test |
|---|---|
| Marked until answered; recorded with way, coach, time; "no" counts as an answer; no answer replaced; the address book's topic left out | `test_attendance_consent::test_coach_asks_in_person_and_the_answer_is_kept` |
| A minor needs the guardian's name; a required text is never entered as "no" | `test_attendance_consent::test_minor_and_required_text` |
| Helpers, other groups, people no longer in the group, the setting off, a new version meanwhile | `test_attendance_consent::test_who_may_ask`, `test_new_version_meanwhile` |
| On the phone: tag, texts, saving; ticks not saved yet stay | `frontend/e2e/app.spec.ts` ("a missing consent in the coach's list") |

### Attendance lists: review (Fable)

| Finding | Test |
|---|---|
| 1: the phone's queue drops an entry only on 400/403/404/409; keeps it and stops on 0, 401, 423, 429, 5xx | `frontend/src/coachQueue.test.ts` ("drops an item …", "keeps everything and stops …"), `frontend/e2e/app.spec.ts` ("the coach's page without network") |
| 2: a link from the address is stored only after the server took it; a different working link is replaced only when asked; 404 keeps the stored link; only "Remove from this device" removes it | `frontend/src/coachLink.test.ts`, `frontend/e2e/app.spec.ts` ("the coach's link stays on the device") |
| 3: making, renewing, locking links and PINs need the right `attendance`, also with the module off; editors keep choosing departments | `test_attendance::test_rights`, `test_registry::test_decisions_about_roles_hold` |
| 4: wrong PINs counted on the link before comparing (40 parallel guesses: 20 compared), locked after 20 (423, shown in the list), forgiven by a right or new PIN | `test_attendance::test_review_4_wrong_pins_lock_the_link_counted_before_comparing` |
| 4: audited reads hold no write lock (a writer gets it during the read); 80 parallel coach reads with a PIN, all audited | `test_attendance::test_review_4_parallel_audited_reads_with_a_pin_do_not_lock_the_database` |
| 5: message limit rolling 24 hours per coach, not per link (patched clock) | `test_attendance::test_review_5_message_limit_is_24_hours_per_coach` |
| 6: coaches send information only, club duty and helpers only by settings | `test_attendance::test_review_6_coaches_send_information_helpers_only_when_allowed` |
| 7: WhatsApp by hand only with the coach_contact consent; others not reached, row skipped | `test_attendance::test_review_7_whatsapp_by_hand_only_with_coach_contact_consent` |
| 8, 9: equal start and end refused; coach sessions capped per group and day and marked; `client_key` required | `test_attendance::test_review_8_9_added_sessions_need_a_key_are_capped_and_marked` |
| 10: the service worker answers only for /coach and drops assets of earlier pages; removed with the link | `frontend/src/coachSw.test.ts`, `frontend/src/coachLink.test.ts` ("removes everything only on Remove from this device") |
| 11: started offline: waiting entries and retry; start again on visibilitychange, after midnight and on hashchange | `frontend/e2e/app.spec.ts` ("the coach's page without network", "… after midnight", "the coach's link stays on the device") |
| 12: cancelling up to a week ahead, no undoing a board cancellation or break, cancelling keeps entries, a session past midnight with no days back | `test_attendance::test_review_12_cancelling_ahead_board_cancellations_and_past_entries`, `test_review_12_session_past_midnight_with_no_days_back` |
| 13: coach statistics only today's list, only since the coach's start | `test_attendance::test_review_13_coach_statistics_today_roster_since_the_coachs_start` |
| 14: address book only guardians and emergency contacts | `test_attendance::test_review_14_address_book_guardians_and_emergency_only` |
| 15: breaks are not cancellations; deleted coaches keep their hours as "(deleted person)" | `test_attendance::test_review_15_breaks_are_not_cancellations_and_deleted_coaches_keep_hours` |
| Archive: forget hook through `archive.on_forget`, delete with the typed name, purge from the archive; archiving closes the coach link and website departments; no entries for archived members; coach statistics without them | `test_attendance::test_deleting_keeps_attendance_without_the_name`, `test_archive_closes_the_coach_link_and_guards_attendance` |

### Documentation site

| Finding | Test |
|---|---|
| Help only where the administration answers, any spelling of the path; missing pages lead to the start | `test_basics::test_help_pages` |
| Build breaks on mismatched languages, chapters, duplicate settings, foreign servers in pages | `./ci.sh` (`scripts/build_docs.py`, `mkdocs build --strict`) |

### Petty cash

The module's own tests are in `test_pettycash.py`; rights, module switch, CSRF, audit and "no 500" come from `test_registry.py` for every command (`MODULE_OF_TAG`, `test_decisions_about_roles_hold`). Browser: `frontend/e2e/app.spec.ts` ("petty cash: …", phone and desktop) and the four pages in the sideways-scrolling test.

| Rule | Test |
|---|---|
| Running balance in book order (day, then number), entries dated back | `test_pettycash::test_running_balance_in_book_order_and_never_below_zero` |
| No negative balance, also on an earlier day by an entry dated back; per box allowed; not forbidden again while below zero | same |
| No day in the future, before opening, before the last count; empty or multi-line texts refused | `test_days_of_entries`, `test_cash_count_books_its_difference_and_fixes_the_book` |
| Entries never deleted, booked values never changed (also in the database: triggers) | `test_entries_are_never_deleted_and_what_they_booked_never_changes` |
| Lock days fix text, category, receipt (boundary to the second); a missing receipt can come later, not be replaced | `test_lock_days_fix_text_category_and_receipt_but_a_missing_receipt_can_come_later` |
| Reversal: amount back, once only, never of a reversal, not before the entry, not below zero; nets out per category | `test_reversal_corrects_and_is_final` |
| Cash count: difference both ways and none, fixes the book, counted entries still reversible | `test_cash_count_books_its_difference_and_fixes_the_book` |
| Transfers balanced over all boxes, reversed in both, same box refused; bank entries without category | `test_transfers_are_balanced_and_reversed_in_both_boxes` |
| Keepers see and book only their boxes (others 404), manage nothing; treasurer sees all | `test_keepers_see_and_book_only_their_own_boxes`, `frontend/e2e` ("a keeper sees only their own box") |
| Receipts: photos made anew without Exif, PDFs kept, cut-off PDF/other files/SVG/too large refused, stored encrypted, replaced file removed | `test_receipts_photos_made_anew_pdfs_checked_and_stored_encrypted` |
| Year boundary (31 Dec/1 Jan), month and year reports, CSV/XLSX defused, PDF lines, ZIP with index, reversed expenses need no receipt | `test_year_boundary_reports_exports_pdf_and_zip` |
| Boxes: unique names, opening fixed once booked, close only empty, delete only without a book, default categories; categories fit the direction, switched off not deleted | `test_boxes_with_keepers_default_categories_and_closing`, `test_categories_fit_the_direction_and_are_switched_off_not_deleted` |
| Audit without amounts, texts or names | `test_audit_without_values` |
| Every text in every language | `test_every_text_has_every_language` |
| Demo: two boxes, a month, transfer balanced, receipts, count | `test_demo_has_two_boxes_with_a_month_of_entries` |
| A member deleted for good leaves the keepers, the book stays; module hooks survive `test_archive`'s clean-up | `test_member_deleted_for_good_is_no_longer_keeper_and_the_book_stays` |
| Amounts typed and shown in the club's currency | `frontend/src/money.test.ts`, `test_money_and_currency` (CHF and JPY) |

### Competitions (2026-12-21)

The module's own tests are in `test_competitions.py` (pure rules without a database at the top, then through the API and the coach's link); rights, module switch, CSRF, audit and "no 500" come from `test_registry.py` for every command (`MODULE_OF_TAG`, `test_decisions_about_roles_hold`), plus "no 500" with the module and the website on (`test_no_command_fails_with_the_module_on`). Browser: `frontend/e2e/app.spec.ts` ("competitions: …" at phone size and on the desktop, "competitions on the coach's phone") and the five pages in the sideways-scrolling test.

| Rule | Test |
|---|---|
| Age class by "year minus year of birth" changes on 1 January, by exact age on the birthday; none without birth date | `test_age_class_by_year_changes_at_the_turn_of_the_year`; through the API with the first day moved across the year and a class set by hand: `test_entries_results_age_classes_and_order` |
| Typed results kept exactly (times, comma or point), more decimals refused, never rounded; round trip | `test_typed_results_are_kept_exactly` |
| Order: times lower, points higher, place first; ties next to each other; disqualified, not started after; shared places each a medal | `test_order_of_a_result_list_and_ties`, `test_entries_results_age_classes_and_order`, `test_personal_bests_history_and_records` |
| Personal best only when strictly better than every earlier result (an equal one is none) | `test_personal_bests_need_a_strictly_better_result`, `test_personal_bests_history_and_records` |
| Club records per discipline, age class and category; a tie lists both, the first who set it first | `test_personal_bests_history_and_records` |
| Seasons from January or another month ("2026/27") | `test_seasons`, `test_settings_lists_and_classes` |
| Entry checks: result only for a start, team vs single disciplines, duplicates, member of the club on the first day, used disciplines keep how they measure | `test_entry_checks` |
| Teams from the group's participants of the day; the team's medal counts for each member in the ranking; evaluation per group; files (XLSX, CSV in German) | `test_teams_evaluation_and_files` |
| Deleted member: result stays as "(deleted person)", leaves teams, record keeps it, export without the name | `test_deleted_member_stays_as_deleted_person` |
| Archived member: not entered anew, earlier entry kept, not offered in the search | `test_archived_member_is_not_entered_anew` |
| Coach scope: own groups only, members of the group on the competition's day (not today's newcomers), no publishing, statistics | `test_coach_enters_results_of_own_group_only`, `test_coach_scope_is_the_group_on_the_competition_day` |
| Coach days after a competition, adding competitions and entries switched off by the club | `test_coach_window_and_settings` |
| Coach link with only this module on; attendance stays closed; module off | `test_coach_link_with_only_competitions_on` |
| Website: only published, public dates with results ticked; named only with consent (refused, not asked, archived, deleted: "participant"); calendar date made once, never a second for the same title and day, one date per competition | `test_results_on_the_website_by_consent_and_calendar_link` |
| Entry fees follow a currency change | `test_currency_change_converts_fees` |
| Audit without names, results or notes; every text in every language | `test_audit_without_values`, `test_every_text_has_every_language` |
| Demo: competitions with medals, personal bests, records, one coming up, results topic | `test_demo::test_the_demo_has_competitions_with_personal_bests` |

### Assemblies (2026-12-21)

The module's own tests are in `test_assembly.py` (pure rules without a database at the top, then through the API);
rights, module switch, CSRF, audit and "no 500" come from `test_registry.py` for every command (`MODULE_OF_TAG`, every
command classified by name in `test_decisions_about_roles_hold`), plus "no 500" with the module and the website on.
Browser, each at phone size and on the desktop: `frontend/e2e/app.spec.ts` "assemblies: check-in with a proxy, a vote,
signed minutes" (guest, refused count, drawn signatures, the stored PDF), "assemblies: an election with a second ballot,
text kept, a signature taken back" (candidates, tie, acceptance, applying to the office, typed signatures) and
"assemblies: agenda, motion and letters, opening early asks once more"; further the three pages in the sideways-scrolling test. Demo: `test_demo::test_the_demo_has_assemblies_with_signed_minutes_and_invitations`.

| Rule | Test |
|---|---|
| Invitation deadline: full days, letters add their days, Saturday/Sunday move to the working day before | `test_latest_invite_day_counts_full_days_and_moves_off_weekends` |
| Holidays: Good Friday (Easter), 1 January, Christmas, the settings' own days; without national holidays | `test_latest_invite_day_skips_holidays` |
| Across summer and winter time: calendar days, not 24-hour steps | `test_latest_invite_day_across_summer_time_counts_calendar_days` |
| Late is judged by the club's local day (00:30 in Berlin is still the previous day in UTC); refused without `late_ok`, marked late after | `test_late_invitation_is_refused_unless_confirmed_by_the_local_day` |
| Voting right by age on the meeting's day (birthday that day, 29 February), no birth date, youth up to an age, months of membership, active members | `test_voting_right_by_age_on_the_meetings_day`, through the API `test_voting_rights_on_the_meetings_day_and_guardians` |
| Minors: guardians vote (one vote, invited instead), guardians invited (copy, no vote), a minor without guardian gets a letter | `test_voting_rights_on_the_meetings_day_and_guardians`, `test_a_meeting_from_invitation_to_signed_minutes` |
| Quorum: none, a number, percent rounded up; majorities: abstentions counted or not, tie rejected, exactly two thirds and three quarters, absolute of those present, no votes | `test_quorum_and_majorities`, `test_quorum_from_a_fixed_number_and_board_of_office_holders` |
| Elections: tie for one seat, single candidate against no, several seats with a tie at the cut, ballots with several votes, absolute majority with abstentions | `test_elections_with_ties_and_several_seats` |
| Election applied after preview and acceptance; re-elected holder gets a new term, the longest-serving other gives the seat; non-members are not applied | `test_election_with_several_seats_and_reelection`, `test_a_meeting_from_invitation_to_signed_minutes` |
| Proxies: only to a present member, limit per member, none where the body allows none; leaving takes the proxies carried | `test_a_meeting_from_invitation_to_signed_minutes`, `test_quorum_from_a_fixed_number_and_board_of_office_holders` |
| Invitation by e-mail (own language, agenda, PDF and attachment), letters for those without e-mail, again for newcomers, moving needs reinvite | `test_a_meeting_from_invitation_to_signed_minutes` |
| Cancelled meeting: queued invitations withdrawn, no invitation any more | `test_cancelled_meeting_withdraws_queued_invitations` |
| Minutes: draft PDF with attendance, proxies, guardians, guests, results and earlier ballots; signing only when closed; a change takes the signature back; locked after both: every change refused, stored PDF unchanged; sent to those present | `test_a_meeting_from_invitation_to_signed_minutes` |
| Terms end on leaving (nightly), archive; deletion keeps the name; archived members are not made holders | `test_terms_end_on_leaving_archive_and_deletion_keeps_the_name` |
| Past their end: until a successor (listed as expiring) or ended by the night | `test_terms_past_their_end_last_until_a_successor_unless_the_office_says_otherwise` |
| Secretary: conducts, cannot invite, change bodies or read the member list | `test_secretary_conducts_the_meeting_but_does_not_invite_or_apply` |
| Website: draft date follows the meeting, board meetings stay out, cancelling removes the draft, summary as draft post with names only when asked | `test_website_calendar_draft_and_summary` |
| Module off; audit without names or texts; every text in every language (and "de@du" only beside "de") | `test_off_by_default_and_refused`, `test_audit_without_values`, `test_every_text_has_every_language` |

Found while finishing the branch (2026-12-22):

| Finding | Test |
|---|---|
| Votes, elections, attendance, agenda or opening again after the first signature left it standing: the second one locked results the first never saw | `test_any_change_of_the_minutes_takes_the_first_signature_back`, browser "an election with a second ballot …" |
| Letters in the language of whoever prints, not in the member's; no address window, footer or address form | `test_letters_and_minutes_carry_the_letterhead_and_speak_the_members_language` |
| The e-mail promised documents nobody attached and left out too large ones silently | `test_invitation_mail_names_the_documents_that_go_along_or_are_too_large` |
| On a slow connection a reading asked for at the check-in arrived after a vote was recorded and hid its result | browser "check-in with a proxy …" (a held answer) |
| Counts typed for one item were lost when another was saved; an emptied count was refused | browser "an election with a second ballot …" |
| Unsaved minutes were lost by changing the part or closing the meeting; signing left them out | browser "an election with a second ballot …" |
| "Printed" stayed at 0 after printing the letters; opening weeks early ended the invitations with one tap | browser "agenda, motion and letters …" |

### Review of competitions (Fable, 2026-12-21)

| Finding | Test |
|---|---|
| 1. Coaches got and could set entry fees and the board's notes | `test_competitions_review::test_1_coaches_never_see_or_change_fees_and_notes` |
| 2. Website: team names without the members' consent, classes typed by hand, disqualifications shown | `test_2_website_teams_classes_and_disqualified` |
| 3. A discipline with an unknown department answered 500 | `test_3_discipline_with_unknown_department` |
| 4. Coach links only under Attendance; the coach's start ignored "coaches enter" | `test_4_coach_start_follows_the_setting`; the tab: `frontend/e2e` ("no sideways scrolling …" opens `/admin/competitions`) |
| 5. Entries of deleted people could not be corrected or were given away; notes stayed | `test_5_forgotten_entries_stay_nobodys` |
| 6. Coaches moved the days of a competition held; creation judged by the first day | `test_6_coach_dates_fixed_once_begun_and_new_by_last_day` |
| 7. Age classes did not follow class list, counting or birth dates; names untrimmed | `test_7_age_classes_follow_settings_and_birth_dates` |
| 8. Long names ran out of 390 px; fixed place column | `frontend/e2e` ("competitions with long names stay inside 390 px …") |
| 9. "Women" and "women" were two categories; no overall record | `test_9_case_insensitive_categories_and_overall_records` |
| 10. Calendar: dates made beside existing ones, far dates linked silently, results stayed public after unlinking | `test_10_calendar_offers_overlaps_confirms_far_dates_and_unlink_resets` |
| 11. "1:2.35", time 0, "1,234" in English taken; no negative points | `test_11_parsing_rules`, `test_11_negative_points_only_where_allowed`; `frontend/src/views/competitions/labels.test.ts` (writing values like the server) |
| 12. Files made in the request, personal bests per competition | `test_12_export_is_a_job_fetched_once` |
| 13. Public results formatted in the server's language and cached publicly | `test_13_public_results_raw_and_uncached` |
| 14. Coach saves dropped the department, any department; grown fee not savable | `test_14_coach_department_and_grown_fees` |

### Review of the petty cash (Fable, 2026-12-21)

Tests in `test_pettycash_review.py` unless named otherwise.

| Finding | Test |
|---|---|
| 1. Own currency helpers (EUR until a setting): amounts now through `settings.currency` and `money.py` in texts, CSV, XLSX (digits of the currency), PDF and the web app | `test_pettycash::test_money_and_currency` (a Swiss and a Japanese club); `frontend/e2e/app.spec.ts` ("petty cash in a Swiss club", 390 px) |
| 2. The currency could change under booked amounts; opening balances were not converted | `test_2_currency_change_converts_openings_and_is_refused_once_booked` |
| 3. Raising the lock days reopened old entries; receipts could be removed or replaced at any time; no history | `test_3_raising_lock_days_does_not_reopen_old_entries`, `test_3_receipt_replaced_only_on_the_booking_day_never_removed_and_history_kept`, `test_pettycash::test_lock_days_fix_text_category_and_receipt_but_a_missing_receipt_can_come_later` |
| 4. A count difference could be reversed | `test_4_a_count_difference_is_not_reversed` |
| 5. ZIP folders of boxes with the same slug collided; umlauts dropped; index always with ";" | `test_5_zip_folders_keep_boxes_with_the_same_slug_apart` (de and en) |
| 6. ZIP, PDF and export were made inside the request | `test_6_files_are_jobs_with_a_temporary_file_fetched_once_by_who_asked`, `test_6_keepers_get_files_of_their_own_boxes_only`; `frontend/e2e/app.spec.ts` ("book with a receipt …": PDF saved) |
| 7. PDF receipts were only checked for `%PDF-` and `%%EOF` (scripts, attachments, encryption, polyglots passed); photos decoded twice; size error of the website | `test_7_pdf_receipts_are_checked_strictly` (JavaScript, OpenAction, attachment, encrypted, too many and no pages, ZIP and HTML polyglots, appended data), `test_7_good_pdfs_are_kept_byte_for_byte_and_photos_decoded_once` |
| 8. Counts, opening balances and numbers were not protected by the database; no CHECKs; `REPLACE INTO` bypassed the delete trigger | `test_8_triggers_and_checks_protect_counts_boxes_and_entries`, `test_8_triggers_exist_after_migrate_demo_build_and_restore` (restore also rolls the book back) |
| 9. The opening balance changed after a count | `test_9_opening_balance_is_fixed_by_a_count_too` |
| 10. A keeper reversing a transfer leg got 404; categories counted entries of other boxes | `test_10_keeper_cannot_reverse_a_transfer_into_a_box_of_others` |
| 11. Archived members stayed keepers; accounts that cannot book became keepers; boxes without keeper unnoticed | `test_11_archived_member_is_no_longer_keeper`, `test_11_an_account_that_cannot_book_is_refused_as_keeper`; `frontend/e2e/app.spec.ts` ("Swiss club": no-keeper warning) |
| 12. An invalid opening balance was saved as 0 | `frontend/e2e/app.spec.ts` ("petty cash in a Swiss club": field marked, saving blocked) |
| 13. The balance was checked at the end of each day only | `test_13_balance_never_below_zero_at_any_row_in_book_order` |
| 14. The PDF cash book subclassed the private `pdfs._Writer` | `test_14_pdf_table_repeats_its_head_on_every_page_without_private_writer` |
| 15. Totals of all boxes counted transfers as income and expense | `test_15_totals_of_all_boxes_leave_transfers_out` |
| 16. Single receipt downloads were not audited; guide gaps | `test_pettycash::test_audit_without_values` (`pettycash_receipt`, `pettycash_download`); guide chapter *Petty cash* |
| 17. The rights test classified commands by name prefix | `test_registry::test_decisions_about_roles_hold` (explicit name sets) |
| Decisions: module off by default; income without receipt counted | `test_module_is_off_by_default`, `test_income_without_receipt_is_counted_too` |

### Found by the tests of 2026-12-21

| Finding | Test |
|---|---|
| A new member could not be saved in the web app (it sent `earlier`, which only updates accept) | `frontend/e2e/app.spec.ts` ("create and change a member") |
| Input patterns (member number, phone) invalid for the browser's `v` flag, so never checked | `frontend/src/patterns.test.ts`, every page of `frontend/e2e` (console error) |
| The member form reloaded over what was typed right after creating a member (a slow server made it visible) | `frontend/e2e/app.spec.ts` ("create and change a member", slow reads) |
| The API reference ran wider than a phone (long paths of the website module did not wrap) | `frontend/e2e/app.spec.ts` ("no sideways scrolling …") |
| The public cancellation page asked in a browser dialog (the last one); now in the page like the administration | `frontend/e2e/app.spec.ts` ("cancel through a personal link"; any dialog fails a test) |
| A stop while a job was in the middle of a step left the worker's stop marker in the queue: the next start of the worker ended at once and left queued jobs undone | `test_scenarios::test_worker_starts_again_after_a_stop_in_the_middle_of_a_step` |
| The first GitHub run (Python 3.14) parsed a 100 000-level JSON in the set-up preview without a RecursionError; the recursive walk then answered 500. Depth is now checked (at most 32 levels) | `test_setup::test_moderately_deep_json_is_refused_before_the_walk`, `test_setup::test_deep_or_odd_json_is_no_500` |
| The demo write-throttle test was flaky under load (tokens refilled between slow requests) | `test_demo::test_writes_are_throttled_per_address` (clock held still, exactly 5 refusals) |

### Currencies and payment requests (2026-12-21)

Rules of the step rather than review findings (no review yet); each has its test.

| Rule or edge case | Test |
|---|---|
| ISO 4217 minor units (0, 2, 3 digits), amounts as text per language, typed amounts, rounding half up, conversion | `test_money.py` (`test_minor_units_follow_iso_4217`, `test_amounts_as_text`, `test_amounts_as_typed`, `test_what_is_no_amount`, `test_rounding_half_up_in_minor_units`, `test_convert_keeps_the_value_in_major_units`); `frontend/src/money.test.ts` |
| RF creditor reference and QR reference check digits, QR-IBAN | `test_money.py` (`test_rf_creditor_reference`, `test_qr_reference_check_digit`, `test_qr_iban_detection_and_grouping`) |
| EPC QR code: line order, lengths, amount format, structured xor unstructured, 331 bytes | `test_money.py` (`test_epc_*`) |
| Swiss QR-bill: field order, structured addresses, QRR/SCOR/NON, character set, lengths | `test_money.py` (`test_swiss_*`, `test_street_and_house_number`); the symbol read back with OpenCV where installed (`test_qr_symbol_holds_the_payload`) |
| Currency only by the board, codes checked, changes until the first final (or cancelled) run, drafts recomputed | `test_currency.py` (`test_currency_codes_checked`, `test_changing_keeps_amounts_and_converts_digits`, `test_change_with_drafts_only_recomputes_them_and_final_runs_lock_it`, `test_only_the_board_changes_the_currency`) |
| SEPA only in euros and switchable; refused end to end (mandate, payment method, run, file, sign-up) | `test_currency.py` (`test_direct_debit_needs_the_euro`, `test_sepa_is_refused_end_to_end_without_direct_debit` for CHF and a euro club without direct debit, `test_direct_debit_switched_off_after_the_draft`) |
| Payment methods, due date, admission fees of requested payers charged once | `test_currency.py` (`test_payment_methods_in_a_euro_club`, `test_admission_fees_of_payment_requests_count_as_charged`), `test_review3c::test_admission_of_a_problem_payer_is_requested_not_charged_again` |
| Account details without IBAN: encrypted, masked, exclusive with the IBAN, rights, IBANs of any country only without SEPA | `test_currency.py` (`test_account_details_*`, `test_sepa_clubs_still_refuse_iban_outside_sepa`) |
| Sign-up without direct debit (consent to pay, account optional, no mandate, PDF) | `test_currency.py` (`test_sign_up_without_direct_debit`, `test_sign_up_with_a_foreign_iban_without_direct_debit`) |
| Claims CSV/XLSX: content, decimal mark, defused cells, audit | `test_currency.py::test_claims_file_csv_and_xlsx_defused` |
| Payment request PDFs: Swiss QR-bill, QR references, EPC code, other currencies and cash without QR, only final runs, not for debited payers, rights | `test_currency.py` (`test_payment_requests_*`, `test_qr_iban_gives_qr_references`, `test_requests_only_for_final_runs_and_not_for_debited`) |
| Payment requests by e-mail: needs the messages module, duty reaches opted-out members, own text, PDF and inline PNG per recipient | `test_currency.py::test_payment_requests_by_email` |
| Setup file and member import take the currency and account details | `test_currency.py` (`test_currency_in_the_setup_file`, `test_member_import_takes_account_details`) |
| Demo seed in francs | `test_currency.py::test_demo_seed_of_a_swiss_club` |
| A draft fee run in a Swiss club at phone size | `frontend/e2e/app.spec.ts` ("a draft fee run in a Swiss club") |

### Review of currencies and payment requests (Fable, 2026-12-21)

| Finding | Test |
|---|---|
| 1. Setup amounts: "1.200" became 1.20 €, "12.505" was rounded; parsing differed from the web app | `test_currency_review::test_1_setup_amounts_follow_the_currency`, `test_1_setup_amounts_in_yen_have_no_decimals`; `test_money::test_amounts_as_typed`, `test_what_is_no_amount`; `frontend/src/money.test.ts` (same cases) |
| 2. All requests as one PDF were made inside the request (25 s for 1000) | `test_currency_review::test_2_all_requests_are_a_job_with_a_temporary_file`, `test_2_files_go_when_a_member_is_deleted_for_good`, `test_2_the_matrix_is_cached` |
| 3. Swiss cross with arms twice too wide | `test_money::test_swiss_cross_geometry` |
| 4. QR-bill text could differ from the payload (language, cuts, street split) | `test_money::test_swiss_printed_equals_the_payload`, `test_currency_review::test_4_the_bill_is_made_once_in_the_language_of_the_mail` |
| 5. Queued requests still went out after the run was cancelled | `test_currency_review::test_5_requests_of_a_cancelled_run_are_not_sent` |
| 6. Direct debit switched on with a non-SEPA creditor or member IBAN | `test_currency_review::test_6_direct_debit_on_needs_sepa_ibans` |
| 7. "Send" sent everyone again | `test_currency_review::test_7_send_again_only_when_asked` |
| 8. IG QR-bill 2.4 layout (no CH- prefix, acceptance point, labels) | `test_currency_review::test_4_the_bill_is_made_once_in_the_language_of_the_mail` (printed lines) |
| 9. QR codes were not read back in the tests | `test_money::test_qr_symbols_read_back` (zxing-cpp) |
| 10. Currency formatting differed between web app and server; CHF the Swiss way | `test_money::test_amounts_as_text`; `frontend/src/money.test.ts` ("shows the club's currency") |
| 12. EUR with a QR-IBAN got an EPC code; QR reference prefix; country of address vs IBAN; EPC quiet zone; sending without the messages right | `test_currency_review::test_12_*` |

### Payment status of fees (step 3b, 2026-12-21)

Rules of the step (no review yet); each has its test. Bank statements are built in the tests (`test_camt.py`:
`entry()`, `statement()` for every version), nothing real.

| Rule or edge case | Test |
|---|---|
| States from the entries; drafts and cancelled runs hold no claims; SEPA debits expected, then collected N TARGET days after the collection date, once only | `test_payments.py` (`test_states_after_finalizing_and_assumed_collection`, `test_drafts_and_cancelled_runs_hold_no_claims`) |
| Partial payment, overpayment → credit, refund, correction down, no future days, SEPA only for debits; integers, no fractions | `test_payments.py` (`test_partial_payment_overpayment_credit_and_refund`, `test_rounding_and_minor_units_stay_integers`) |
| Credit moved to another claim of the same payer (extra run), undone in pairs | `test_payments.py::test_credit_moves_to_another_claim_of_the_same_payer` |
| Cash with numbered receipt (PDF, payer's language, audited), numbers never reused | `test_payments.py::test_cash_payment_with_numbered_receipt` |
| Return after the debit was taken as collected; fee from the settings on the next run; charged fee keeps the return | `test_payments.py::test_return_after_assumed_collection_with_fee_on_next_run` |
| Return before it was taken as collected; MD06 without fee; payer stopped until a new mandate | `test_payments.py::test_return_before_assumed_stops_the_payer_until_a_new_mandate` |
| Return fee asked for at once (extra run with payment request, no period of its own); without the mandate's clause no fee | `test_payments.py::test_return_fee_asked_for_at_once_and_the_settings` |
| Return of a family payer: the child's account shows the family's claim | `test_payments.py::test_return_of_a_family_payer_shows_in_the_childs_account` |
| No cancelling of a run with money booked; assumed collections go with it | `test_payments.py::test_cancelling_a_run_with_money_booked_is_refused` |
| Write-off with reason, undo; carry-over off by default, on: settled by the later run, `run_changed` after a payment between draft and finalizing, cancelled later run opens it again | `test_payments.py` (`test_write_off_and_undo`, `test_carry_over_into_the_next_run_and_back_when_cancelled`) |
| Reminders level 1/2 by e-mail (needs messages, open amount, paid meanwhile → skipped) and to print (job, fetched once) | `test_payments.py` (`test_reminders_by_email_and_print`, `test_reminder_due_after_the_settings_days`) |
| Export with states and totals; deleting refused while claims or further claims are unsettled; payments anonymised with the fee runs; audit without amounts or names | `test_payments.py` (`test_export_with_states_and_totals`, `test_member_with_unsettled_claims_cannot_be_deleted`, `test_payments_follow_the_anonymisation_of_fee_runs`, `test_audit_holds_no_amounts_or_names`) |
| CAMT 053/052/054, versions 02–13 (names in `Pty` from 08), others refused; DTD, XXE and entity expansion refused | `test_camt.py` (`test_versions_02_to_13`, `test_other_versions_are_refused`, `test_reports_and_notifications`, `test_no_dtd_no_entities_no_xxe`) |
| Days in the club's time zone across both daylight-saving changes; minor units and rounding (EUR, JPY, KWD); batches split; returns with reason and charges; pending bookings | `test_camt.py` (`test_days_in_the_clubs_time_zone_across_summer_time`, `test_amounts_in_minor_units_and_rounding`, `test_batch_split_into_its_transactions_and_returns`) |
| MT940 with German purpose subfields; references found in text | `test_camt.py` (`test_mt940`, `test_references_in_text`) |
| Import: matching by reference, end-to-end id, PmtInfId; other currency refused; twice in a file; booked once (same file again); file deleted once read | `test_camt.py::test_import_matches_books_once_and_refuses_other_currencies` |
| Suggestions not preselected (name and amount, run total near its date); return after assumed collection | `test_camt.py` (`test_heuristic_suggestion_by_name_and_amount_is_not_preselected`, `test_collection_matched_by_amount_near_its_date`, `test_a_return_after_the_debit_was_assumed_collected`) |
| Bad, hostile and huge files (over 10 MB, too many entries); 1200 bookings read in the background | `test_camt.py` (`test_bad_and_large_files`, `test_many_bookings_are_read_in_the_background`) |
| Sample statement only in a demo or sample club; the demo's payments and its sample statement match | `test_camt.py::test_sample_statement_only_in_a_demo_or_sample_club`, `test_demo.py::test_demo_has_payments_and_a_sample_statement_that_fits` |
| Payments commands need the right "fees" (board, treasurer) | `test_registry.py::test_decisions_about_roles_hold` (and the role matrix) |
| Open items, claim panel, bank statement and the member's account at 390 px and on the desktop | `frontend/e2e/app.spec.ts` ("open items: record a payment, read a bank statement, the member's account") |

Earlier tests changed with the step: deleting a member whose debit is not confirmed yet is refused now, so
`test_archive.py` and `test_admission.py` let the daily job take the debits as collected first (`_collected`); the
query count of a run's computation rose by three (`test_review3c::test_run_computation_query_count`).

### Review of the payment status (Fable, 2026-12-21)

| Finding | Test |
|---|---|
| 1. Whole-run match by file id booked whatever the amount | `test_payments_review::test_1_a_collection_by_file_id_with_another_amount_is_no_sure_match` |
| 2. NtryRef and NOTPROVIDED as bank reference; repeated transaction references | `test_payments_review::test_2_no_ntryref_and_no_notprovided_as_bank_reference` |
| 3. MT940 reference depended on the position in the file; bad date | `test_payments_review::test_3_mt940_bookings_are_recognised_again_by_their_content` |
| 4. Only the latest return decided the debit stop | `test_payments_review::test_4_a_later_am04_does_not_lift_an_md06_stop` |
| 5. Return fee from a statement uncapped, ticked above the configured fee | `test_payments_review::test_5_charges_from_a_statement_are_capped_and_high_ones_not_ticked`; `test_camt::test_import_matches_books_once_and_refuses_other_currencies` |
| 6. Refunds and corrections below what was received | `test_payments_review::test_6_no_refund_or_correction_below_what_was_received` |
| 7. Amounts rounded or loosely read; an unexpected error left the job and the upload | `test_camt::test_amounts_in_minor_units_never_rounded`, `test_payments_review::test_7_any_failure_ends_the_import_and_deletes_the_upload` |
| 8. XML memory (many or deep elements) | `test_payments_review::test_8_too_many_or_too_deep_elements_stop_early` |
| 9. RDDT and reversed debits taken as returns | `test_payments_review::test_9_returns_are_told_by_return_codes_not_by_rddt` |
| 10. Ledger rows deleted on undo | `test_payments_review::test_10_undo_is_a_reversal_and_the_database_refuses_deleting`; `test_payments::test_cash_payment_with_numbered_receipt` (cancelled receipt) |
| 11. A reference with text glued to it was missed | `test_payments_review::test_11_a_reference_with_text_glued_to_it_is_found` |
| 12. 390 px: long texts, selects, unticked rows without claim, the claim panel | `frontend/e2e/app.spec.ts` ("open items: …", long note and remittance at phone size) |
| 13. ZIP of CAMT files, zip bomb, nesting, members | `test_payments_review::test_13_zip_of_camt_files_and_its_limits` |
| 14. A credit was not used in the next run | `test_payments_review::test_14_a_credit_is_used_in_the_next_run` |
| 15. Cancelling reversed collections without asking | `test_payments_review::test_15_cancel_asks_before_reversing_collections`, `test_payments::test_cancelling_a_run_with_money_booked_is_refused` |
| 16. Undoing a return left its collection | `test_payments_review::test_16_undoing_a_return_before_assumed_collection_removes_its_collection` |
| 17. Reminders counted before they went out; level 2 first; subject period | `test_payments_review::test_17_reminders_count_only_when_sent_and_level_two_after_one` |
| 18. One booking over several claims; claim search limited to 5000 | `test_payments_review::test_18_one_transfer_split_over_two_claims_of_one_payer` |
| 19. Notes of further claims and preview rows of deleted members | `test_payments_review::test_19_further_claim_notes_and_preview_rows_of_a_deleted_member` |
| 20. MS02 and AC01 counted as the payer's fault | `test_payments_review::test_20_ms02_and_ac01_are_no_fault_by_default_but_configurable` |
| 21. All claims loaded per list; LIKE over bank references | `test_payments_review::test_21_the_open_items_need_a_fixed_number_of_queries`; `test_review3c::test_run_computation_query_count` |
| 22. No CHECK constraints | `test_payments_review::test_22_checks_of_signs_ways_and_amounts` |
| 23. Extra runs counted as charging a period | `test_payments_review::test_23_an_extra_run_does_not_block_taking_back_a_joining_again` |
| Currency change converts fee settings and waiting claims | `test_payments_review::test_currency_change_converts_fee_settings_and_waiting_claims` |
| Decisions 1, 3, 4, 5 (pre-notification, fee clause per member, previous mandate, unconfirmed debits block deleting) | `test_payments_review::test_decision_*` |

### Coach payments (2026-12-21)

The module's own tests are in `test_coachpay.py`; rights (by name in `test_decisions_about_roles_hold`), module switch, CSRF, audit and "no 500" come from `test_registry.py` for every command (`MODULE_OF_TAG`). Browser: `frontend/e2e/app.spec.ts` ("coach payments: …", desktop flow and every tab plus the coach's tab at phone size) and the five pages in the sideways-scrolling test.

| Rule | Test |
|---|---|
| Periods (month to year, leap year), labels for the bank statement; per-hour amounts rounded half up per session; shipped allowances 2025/2026, none in other currencies | `test_coachpay::test_periods_labels_and_rounding_per_hour` |
| Rates inherited club → department → group → person; a rate changed in the middle of a period pays each session at its day's rate; one rate per scope, role and day; unknown scope refused | `test_rates_inherit_from_club_department_group_person_and_change_mid_period` |
| One entry per person and session (coach and helper paid once), role changing within the period, the same person in two groups on one day | `test_one_entry_per_person_and_session_role_change_mid_period_and_two_groups` |
| Membership boundaries: the leaving day counts, a later (backdated) day does not and is counted; an earlier membership of someone who joined again counts; cancelled sessions not paid | `test_sessions_on_membership_boundaries` |
| Sessions coaches added: waiting, rejected, confirmed, paid (decision then fixed), the coach's read-only view of each state, the coach view refuses with the module off, `coach_start.payments` | `test_sessions_coaches_added_wait_for_the_boards_confirmation` |
| Drafts computed again to the same items; corrections need a reason and an amount, stay; stale draft noticed; finalize refuses a changed total, a negative item, a pay day in the past; final runs locked; used rates fixed; one run per period, none for a future one; cancel with a reason, settle again | `test_drafts_recompute_idempotently_corrections_finalize_and_cancel` |
| Finalizing needs every payee's account and the club's account; own payer account wins; IBAN and placeholders checked | `test_finalizing_needs_accounts_and_the_clubs_account` |
| Allowance crossing in the middle of a run (warning, refused without the tick, paid with it), near the allowance, people overview (paid, planned, left, percent), declaration with checked file, Ehrenamtspauschale and defaults | `test_allowance_crossing_in_the_middle_of_a_run_and_declarations` |
| pain.001.001.09 valid against the official XSD (sepaxml), sums, execution day, transliterated names, address outside the EEA, masked accounts on the items | `test_sepa_credit_transfer_file_is_valid_pain_001_001_09` |
| Other currency: rates converted (JPY), no SEPA file, list with account, no German allowance, currency fixed after a final run | `test_club_in_another_currency_gets_a_list_and_rates_follow_the_currency` |
| Statement PDF (German, correction, allowance), all statements, list as Excel; sending: final only, messages module, right "messages", one per person, in their language, already sent, pending ones skipped after a cancellation | `test_statements_list_and_sending_by_email` |
| Deleted coach: refused while in a draft, kept in final runs, rate goes, later draft counts them; anonymised only after the retention, the file stays valid | `test_deleted_coach_is_kept_in_final_runs_and_anonymised_after_the_retention` |
| Demo: rates, a final run with a valid file, a draft with one session waiting for confirmation | `test_demo_has_rates_a_final_run_and_a_draft_waiting_for_a_confirmation` |
| Audit without amounts, reasons, IBANs or names; every text in every language | `test_audit_holds_no_amounts_reasons_or_accounts`, `test_every_text_has_every_language_and_every_code_a_text` |

### Review of the coach payments (Fable, 2026-12-21)

Tests in `test_coachpay_review.py` unless named otherwise.

| Finding | Test |
|---|---|
| 1 Finalize only after the period's end; waiting or rate-less sessions need the tick; late sessions of settled periods carried into the next draft with their date, paid once | `test_finalize_waits_for_the_period_end_unpaid_need_the_tick_and_late_sessions_come_with_the_next_run`, `test_runs_of_the_same_period_after_a_cancel_and_late_lines_do_not_count_twice` |
| 2 Account, holder, BIC snapshot (encrypted) at finalizing; lists of final runs use it; cleared when anonymised | `test_final_runs_pay_from_the_snapshot_of_the_accounts` |
| 3 Only final runs lock rates | `test_only_final_runs_lock_a_rate` |
| 4 Pay day: next TARGET day by default, TARGET only, at most 15 days; outside the EEA address and BIC of the payee and the club's address | `test_pay_day_is_a_target_day_soon_and_accounts_outside_the_eea_need_address_and_bic` |
| 5 Corrections stay with the item; reasons and the cancel reason anonymised | `test_corrections_stay_with_the_item_and_reasons_are_anonymised` |
| 6 Allowance year chosen across New Year; figures and warnings for the choice before the tick | `test_the_allowance_year_can_be_chosen_across_new_year` |
| 7 Declarations kept as vouchers of final runs, removed after their retention; not deletable once relied on | `test_declarations_are_kept_as_vouchers_of_final_runs`, `test_coachpay::test_allowance_crossing_in_the_middle_of_a_run_and_declarations` |
| 8 Cancelled run's file only on purpose, named CANCELLED-; last download shown | `test_a_cancelled_runs_file_only_on_purpose_and_downloads_are_noted` |
| 9 Public demo: payer IBAN only an invented one | `test_the_public_demo_takes_no_real_payer_iban` |
| 10 Finalize compares who gets what (hash), not the total; allowance tick per person | `test_finalize_compares_who_gets_what_and_the_allowance_tick_is_per_person` |
| 11 Confirmation holds for length and leaders; a change opens it again; confirming is the board's (`coachpay.confirm`) | `test_a_confirmation_opens_again_when_the_times_or_leaders_change`, `test_registry::test_decisions_about_roles_hold` |
| 12 Coach tab without draft amounts | `test_coachpay::test_sessions_coaches_added_wait_for_the_boards_confirmation` |
| 13 Long names at 390 px | `frontend/e2e/app.spec.ts` ("coach payments: every tab, a long name …") |
| 14 Index on `mail_ref`; e-mail without the amount | `test_mail_ref_is_indexed_equal_times_never_pay_a_day_and_final_runs_are_not_computed_again`, `test_coachpay::test_statements_list_and_sending_by_email` |
| 15 Equal times never pay 24 h; final runs not computed again; department rates follow today's department (documented) | same as 14 |
| Decision 5: former coaches keep the payments tab (payments only) | `test_a_former_coach_keeps_the_payments_tab` |
| Not-a-member sessions listed with person and day | `test_coachpay::test_sessions_on_membership_boundaries` |
| Deletion: the coach payments' draft guard runs in `archive.check_deletable` (`archive.on_deletable`, after the open items' guards), before any forget hook | `test_a_draft_refuses_the_final_deletion_before_any_forget_hook_runs` |

### Individual touch: texts, letterhead, terms (2026-12-21)

| Requirement | Test |
|---|---|
| Every member-facing German text has both address forms or is neutral (server); "Sie" without a variant, "du" in a formal text and variants of board texts refused | `test_owntexts::test_every_member_facing_text_has_both_forms_or_is_neutral`, `test_both_forms_render_for_every_member_facing_text` |
| The same for the web app's pages members see (the files the portal, coach page and website import; overlay `de-du.json`) | `frontend/scripts/check-i18n.mjs` (part of `npm run build`) |
| The setting reaches e-mails sent in the background, their PDFs and errors on public pages; English untouched | `test_owntexts::test_address_form_follows_the_setting_in_mails_pdfs_and_errors` |
| Placeholders: unknown, missing required, braces, one line, length, control characters, unknown language refused; preview with made-up values | `test_owntexts::test_placeholders_are_checked` |
| Own text wins over the default per language, reset brings the default back; no markup read, values never read as placeholders | `test_owntexts::test_own_text_wins_and_reset_brings_the_default_back`, `test_values_are_never_read_as_placeholders_or_formats` |
| Portal texts in every language in the club's form; invitation texts with the link | `test_owntexts::test_portal_texts_and_invitations` |
| Every generator uses the letterhead (no `pdfs.Document` outside `letterhead.py` but the demo's shop receipts); payment request, receipt, cancellation and preview carry footer columns, club name, page numbers | `test_owntexts::test_every_generator_uses_the_letterhead`, `test_letterhead_in_letters_receipts_and_documents` |
| DIN 5008 form B: address field position, return address above, text below the field | `test_owntexts::test_din_5008_address_field_and_fold_marks` |
| Receipt number formats checked and shown ("Q-2026-0001" on receipt and file name) | `test_owntexts::test_letterhead_settings_are_checked`, `test_letterhead_in_letters_receipts_and_documents` |
| Terms: version recorded at sign-up (consent topic "terms"), Markdown without raw HTML or unsafe links, generic consent editor refused, remove keeps the record | `test_owntexts::test_terms_version_is_recorded_at_sign_up` |
| Setup file: address form, letterhead, terms; preview writes nothing | `test_owntexts::test_setup_file_sets_address_form_letterhead_and_terms` |
| A setting read once per database, never before a handler that must not hold a connection (coach PIN) | `test_attendance::test_review_4_parallel_audited_reads_with_a_pin_do_not_lock_the_database` |
| Settings and a portal page in Du form at 390 px and desktop | `frontend/e2e/touch.spec.ts` |

### Review of the individual touch (Fable, 2026-12-21)

All in `test_touch_review.py`. Finding 9 (no transition rule for the form Sie) is documentation only.

| Finding | Test |
|---|---|
| 1 A coach link with a PIN saves after a read, also with nothing cached ("database is locked") | `test_1_a_coach_link_with_a_pin_saves_after_a_read` |
| 2 The address form is cached only once committed: setup preview, rolled back session; applied, it holds at once (look and mail text) | `test_2_a_preview_that_sets_the_form_leaves_nothing_cached`, `test_2_an_uncommitted_form_is_never_cached` |
| 3 Footer columns wrap by measured width, no IBAN is cut, the text ends above them | `test_3_footer_columns_wrap_and_never_lose_an_iban` |
| 4a, 7 Address zone 17.7 mm below the field's edge in forms A and B, fold marks 87/192 and 105/210, hole mark | `test_4a_7_address_zone_and_fold_marks_of_both_forms` |
| 4b The logo stays above the address field | `test_4b_the_logo_stays_out_of_the_address_field` |
| 4c Long recipient, sender and return lines stay in their field | `test_4c_long_lines_stay_in_their_field` |
| 4d The plain head prints every sender line | `test_4d_the_plain_head_prints_every_sender_line` |
| 5 Terms for new sign-ups only (first version and change): nobody open, other texts answerable, agreements kept | `test_5_terms_only_for_new_sign_ups` |
| 5 Terms asked of existing members (first version and change), left open without blocking other texts, a correction, then a version for new sign-ups only | `test_5_terms_asked_of_existing_members_too` |
| 5 The guardian answers for a child | `test_5_the_guardian_answers_the_terms_for_a_child` |
| 5 Generic retire and delete refuse the topic "terms" | `test_5_the_generic_consent_commands_refuse_the_terms` |
| 5 The setup file's link to the terms of use is a draft | `test_5_the_setup_file_makes_the_terms_of_use_a_draft` |
| 6 A cash receipt keeps its label when the format changes (trigger) | `test_6_a_receipt_keeps_its_number_when_the_format_changes` |
| 6, 7 `pettycash_entry_voucher` (income, expense, reversed, unknown entry); `{box}` required; list, PDF and CSV show the voucher's label | `test_6_7_petty_cash_vouchers_and_the_cash_book_show_the_same_kept_label` |
| 7 A rendered QR-bill: every text of the payment part is set in Liberation Sans | `test_7_the_swiss_payment_part_is_set_in_liberation_sans` |
| 8 `//host` and `/\host` are no pages of this site | `test_8_a_page_of_this_site_is_no_way_to_another_host` |
| 10 Cash book and coach statement add their detail to the club's footer line | `test_10_the_clubs_footer_line_stays_and_the_module_adds_its_detail` |
| 10 A long footer line stays clear of the page number | `test_10_a_long_footer_line_does_not_run_into_the_page_number` |
| 10 The club's colour ends with the title | `test_10_the_clubs_colour_ends_with_the_title` |
| 10 The day a link ends comes from the server | `test_10_the_day_a_link_ends_comes_from_the_server` |
| Old versions written down by accident (pins, upper bounds, fixed image tags) | `test_latest` (all) |

### SEPA amendment details (2026-12-21)

`test_amendments.py`; every file is validated against the pain.008.001.08 schema. Browser: `frontend/e2e/app.spec.ts` ("a changed IBAN asks: same mandate or a new one (phone)").

| Rule | Test |
|---|---|
| IBAN at the same bank: OrgnlDbtrAcct with the original IBAN, RCUR, no FRST; draft and final run show it | `test_iban_within_the_same_bank_carries_the_original_iban` |
| IBAN at another bank: OrgnlDbtrAcct "SMNDA", the old IBAN not in the file | `test_iban_at_another_bank_is_smnda` |
| Same bank only where the IBAN shows it (unknown layout, other country: SMNDA) | `test_same_bank_only_where_the_iban_shows_it` |
| Mandate reference changed: OrgnlMndtId | `test_mandate_reference_change` |
| Creditor identifier changed: OrgnlCdtrSchmeId/Id for every mandate the bank saw | `test_creditor_id_change_for_every_mandate` |
| Creditor name changed (and back: nothing pending) | `test_creditor_name_change_and_back` |
| Combined changes in one debit, in schema order; a second change keeps what the bank knew | `test_combined_changes_in_one_debit` |
| A change back, or the same IBAN again, needs no details | `test_a_change_back_needs_no_details` |
| No details before the bank saw the mandate | `test_no_details_before_the_bank_saw_the_mandate` |
| Delivered by a final run (then cleared), pending again after a cancelled one; the item keeps what it carried | `test_cleared_after_a_final_run_and_pending_after_a_cancelled_one` |
| A change after delivery starts from what the bank knows | `test_a_change_after_delivery_starts_from_what_the_bank_knows` |
| A new mandate needs a new reference and signature day and is no amendment | `test_a_new_mandate_is_no_amendment` |
| Only a new mandate lifts a return stop (an amended reference does not) | `test_only_a_new_mandate_lifts_a_return_stop`, `test_payments::test_return_before_assumed_stops_the_payer_until_a_new_mandate` |
| The treasurer may choose (bank field) | `test_the_treasurer_may_choose` |
| Final deletion anonymises the original reference and IBAN in the kept file | `test_forget_anonymises_the_original_in_the_file` |
| Archived members keep their pending details and cannot be changed | `test_archived_member_keeps_its_pending_details` |
| `rotate-key` re-encrypts the kept earlier IBAN (found while building this: it was left under the old key) | `test_rotate_key_reencrypts_the_kept_iban` |
| Every variant as a pure file against the schema | `test_pure_file_variants_follow_the_schema` |
| The only run is cancelled after the change: the bank never saw the mandate, no details then or later | `test_no_details_when_the_only_run_is_cancelled_after_the_change` |
| Changed again, then the delivering run is cancelled: details start from what the bank knew before it | `test_changed_again_before_the_delivering_run_is_cancelled` |
| `rotate-key` re-encrypts that earlier state too | `test_rotate_key_reencrypts_the_state_before_a_run` |
| Mandate removed, later another entered: a reference never used is a new mandate, the old one is still stopped | `test_a_mandate_entered_after_the_old_one_was_removed` |
| Reference cleared with the IBAN kept (default reference): an amendment, no new mandate | `test_a_removed_reference_with_the_iban_kept_is_an_amendment` |
| A creditor change reaches a mandate whose IBAN is missing at the moment | `test_creditor_change_reaches_a_mandate_without_an_iban_at_the_moment` |
| A new mandate signed on the same day as the last one can be saved; the choice also shows after the IBAN was removed | `frontend/e2e/app.spec.ts` ("a changed IBAN asks: same mandate or a new one (phone)") |
| A long name on the member page wraps at 390 px (found by the browser test) | `frontend/e2e/app.spec.ts` ("a changed IBAN asks …") |

Review of the SEPA amendment details (Fable, 2026-12-21). Findings 12, 13, 16 and 17 are wording, styling or unused code and have no test of their own.

| Finding | Test |
|---|---|
| 1 A return stop is lifted only with a signature day on or after the return and not before the old signature | `test_amendments::test_1_a_return_stop_needs_a_new_signature`, `test_1_the_signature_day_of_a_removed_mandate_counts` |
| 2 Account details instead of the IBAN keep the account change | `test_amendments::test_2_account_details_instead_of_the_iban_keep_the_change`, `test_2_clearing_empty_account_details_is_no_change` |
| 3 The reference of a replaced mandate is refused, also as the default | `test_amendments::test_3_the_reference_of_a_replaced_mandate_is_refused` |
| 4 A reference another member has or had is refused | `test_amendments::test_4_an_earlier_reference_is_not_given_to_someone_else` |
| 5 A creditor change counts while the other value is empty | `test_amendments::test_5_a_creditor_change_while_the_other_value_is_empty` |
| 6 A creditor change reaches a mandate removed at the moment | `test_amendments::test_6_a_creditor_change_reaches_a_mandate_removed_at_the_moment` |
| 7 The creditor business code is no change | `test_amendments::test_7_the_business_code_is_no_change_of_the_creditor` |
| 8 Runs cancelled in any order, also after a later run without details (the known gap): pending again | `test_amendments::test_8_cancelled_after_a_later_run_without_details`, `test_8_two_runs_with_details_cancelled`, `test_8_the_kept_state_goes_with_the_second_debit_without_details` |
| 9 The earlier IBAN goes with the mandate and on archiving | `test_amendments::test_9_an_earlier_iban_goes_with_the_mandate`, `test_9_archiving_drops_an_earlier_iban` |
| 15 A new mandate drops a pending creditor change | `test_amendments::test_a_new_mandate_drops_a_pending_creditor_change` |
| 10 A new mandate with the old signature day is asked about once | `frontend/e2e/app.spec.ts` ("a changed IBAN asks: same mandate or a new one (phone)") |
| 18 An earlier signature day alone asks nothing | `frontend/e2e/app.spec.ts` ("a changed IBAN asks: same mandate or a new one (phone)") |
| 11 No amendment details on the items of a cancelled run | `frontend/e2e/app.spec.ts` ("amendment details show on the member and in the run, not in a cancelled one (phone)") |
| 14 The pending note, the run's count and the item line are shown, at 390 px | `frontend/e2e/app.spec.ts` ("amendment details show on the member and in the run, not in a cancelled one (phone)") |
| A long name without spaces wraps in the fee run at 390 px (found by the browser test) | `frontend/e2e/app.spec.ts` ("amendment details show on the member and in the run, not in a cancelled one (phone)") |

### Training plan (2026-12-21)

The module's own tests are in `test_training.py` (pure rules without a database at the top, then through the API, the coach's link and the participants' page); rights, module switch, CSRF, audit and "no 500" come from `test_registry.py` for every command (`MODULE_OF_TAG`, `test_decisions_about_roles_hold`), plus "no 500" with the module and competitions on (`test_no_command_fails_with_the_module_on`). Demo: `test_demo.py::test_the_demo_has_a_training_plan_with_feedback`. Browser: `frontend/e2e/app.spec.ts` ("training plan: …" on the desktop, "training with long names at 390 px: …" for every tab of the administration, the coach's phone and the participants' page); the week helpers in `frontend/src/views/training/labels.test.ts`.

| Rule | Test |
|---|---|
| Planned and done minutes (empty: as planned); held, reported, tags counted once each | `test_minutes_planned_and_done`, `test_summary_counts_held_reported_and_tags_once_each` |
| "Last week" is a calendar step, also across summer time; the session's length is the clock's | `test_the_week_before_is_a_calendar_step_across_summer_time`, `test_copy_last_week_across_summer_time` |
| Cycles inside their macro cycle, no overlaps, a macro cycle not shortened past its meso cycles | `test_cycles_inside_and_overlapping`, `test_season_cycles` |
| Correlation only from 5 pairs and with variation | `test_correlation_needs_pairs_and_variation` |
| Library: safe Markdown, links only http(s), titles once, ages in order, discipline only with competitions, search, picture made anew and gone with the exercise, used exercises not deleted | `test_exercise_library` |
| A plan stays with its session when the session gets a record; found by slot or record; phases of the settings; free parts need a title | `test_plan_of_a_planned_session_stays_when_it_gets_a_record`, `test_settings_lists` |
| Free plans need times; without the attendance lists only free plans are listed | `test_free_plans_and_plans_without_attendance` |
| A free plan (found only by its id) takes a template and the week before, also a new one with its times; no plan of another group; start and end differ on every save | `test_free_plans_take_templates_and_the_week_before`, `frontend/e2e/app.spec.ts` ("a free time takes a template") |
| What is typed stays while another part of the page is saved (feedback and minutes done while the plan is saved, the plan while feedback or link are saved); unsaved parts are replaced only after asking | `frontend/e2e/app.spec.ts` ("typed input stays …") |
| Texts for coaches and participants in both address forms (server and web app) | `test_errors_follow_the_clubs_address_form`, `test_every_text_has_every_language`, `test_owntexts::test_every_member_facing_text_has_both_forms_or_is_neutral`, `frontend/scripts/check-i18n.mjs`, `frontend/e2e/app.spec.ts` ("… the texts follow the club's address form") |
| Plan on a cancelled session: none new (also in a break), an earlier one keeps but takes no feedback and counts as not held | `test_plan_on_a_cancelled_session` |
| Template copies are deep, replace only when asked, slot template offered, one per slot, inactive exercises still copied, a plan kept as template | `test_templates_and_copies_are_independent` |
| Coach's feedback only from the day on; done minutes kept for kept parts; taken back | `test_coach_feedback_and_done_minutes` |
| Participants: off by default, one answer per device (changeable), no names, address or time stored, device hashed with the plan, shown from the set number, comments sorted, no links, honeypot, rate limit per link and address, link closes, ends after the set days | `test_participants_feedback_is_anonymous_and_limited`, `test_feedback_link_ends_after_the_set_days` |
| Statistics: categories, tags, planned vs done, months, attendance with and without plan, correlation, per coach, period limit | `test_statistics` |
| Coach scope: own groups, days back and ahead, the library with pictures, copying, switched off by the club; only this module on; participants' link | `test_coach_plans_own_groups_within_the_window`, `test_coach_link_with_only_training_on`, `test_coach_participant_link` |
| Deleted coach: "(deleted person)" in plans and statistics; only coaches of the group lead | `test_deleted_coach_stays_as_deleted_person` |
| Deleting a group takes its plans | `test_deleting_a_group_takes_its_plans` |
| The German demo club has German tags and equipment | `test_demo_terms_are_translated` |
| Off by default and refused; audit without texts; every text in every language | `test_off_by_default_and_refused`, `test_audit_without_values`, `test_every_text_has_every_language` |

### Review of the training plan (Fable, 2026-12-21)

Server tests in `test_training_review.py`. Findings 17 (names), 25 (unused code) and 26 (imports) are wording and tidying without a test.

| Finding | Test |
|---|---|
| 1 The participants' link made in the administration leads to the public site | `frontend/e2e/app.spec.ts` ("training plan: …") |
| 2 Titles and template names with ß or umlauts clash (409, no 500), whatever their capitals | `test_2_titles_clash_whatever_their_letters` |
| 3, 29 Category filter and search fold letters; the search knows the shown category names (the same as the web app's) | `test_3_29_31_filter_and_search_fold_letters_and_know_category_names`, `test_29_the_search_knows_the_categories_as_the_web_app_shows_them` |
| 4 Monthly participants' average only from sessions with enough answers | `test_4_the_statistics_keep_ratings_below_the_set_number` |
| 5 No audit entry (time of day) of an anonymous answer | `test_5_sending_an_answer_leaves_no_time_of_day`, `test_registry` (`NOT_AUDITED`) |
| 6 A plan whose weekly time was moved is listed without slot and opens by its id (board and coach) | `test_6_a_plan_whose_weekly_time_moved_opens_by_its_id` |
| 7 Deleting a weekly time keeps the plans of held sessions with them; the statistics stay | `test_7_deleting_a_weekly_time_keeps_plans_with_their_held_sessions` |
| 8 Deleting asks in the page and says what goes along | `frontend/e2e/app.spec.ts` ("training plan: …"), `frontend/src/views/training/review.test.ts` |
| 9 An unsaved plan is left only after asking (back, tabs of both pages) and stays after midnight | `frontend/e2e/app.spec.ts` ("training plan: …", "training with long names …"), `frontend/src/views/training/review.test.ts` |
| 10 Answers from the session's day on and only while it is not cancelled | `test_10_answers_only_from_the_sessions_day_and_while_it_is_held`, `frontend/src/views/training/review.test.ts` |
| 11 The link ends with the last day in the club's time zone | `test_11_the_link_ends_with_the_last_day_of_the_club` |
| 12 Statistics show categories and tags as the club writes them | `test_12_statistics_show_names_as_the_club_writes_them` |
| 13 A whole group, and two, answer from one network; the limit holds per link | `test_13_a_whole_group_answers_from_one_network` |
| 14 Exercise lists are short rows, the picker asks for 12 | `test_14_lists_are_short_and_can_be_limited` |
| 15 Pictures are made smaller in the browser | `frontend/src/views/training/review.test.ts` |
| 16 A plan made meanwhile is not replaced | `test_16_a_plan_made_meanwhile_is_not_replaced` |
| 18 Parts move inside their phase; the phase can be changed | `frontend/src/views/training/review.test.ts` |
| 19 The coach's free time offers only the club's days | `frontend/src/views/training/review.test.ts` |
| 20 A failed exercise search says so | `frontend/src/views/training/review.test.ts` |
| 21 The rating shows the keyboard focus | `frontend/e2e/app.spec.ts` ("training with long names …") |
| 22 Days near year 1 or 9999 are refused (no 500) | `test_22_days_out_of_the_calendar_are_refused` |
| 23 Ended participants' links are deleted | `test_23_ended_participants_links_are_deleted` |
| 24 The device key is not in the readable export | `test_24_the_readable_export_leaves_the_device_key_out` |
| 27, 28, 30 The set number of answers is named; months in the reader's language; whole minutes | `frontend/src/views/training/review.test.ts` |
| 31 Categories no longer in the settings stay in the form and the filter | `frontend/src/views/training/review.test.ts`, `test_3_29_31_…` |

### Privacy notice generator (2026-12-21)

Tests in `test_privacy.py`; rights (tag `privacy`, board only, in `test_decisions_about_roles_hold`), CSRF, audit and "no 500" come from `test_registry.py` (`CORE_TAGS`). Browser: `frontend/e2e/app.spec.ts` ("privacy notice: …", phone and desktop).

| Rule | Test |
|---|---|
| Every module of `modules.MODULES` has a paragraph in both languages (a new module fails until it adds one) | `test_every_module_has_a_paragraph` |
| A module's paragraph appears only while the module is on | `test_a_module_appears_only_when_it_is_on` |
| With every module and answer the notice stays under the terms page's 30,000 characters and carries "template, not legal advice" | `test_everything_on_fits_the_terms_page` |
| Training plan: feedback is described only when the club asks for it, the coach page also with this module alone, plans without names after deleting | `test_the_training_plan_and_its_feedback` |
| The 16 authorities match the questionnaire's states; Bavaria's private sector | `test_authorities_match_the_questionnaire` |
| Answers are text: no link, script, heading, list or emphasis from what the board typed | `test_answers_are_text_never_markdown_or_html` |
| Questionnaire: e-mail format, states, lengths, unknown fields refused; missing answers listed and saving refused (DPO contact, other authority, mail provider when e-mail goes over SMTP) | `test_questionnaire_checks`, `test_the_draft_follows_the_modules_and_settings` |
| The draft follows modules and settings (retention years) | `test_the_draft_follows_the_modules_and_settings` |
| Versions: draft or edited per language, too long refused, line diff, publishing as the next version of the terms page's privacy document, published versions stay, others can be deleted | `test_versions_compare_and_publish` |
| German text only in the club's address form (every module, option and the frame; Sie and Du), the prompt names the form, a saved version keeps its own | `test_the_german_text_keeps_one_address_form`, `test_the_notice_follows_the_clubs_address_form` |
| A published version is what /terms/privacy shows, edited there afterwards it counts as made elsewhere, taken off it is no longer live | `test_the_terms_page_shows_the_published_version` |
| An answer changed while one language is being edited reaches the other language of the saved version; the two newest versions are offered for comparison | `frontend/e2e/app.spec.ts` ("privacy notice: …") |
| The AI prompt holds no member data (names, e-mail, phone, IBAN, street, birth date, department) | `test_the_prompt_holds_no_member_data` |
| The audit log holds no answers or notes | `test_the_audit_log_holds_no_answers` |
| Only the host of the backup's Git address goes into the notice, never user or token | `test_19_the_host_of_the_backup_address` |

#### Review of the privacy notice (2026-12-21)

All in `test_privacy.py`; browser: `frontend/e2e/app.spec.ts` ("privacy notice: …"). Finding 23 and the German name of the document are wording only.

| Finding | Test |
|---|---|
| 1, 12 Retention promised automatic deletion and was silent on what modules keep | `test_1_12_retention_says_what_the_app_does` |
| 2 Own mail server assumed while mail goes through the SMTP provider | `test_2_own_mail_server_only_when_it_really_sends` |
| 3 The relay of the own mail server was no recipient | `test_3_the_relay_of_the_own_mail_server_is_a_recipient` |
| 4 No third countries claimed without asking | `test_4_third_countries_are_asked_for_every_recipient` |
| 5 All bank details called encrypted | `test_5_only_what_is_encrypted_is_called_so` |
| 6, 7 Backups without a key, wrong counts, Git server hidden when pushed by hand | `test_6_7_backups_as_they_are_made` |
| 8 WhatsApp always asserted, e-mail without an account | `test_8_channels_named_are_those_in_use` |
| 9 Unsubscribe link and locked mailboxes are conditional | `test_9_unsubscribing_and_locked_mailboxes` |
| 10 Old sign-ups went only when somebody opened the list | `test_10_old_sign_ups_go_without_anybody_opening_the_portal` |
| 11 Technical part missing without the website module | `test_11_the_public_pages_are_described_whatever_module_they_belong_to` |
| 12 Results "on our website" without a website; consent topics | `test_12_18_consent_topics_and_the_website` |
| 13 Template note and placeholders published | `test_13_published_without_the_note_and_never_with_placeholders`, `test_13_what_counts_as_a_placeholder` |
| 14 Publishing again overwrote the earlier record | `test_14_a_version_is_published_once` |
| 15 Version numbers used twice | `test_15_a_number_is_never_given_twice` |
| 16 Limit: exactly 30,000 characters, hint for a draft too long | `test_versions_compare_and_publish`, `test_16_a_draft_too_long_is_reported` |
| 17 Unsaved answers ignored when saving a version | `frontend/e2e/app.spec.ts` |
| 18 Facts, recipients and authorities untested | `test_18_the_other_facts_follow_their_settings`, `test_18_recipients`, `test_18_the_authority_of_each_state` |
| 19 Host of the Git address (local paths, IPv6) | `test_19_the_host_of_the_backup_address` |
| 20 Backslashes in answers in the middle of a line, heading over two lines | `test_20_answers_read_like_text_in_the_markdown` |
| 21 Raw field names in the message | `test_questionnaire_checks` |
| 22 Comparison follows the language, preview, asking before edits are discarded, a version edited into a new one | `test_22_the_preview_is_the_terms_page_renderer`; `frontend/e2e/app.spec.ts` |
| Found on the way: /terms/… answered 404 with the website on | `test_the_notice_is_no_missing_page_of_the_website` |

### Donations (2026-12-21)

The module's own tests are in `test_donations.py` (and `test_demo::test_the_demo_has_donations_and_a_collective_receipt`); rights (`test_decisions_about_roles_hold`: right `donations` for board and treasurer, administration only), module switch, CSRF, audit and "no 500" come from `test_registry.py` for every command (`MODULE_OF_TAG`). Browser: `frontend/e2e/app.spec.ts` ("donations: …", a receipt with copy, duplicate and cancel on the desktop; every tab with long names, a collective receipt and a bank row booked as donation at 390 px).

| Rule | Test |
|---|---|
| Amounts in German words; notice valid 5 years (exemption) or 3 years (§ 60a AO) to the day, 29 February | `test_amounts_in_german_words`, `test_notice_allows_receipts_five_or_three_years_to_the_day` |
| Missing tax data named; notice not in the future | `test_settings_report_what_is_missing_and_until_when` |
| Notice age checked on the day of issue (exactly 5 years fine, one day older refused, back-dated issue, never in the future or before the donation; § 60a text) | `test_receipt_only_while_the_notice_allows_it` |
| Other currencies: no German receipts, currency locked once donations exist | `test_other_currencies_get_no_german_receipts` |
| In kind: description and origin required, documents tick printed, valuation kept at the donation, never collective, one page | `test_in_kind_donation_needs_description_and_origin_and_ticks_its_documents` |
| Expense waiver: basis, granted before due, earnest, club able, waiver after due and within 3 months / 1 year | `test_expense_waiver_with_its_prerequisites` |
| Money receipt: wording and order of the sample, one A4 page with long names | `test_money_receipt_follows_the_sample_on_one_page` |
| Collective receipt: one calendar year (31.12./01.01.), annex, numbered by year of issue, nothing left twice | `test_collective_receipt_keeps_to_its_calendar_year` |
| Numbering without gaps, certified once (also by trigger), cancel keeps number and copy, re-issue, receipts never deleted or changed | `test_numbering_cancellation_reissue_and_nothing_certified_twice` |
| Duplicate = stored copy marked on every page, counted; not for cancelled receipts | `test_duplicate_is_the_stored_copy_marked` |
| Machine-made only after notification with a signature, only for money | `test_machine_made_receipts_only_for_money` |
| Membership fees refused (by reference; look-alike needs confirmation; no such kind), bank row booked once as donation, payments refuse it, read again, released on delete | `test_membership_fees_are_no_donations_and_bank_rows_become_donations_once` |
| External donors minimal, kept with donations; member donors changed in the member list | `test_external_donors_minimal_and_kept_while_they_have_donations` |
| Deleted member keeps donor record; anonymised (file, name, address) after the retention | `test_deleted_member_keeps_receipts_until_the_retention_then_anonymised` |
| Audit without names or amounts; module off; fee line only with the setting | `test_audit_holds_no_names_or_amounts`, `test_module_off_refuses_and_snapshot_renders_again` |
| Collective receipt: wording and order of the official sample (annex 14: "einen Mitgliedsbeitrag", "oder Ähnliches", annex reference last) | `test_collective_receipt_has_the_wording_and_order_of_the_sample` |
| Receipts on the club's letterhead: footer columns and page number, issuer above the title and never cut, no own footer line (thanks, advertising), one A4 page however long the texts | `test_receipt_on_the_clubs_letterhead_keeps_to_one_page`, `test_letterhead_footer_columns_on_a_receipt` |
| A receipt that cannot fit one page is refused, nothing numbered or stored | `test_receipt_that_cannot_fit_one_page_is_refused` |
| A donation from the bank statement keeps the bank's day, amount and way when edited | `test_membership_fees_are_no_donations_and_bank_rows_become_donations_once` |
| A refused donation with a new external donor does not add the donor twice when saved again | `frontend/e2e/app.spec.ts` ("a refused donation keeps its new donor …") |
| The e2e test read the donations before the save had finished: the form's address ends in `back=/admin/fees/import`, so the wait matched at once (a slowed save shows it) | `frontend/e2e/app.spec.ts` ("donations at 390 px …") |

### Review of the donations (Fable, 2026-12-21)

Backend tests in `test_donations.py`; browser tests in `frontend/e2e/app.spec.ts` ("donations: …", "donations at 390 px …"). Without a test, as nothing changes for the user: 17 (unused texts and fields), 22, 23.

| Finding | Test |
|---|---|
| 1 The § 60a sentence has its own wording ("den Sport"), asked for only with that notice | `test_review_1_the_60a_sentence_has_its_own_wording`, e2e "settings keep what is typed …" |
| 2 A collective receipt within the year ends on the day of issue; a later one starts on 1 January again | `test_review_2_a_collective_receipt_within_the_year_ends_on_the_day_of_issue` |
| 3 Simplified proof up to 300 euros only for payments through a bank | `test_review_3_the_simplified_proof_is_only_for_payments_through_a_bank` |
| 4 No receipt dated before its notice | `test_review_4_no_receipt_dated_before_its_notice` |
| 5 A bank row is a money donation whatever else is sent, also when corrected | `test_review_5_a_bank_row_is_money_whatever_else_is_sent` |
| 6, 7 An anonymised donor is not filled again; the reason of a cancellation goes after the retention | `test_review_6_7_nothing_personal_comes_back_or_stays_after_the_retention` |
| 8 A long word as remittance wraps on the bank statement at 390 px | e2e "donations at 390 px …" |
| 9, 24 Issuing, deleting, a duplicate, removing a donor ask in the page first | e2e "record a donation …", "settings keep what is typed …" (donor) |
| 10, 16 Donors, donations, open donations, receipts and a bank row need a fixed number of queries | `test_review_10_16_lists_need_a_fixed_number_of_queries` |
| 11 Own message for the day the tax office was told; dates emptied by null; removing the signature keeps what is typed | `test_review_11_the_day_the_tax_office_was_told`, e2e "settings keep what is typed …" |
| 12, 20 Senders compared by whole words ("Jo Li", "von Berg", "Müller-Lüdenscheidt"); the suggestion is shown as one | `test_review_12_20_names_are_compared_by_whole_words`, e2e "donations at 390 px …" |
| 13 Only donations in kind open: their value, no "€0.00" | `test_review_13_open_donations_in_kind_show_their_value`, e2e "donations at 390 px …" |
| 14 The daily job of the archive anonymises donations | `test_review_14_the_daily_job_anonymises` |
| 15 The valuation is kept at the donation, not in the receipt's snapshot | `test_review_15_the_receipt_keeps_only_what_it_prints` |
| 18 "1 day left" | e2e "settings keep what is typed …" |
| 19 "fee" only as a word of its own ("Kaffeekasse") | `test_review_19_fee_is_a_word_of_its_own` |
| 21 The reason typed for a cancellation is gone when the box opens again | e2e "record a donation …" |

### Work hours and honours (2026-12-21)

The modules' own tests are in `test_workhours.py` and `test_honours.py`; rights (by name in `test_decisions_about_roles_hold`), module switch, CSRF, audit and "no 500" come from `test_registry.py` for every command (`MODULE_OF_TAG`). Browser: `frontend/e2e/volunteering.spec.ts` (the shift list on a phone through the helper link, the administration's tabs at 390 px and on the desktop). The pure hours helpers: `frontend/src/views/workhours/hours.test.ts`.

| Rule | Test |
|---|---|
| What a member owes: age reached in the year, unknown birth date, fee category (0 and own hours), fee exemption, exemption set by the board (never prorated), begun months of membership (joining on 31 October, leaving on 1 January, left and joined again within the year), not a member in the year | `test_workhours::test_obligation_by_age_category_exemption_and_months` |
| Families together: the child's hours count, the cap, the payer (set, else who owes most), more hours carry nothing over, families apart, accounts without anything left out | `test_families_do_their_hours_together_with_a_cap` |
| Amount rounded half up | `test_amount_is_rounded_half_up` |
| Shifts: places and waiting list, signing up twice, overbooking by the board, fewer places keep everybody, more places and leaving move people up, length over midnight, shifts within the task's days | `test_full_shifts_fill_the_waiting_list_and_move_people_up`, `test_leaving_the_list_moves_the_first_waiting_up` |
| Former members get no shifts | `test_archived_and_former_members_get_no_shifts` |
| Helper link: the family only, the waiting list, cancelling in time and too late, closed tasks, a new link stops the old one; shifts that began | `test_helper_link_signs_up_the_family_and_cancels_in_time`, `test_shifts_that_began_take_no_sign_ups` |
| Nothing that began is offered, a shift later today is not confirmed yet | `test_shifts_that_began_take_no_sign_ups`, `test_a_shift_later_today_is_not_confirmed_yet` |
| Errors of the helper page follow the club's address form; the page's texts in both | `test_the_helper_page_answers_in_the_clubs_address_form`, `check-i18n.mjs`, `frontend/e2e/volunteering.spec.ts` |
| Statement, shift list and assembly list carry the letterhead, the certificate only its name, logo and colour (the member's name once, unnamed signature lines with the day alone) | `test_module_off_refuses_and_the_task_pdf`, `test_honours::test_due_anniversaries_honours_and_the_assembly_list` |
| Helper link limit: 30 changes per 15 minutes, reading goes on, other links unaffected | `test_helper_link_counts_its_changes` |
| Reported hours count once confirmed; future days refused; reporting switched off | `test_reported_hours_count_once_confirmed` |
| The lead confirms once (helper link), not a shift with a lead of its own, taking back removes the hours, the coach link's part, shifts ahead refused | `test_the_lead_confirms_a_shift_once_through_the_helper_and_the_coach_link` |
| Closing: year boundary (31 December, 1 January), the running year refused, stale balances refused, fees module needed, claims to the family's payer once, second close refused, nothing booked into a closed year, statement PDF and Excel, opening again only while no fee run charged the claims | `test_closing_a_year_makes_further_claims_once` |
| A shift over midnight on 31 December counts for that year; its confirmation is fixed once the year is closed | `test_a_closed_year_keeps_hours_its_confirmations_cannot_change` |
| Archiving takes a member off shifts ahead and out of the lists; deleting removes the hours and the name in a closed year, the helper link stops | `test_archiving_and_deleting_a_member` |
| Module off (administration and link); the shift list as PDF | `test_module_off_refuses_and_the_task_pdf` |
| The membership role books but does not close; the treasurer has no access | `test_membership_role_books_but_does_not_charge` |
| Anniversaries over every membership: breaks move the day, a break after it does not, the membership must run, joined on 29 February, years on a day | `test_honours::test_anniversaries_count_every_membership_and_move_by_breaks` |
| Round, yearly and leap-day birthdays | `test_birthdays_round_yearly_and_on_leap_days` |
| Due list with suggestion, an anniversary honoured once, years needed, used kinds kept, certificate text with placeholders (unknown refused), the assembly list (PDF, Excel), honours go with a deleted member | `test_due_anniversaries_honours_and_the_assembly_list` |
| An anniversary after a break is listed on its day in its year only | `test_an_anniversary_after_a_break_is_listed_in_its_year` |
| Birthdays for the board only, 29 February on 28 February, the consent topic from the template | `test_birthdays_are_the_boards_and_consent_decides_publishing` |
| Honorary membership exempts from fees only with the right "fees" and a kind that offers it | `test_honorary_membership_exempts_from_fees_with_the_right` |

### Review of work hours and honours (Fable, 2026-12-22)

Server tests in `test_volunteering_review.py`, browser tests in `frontend/e2e/volunteering.spec.ts`.

| Finding | Test |
|---|---|
| 1 The statement of a closed year keeps the family: people, hours, limit; somebody deleted since without the name, their sum stays | `test_1_the_statement_of_a_closed_year_keeps_the_family` |
| 2 Statements of accounts whose payer is no member, or was deleted since (by the account's key) | `test_2_statements_of_accounts_whose_payer_is_no_member_or_deleted` |
| 3 The certificate fits the occasion (anniversary, birthday, other with and without a reason); the club's own text per occasion, `{years}` refused for other occasions | `test_3_the_certificate_fits_the_occasion` |
| 4 Shifts (times, own lead), booked hours and honours are changed in the web app; the sign-up stays, the counted hours follow | `test_4_a_shift_moves_with_its_sign_ups`, `volunteering.spec.ts` ("the board changes shifts, hours and honours") |
| 5 Deleting a shift, hours or an exemption asks first, in the page | `volunteering.spec.ts` (same test) |
| 6 Last year stays on the helper page until it is closed | `test_6_last_years_hours_stay_on_the_page_until_it_is_closed`, `volunteering.spec.ts` |
| 7 No hours for days before the membership: report, confirmation, moved day | `test_7_no_hours_for_days_before_the_membership` |
| 8 A closed year in words for members (report, the lead's confirmation) | `test_8_members_read_a_closed_year_in_their_words`, `test_8_the_lead_too` |
| 9 Families apart: an account per person, no sentence about the family | `test_9_apart_everybody_of_a_family_has_an_account_of_their_own`, `volunteering.spec.ts` |
| 10 The helper page loads one family's members, not the club's | `test_10_the_helper_page_reads_one_family_not_the_club` |
| 11 A sign-up is cancelled also when the task takes none any more | `volunteering.spec.ts` ("the helper page: cancelling when the task is closed") |
| 12 Archived members are named nowhere: assembly list, certificate, exemptions, sign-ups, leads | `test_12_archived_members_are_named_nowhere` |
| 13 A closed year keeps its currency (statement, CSV) | `test_13_a_closed_year_keeps_its_currency` |
| 14 The audit log names the year | `test_14_the_audit_log_names_the_year` |
| 15 Archived or deleted: places on shifts not begun go to the first one waiting, also later today; a settled sign-up does not hold the archive back | `test_15_somebody_who_goes_frees_their_place`, `test_15_a_settled_sign_up_does_not_hold_the_archive_back` |
| 16 Nobody moves up once a shift has begun; a confirmed shift keeps day and times; a new day needs everybody signed up to be a member | `test_16_a_begun_or_confirmed_shift` |
| 17 The waiting list is left until the shift begins | `test_17_the_waiting_list_is_left_until_the_shift_begins` |
| 18 A birthday shows its honour and is honoured once | `test_18_a_birthday_is_honoured_once`, `volunteering.spec.ts` |
| 19 The fee exemption goes through `member_fee_update` (audit log) | `test_19_the_fee_exemption_is_a_change_of_the_fee_record` |
| 20 The link of somebody who left is "former" | `test_20_the_link_of_someone_who_left_is_not_active` |
| 21 The demo has confirmed hours in January too | `test_21_the_demo_has_confirmed_hours_in_january_too` |
| 22 The closing day is the club's day | `test_22_the_closing_day_is_the_clubs` |
| 23 Other occasions have no years | `test_23_other_occasions_have_no_years` |
| 24, 25, 26 Unused code, indentation, fewer queries | no test of their own |
| 27 No internal number in a member's message | `test_27_no_internal_number_for_members` |
| 28 The Excel file holds numbers | `test_28_the_excel_file_holds_numbers` |
| 29 `minutes: null` is the length of the shift | `test_29_null_minutes_are_the_length_of_the_shift`, `hours.test.ts` |
| 30 At most 50 reports per member wait; the thanks belong to the last report | `test_30_reports_waiting_for_the_club_are_limited`, `volunteering.spec.ts` |

### Review of the assemblies (Fable, 2026-12-21)

Python tests in `test_assembly_review.py`, web app in `frontend/src/views/assembly/review.test.ts` (vitest) and
`frontend/e2e/app.spec.ts` ("assemblies: …", at phone size and on the desktop). Findings 22, 24, 26 and 27 are texts and
style (24 and 25 have a test of the wording).

| Finding | Test |
|---|---|
| 1 The rules, the body's name and the office's name are fixed at opening; "invited in time" stays so | `test_1_the_rules_of_a_meeting_are_fixed_when_it_opens`, `test_1_an_invitation_in_time_stays_in_time` |
| 2 The invitation (e-mail, its PDF, letter) holds the items' texts and motions | `test_2_the_invitation_holds_the_items_text_and_the_motion` |
| 3 Majority and abstentions are fixed once voted | `test_3_the_majority_is_fixed_once_voted` |
| 4 Votes above those present refused also with nobody checked in; no quorum: only confirmed; votes present given by hand | `test_4_votes_need_votes_present_and_the_quorum`; vitest "warns of a missing quorum …"; e2e "check-in with a proxy, a vote, signed minutes" |
| 5 Minutes and votes send only what was edited | vitest "the minutes send only what was changed here", `test_5_the_minutes_change_only_the_fields_sent` |
| 6 Minutes to guardians, opted-out people named, a second time only confirmed | `test_6_minutes_go_to_guardians_once_and_opted_out_are_named`; vitest "asks before the minutes go out a second time" |
| 7 Letters rendered without the write lock, only new ones, none of a cancelled meeting | `test_7_letters_once_and_rendered_without_the_write_lock`; e2e "agenda, motion and letters …" |
| 8 Who is no longer entitled can leave or be taken off | `test_8_who_is_no_longer_entitled_can_be_taken_off_the_list`; vitest "takes the counts from the check-in …" |
| 9 Applying checks member, start and whose term ends | `test_9_applying_looks_at_the_member_the_start_and_who_makes_room`; vitest "lets the board choose whose term ends" |
| 10 Terms corrected, ended ones kept, an end taken back, the election applied again | `test_10_terms_are_corrected_without_losing_history`; e2e "a cancelled meeting's letters, holders corrected …" |
| 11 Red buttons ask first, in the page | vitest "asks before an item with a result goes"; e2e "agenda, motion and letters …" |
| 12 A tap reads the members once and the meeting not at all | `test_12_a_tap_reads_the_members_once`; e2e "check-in with a proxy, a vote, signed minutes" |
| 13 Attachments fit a 10 MB mail and are read once per meeting | `test_13_attachments_fit_a_mail_and_are_read_once` |
| 14 The website's summary shows typed names as typed (resolutions are Markdown since 2026-12-23) | `test_14_the_summary_shows_typed_names_as_typed_and_resolutions_as_written` |
| 15 A change of the statutes starts with three quarters | vitest "a change of the statutes needs three quarters" |
| 16 A motion's member can be taken off; archived members refused | `test_16_a_motions_member_can_be_taken_off`; vitest "a name typed takes the member of a motion off" |
| 17 One successor settles one expiring term | `test_17_a_successor_settles_one_expiring_term` |
| 18 A further ballot between those tied, the first kept with votes present and ballots | `test_18_a_further_ballot_between_those_tied`; vitest "offers the further ballot between those tied …" |
| 19 Moved: old invitations kept, the new one says what it replaces; cancelled: those invited are told | `test_19_a_moved_meeting_says_so`, `test_19_those_invited_are_told_of_a_cancellation`; e2e "a cancelled meeting's letters …" |
| 20 One address helper with the country; letters without an address counted; a refused file says why | `test_20_letters_without_an_address_and_reasons_of_refused_files` |
| 21 "Invite again" reaches those whose e-mail failed; a guardian deleted since | `test_21_invite_again_reaches_those_whose_mail_failed` |
| 23 Refusals without a test; every changing command is classified as taking the signature back or not | `test_23_refusals_no_test_covered`, `test_assembly::test_any_change_of_the_minutes_takes_the_first_signature_back` |
| 24, 25 Salutation and closing of the letter, one row "Outcome" per vote | `test_24_25_wording_of_letters_and_minutes` |
| 28 The list of meetings loads the settings once | `test_28_the_list_loads_the_settings_once` |
| 29 A term that never began leaves no history | `test_29_a_term_that_never_began_leaves_no_history` |
| 30 Holidays of the state every year, own days as dates | `test_30_holidays_of_the_state_count_every_year`; vitest "takes the state's holidays and own days as dates" |
| 31 File buttons by keyboard, no switched-off body for a new meeting | vitest "reaches the file buttons with the keyboard", "offers no switched-off body for a new meeting" |
| 32 A guest leaves without a name sent | `test_32_a_guest_leaves_without_a_name` |

Found when merging (2026-12-22):

| Finding | Test |
|---|---|
| Several seats: who is elected already stood in the further ballot with the old votes (they counted against the others in a majority of the votes cast; left out, the seat was lost) | `test_who_is_elected_does_not_stand_in_a_further_ballot`; vitest "offers the further ballot between those tied …", "a further ballot ticked in the form …" |
| *Take back* of an election answered "votes: Field required" | `test_who_is_elected_does_not_stand_in_a_further_ballot` |
| A second body or office with the same name and an umlaut ("Öffentlichkeit") ended in a 500 | `test_the_same_name_with_an_umlaut_is_one_body_and_one_office` |

### Halls and inventory (2026-12-21)

The module's own tests are in `test_facilities.py` (pure rules without a database at the top, then through the API, the coach's link and the public site); rights, module switch, CSRF, audit and "no 500" come from `test_registry.py` for every command (`MODULE_OF_TAG`, `test_decisions_about_roles_hold`: right `facilities` for the board and the role "facilities" only; `facility_booking_check` in `NOT_AUDITED`). Browser: `frontend/e2e/app.spec.ts` ("halls: …" at phone size and on the desktop, "halls on the coach's phone") and the halls' pages in the sideways-scrolling test.

| Rule | Test |
|---|---|
| Parts overlap by the plain parts they take up (hall and third, two thirds and their third; not two thirds side by side); parts follow the hall's hours | `test_parts_overlap_by_what_they_take_up`, through the API `test_conflicts_between_parts_of_a_hall` |
| Days of single, weekly and fortnightly bookings, windows keep the rhythm, skipped days | `test_days_of_single_weekly_and_fortnightly_bookings` |
| Times overlap (back to back is fine, past midnight), opening hours with a break, closed weekdays, invalid hours | `test_times_and_opening_hours` |
| Conflicts refused unless allowed; the check lists them; the occupancy marks both and shows only overlapping facilities | `test_conflicts_between_parts_of_a_hall` |
| Trainings from the attendance plan by place text (case-insensitive) or link; the link frees other thirds; place text kept; none with attendance off; matching once | `test_trainings_come_from_the_attendance_plan_by_place_or_link`, `test_schedules_matched_once_by_their_place_text` |
| Weekly booking across the change to summer time: same local time, UTC moves; school holidays of the club's state only close facilities marked so; left out or listed as conflicts; a day taken out | `test_recurring_booking_over_summer_time_and_school_holidays` |
| Calendar link: escaping, folding to 75 octets, whole-day closures, a new link stops the old, stopping ends it | `test_recurring_booking_over_summer_time_and_school_holidays` |
| Closures of a part close the hall's bookings, closures for all, outside opening hours, bad input (hours, parts of parts, spans), span limits, deleting a facility in use | `test_closures_and_opening_hours` |
| Coach requests: own groups only, window, check, approval refused on conflict, decline with reason, approved request occupies, withdraw only own open ones, switched off by the setting | `test_coach_requests_and_their_approval` |
| Coach link with only the halls on; attendance stays closed | `test_coach_link_with_only_the_halls_on` |
| Website: only with the website on and facilities marked public; no titles or renters; public feed "Occupied"; other facilities 404 | `test_public_occupancy_shows_no_names` |
| Lending: availability, default due day, one borrower, overdue, quantity not below what is lent, return with missing pieces and damage, single items damaged/repaired/lost, former members refused | `test_lending_due_overdue_and_losses` |
| Reminders of overdue items by e-mail (needs messages), counted, nothing left after return | `test_reminders_of_items_overdue_by_e_mail` |
| Inventory and key lists as XLSX, CSV (defused) and PDF, fetched once | `test_inventory_and_key_lists_as_files` |
| Keys: signature required (a dot is none), typed name allowed, one holder at a time, receipt PDF with deposit, lost keys not issued until active again, unique numbers | `test_keys_issued_and_returned_with_signatures` |
| Member leaving with a key: listed and counted, reminded by e-mail, final deletion refused while the key is out, afterwards "(deleted person)" without signatures, lendings kept | `test_member_who_leaves_with_a_key` |
| Archived holder stays on the list to collect | `test_archived_holder_stays_on_the_list` |
| A change of the club's currency converts item values, usual deposits (keys, setting) and the deposits of issues; same digits change nothing | `test_currency_change_converts_values_and_deposits` |
| Amounts have one limit; one grown above it by a currency change can be saved unchanged, not raised | `test_amounts_grown_by_a_currency_change_can_be_saved_unchanged` |
| Lists and key receipt with the club's letterhead, footer columns and page numbers | `test_lists_and_receipt_carry_the_letterhead` |
| Reminders and errors on the coach's link in the club's form (Sie/Du) | `test_the_club_s_address_form_in_reminders_and_on_the_coach_s_link`, `test_owntexts::test_every_member_facing_text_has_both_forms_or_is_neutral` |
| Screenshots at 390 px and desktop: the open tab is in sight, the settings do not say "Saved" on opening, days of the month stand at the left edge of their cell | `frontend/e2e/app.spec.ts` ("halls: a booking with a conflict of thirds …") |
| A key cannot be lost before it was handed out | `test_key_lost_before_it_was_handed_out_is_refused` |
| Module off; audit without values; every text in every language, informal German without "Sie" | `test_module_off`, `test_audit_without_values`, `test_every_text_has_every_language` |
| Demo: hall in thirds, trainings found, match, request, overdue item, keys issued and lost | `test_demo::test_the_demo_has_halls_with_bookings_inventory_and_keys` |

### Review of halls and inventory (Fable, 2026-12-22)

Server tests in `test_facilities_review.py`, the forms in `frontend/src/views/facilities/forms.test.ts`, the page in `frontend/e2e/app.spec.ts` ("halls: what is there can be changed …" at phone size and on the desktop, called *halls, changing* below). Findings 20, 26 and 27 (guide and button texts), 30 and 35 (wording), 33 (public names in `homepage/ics.py`) and 34 (theme colours) are without a test of their own.

| Finding | Test |
|---|---|
| 1, 2, 3 Changing a booking, an item, a facility in the page sends only fields the server knows | *halls, changing*; `forms.test.ts` ("sends only the fields the server knows …") |
| 4 An emptied deposit is none, a deposit left out is the key's usual one; the receipt too | `test_4_no_deposit_is_not_the_usual_deposit`, *halls, changing* |
| 5 The calendar link leads to the public address, without the administration's port | *halls, changing* |
| 6 Feeds: no conflicts worked out, a stamp that does not follow the clock (304), kept for minutes; who may read is checked every time | `test_6_feeds_are_cheap_and_answer_304`, `test_6_a_feed_s_stamp_does_not_follow_the_clock` |
| 7 A public part is occupied when its hall is, a public hall when a part switched off is; no other name | `test_7_a_public_part_is_occupied_with_its_hall`, `test_7_a_part_switched_off_still_occupies_its_public_hall` |
| 8 Only who got an e-mail counts as reminded (items and keys) | `test_8_only_who_got_an_e_mail_counts_as_reminded` |
| 9 The last day of a coach's request lies within the days ahead too | `test_9_a_coach_s_request_ends_within_the_window` |
| 10 A coach's single request sends no last day; every day of a booking is shown | `forms.test.ts` |
| 11 A part that another spans does not leave its hall | `test_11_a_part_others_span_does_not_leave_its_hall` |
| 12 A closure is one entry (hall, all facilities, feed, website) | `test_12_a_closure_is_shown_once` |
| 13 A new key starts with the usual deposit | `test_13_the_keys_name_the_usual_deposit`, *halls, changing* |
| 14 Text that is no amount is refused with a message, not saved as empty | `forms.test.ts` ("tells an amount left out …"), *halls, changing* |
| 15 A single item not given back is lost | `test_15_a_single_item_not_given_back_is_lost`, *halls, changing* |
| 16, 17 Red buttons ask in the page; items and keys can be deleted there | *halls, changing* |
| 18 What is declined or cancelled is not cancelled again and loses no days | `test_18_what_ended_is_not_cancelled_again` |
| 19 Coach links on the halls' page when attendance is off | `frontend/e2e/app.spec.ts` ("halls alone: …") |
| 21 The receipt of a lost key says so | `test_21_the_receipt_of_a_lost_key_says_so` |
| 22 Days in the key list like in the other lists | `test_22_the_key_list_writes_days_like_the_others` |
| 23 A facility not in use takes no new bookings, its calendar link rests | `test_23_a_facility_not_in_use_takes_no_new_bookings` |
| 24, 25 No days ahead for lending, returning, losing; its own text for a day before the hand-out | `test_24_25_days_ahead_or_before_the_hand_out_are_refused` |
| 28 No leading dot before the deposit | *halls, changing* |
| 29 Two slots that meet are one conflict | `forms.test.ts` ("counts two slots …") |
| 31 The days taken out are asked for once per list | `test_31_the_list_of_bookings_asks_once_for_the_days_taken_out` |
| 32 A second opening window is kept and can be added | `forms.test.ts` ("keeps every opening window …"), *halls, changing* |
| 36 The website asks once for its first week | `test_36_the_website_s_first_answer_holds_the_first_facility`, `frontend/e2e/app.spec.ts` ("halls on the website: …") |
| 37 A withdrawn request says when | `test_37_a_withdrawn_request_says_when` |

Found when merging (2026-12-22), tests in `test_facilities_review.py`:

| Finding | Test |
|---|---|
| A key "k1" beside "K1" ended in a 500; an item's number with an umlaut was not found taken | `test_the_same_number_in_other_letters_is_refused` |
| Name, contact and note of external renters were kept for ever (bookings are only cancelled) | `test_renters_are_forgotten_after_the_retention` |

### Qualifications (2026-12-21)

The module's own tests are in `test_qualifications.py` (pure rules without a database at the top, then through the API, the coach's link and the daily job); rights, module switch, CSRF, audit and "no 500" come from `test_registry.py` for every command (`MODULE_OF_TAG`, `test_decisions_about_roles_hold`), plus "no 500" with the module on (`test_no_command_fails_with_the_module_on`). Demo: `test_demo::test_the_demo_has_qualifications_with_an_expiring_licence_and_a_certificate_due`. Browser: `frontend/e2e/app.spec.ts` ("qualifications: …" at 390 px and on the desktop, and the coach's phone).

| Rule | Test |
|---|---|
| Validity to the day before, 29 February, unlimited | `test_validity_runs_to_the_day_before_and_leap_days` |
| Traffic lights: amber from the days ahead to the last valid day, red the day after, 0 days ahead | `test_traffic_light_boundaries`, through the API `test_record_expiry_boundary_through_the_api` |
| Renewal in time continues from the previous end, late from the renewal day; renewed once; history; deleting a renewal | `test_renewal_in_time_continues_late_starts_anew`, `test_records_default_validity_renewals_and_history` |
| Certificate: five years from issue, at most three months old when shown (month ends), settings | `test_certificate_interval_and_greatest_age`, `test_certificate_notes_follow_the_law`, `test_certificate_due_after_five_years_and_sooner_by_setting` |
| Only § 72a (5) data: no content field, no file; relevant entries red | `test_certificate_notes_follow_the_law` |
| Minors by age today (18th birthday, 29 February), former participants do not count | `test_minors_by_age_today`, `test_minors_group_by_age_on_today` |
| Who needs what: per role, strongest, self-declaration, by hand | `test_who_needs_what`, `test_requirements_from_groups_settings_and_by_hand` |
| Lead check: warn (asks, passes), block (refused, also on create), adults and existing leads never, valid vs expired certificate, off and module off | `test_lead_check_warns_or_blocks_new_leads_of_minors_groups` |
| Reminders once per item, due day, stage and audience; none without a mail server (and nothing marked); digest scoped by right; renewal starts anew, renewed reminder withdrawn; settings off | `test_reminders_once_per_item_and_period` |
| Daily job: notes deleted six months (setting) after the last activity, never-active ones after being seen, set-by-hand kept; at most six months | `test_daily_job_runs_reminders_and_retention` |
| Certificate data only for board and child protection (membership role, token, treasurer) | `test_certificate_data_only_for_board_and_child_protection` |
| Scans: photos made anew, PDFs kept byte for byte, active/encrypted/SVG/appended refused, encrypted at rest, audited download, removed | `test_scans_are_checked_stored_encrypted_downloaded_with_audit_and_removed` |
| Coach link: own records and proof only, with only this module on, module off | `test_coach_link_shows_only_the_own_qualifications` |
| Coach payments show valid coaching licences only, and none with the module off | `test_coach_payments_show_valid_coaching_licences` |
| Final deletion removes records, scans (files too), notes | `test_deleting_a_member_for_good_deletes_scans_and_certificate_notes` |
| Letter (§ 30a (2) BZRG), free-of-charge request or not, invitation day, audited | `test_invitation_letter_as_pdf_notes_the_day` |
| Kinds shipped once in the caller's language, used ones only switched off | `test_kinds_shipped_once_in_the_callers_language_and_used_ones_stay` |
| A licence renewed early ends at most its years and 92 days after the renewal (DOSB) | `test_renewal_in_time_continues_late_starts_anew`, `test_records_default_validity_renewals_and_history` |
| Certificate notes go after leaving the club (group still named, set by hand) and with the module off | `test_certificate_notes_go_after_leaving_the_club_and_with_the_module_off` |
| Reminders nobody would get are not marked; certificate lines wait for somebody who may read them | `test_reminders_are_not_marked_when_nobody_gets_them` |
| Reminder names the proof that runs out (certificate or self-declaration), the months of the setting, and is withdrawn once renewed | `test_reminder_names_the_proof_and_is_withdrawn_once_renewed` |
| Deleting a renewal in the middle links the history | `test_deleting_one_in_the_middle_keeps_the_history_linked` |
| Letter with the club's letterhead, address field for window envelopes, notes deleted at once with 0 months | `test_invitation_letter_as_pdf_notes_the_day` |
| Audit without numbers, notes, names; texts in every language and both German forms where people are addressed | `test_audit_without_values`, `test_every_text_has_every_language_and_both_german_forms_where_it_addresses_people` |

### Review of the qualifications (Fable, 2026-12-22)

Backend tests in `test_qualifications.py`, unit tests of the web app in `src/views/qualifications/types.test.ts`, browser tests in `frontend/e2e/app.spec.ts`. Findings 13 (theme colours), 14 (guide) and 18 (imports) are style or documentation only.

| Finding | Test |
|---|---|
| 1 "Refuse" holds when the role of an existing group row changes | `test_review_1_a_participant_made_coach_in_the_same_group_is_refused_too` |
| 2 "Übung" and "übung" are the same kind, and no server error | `test_review_2_kinds_differ_by_more_than_the_case_of_an_umlaut` |
| 3 The fresh certificate note of somebody coming back stays; notes of the earlier activity go | `test_review_3_a_fresh_note_of_somebody_coming_back_stays` |
| 4 The usual kinds are recognised in every language | `test_review_4_usual_kinds_are_known_in_every_language` |
| 5 A changed record keeps its kind and the order of days in a history of renewals | `test_review_5_a_changed_record_still_fits_its_history` |
| 6, 7 The digest does not call administrators members; the German subject fits every noun | `test_review_6_7_the_digest_is_no_members_mail_and_the_subject_fits_every_noun` |
| 8 The warning and the dashboard name the proof that is needed or held | `test_review_8_19_the_answers_name_the_proof_and_the_greatest_age`, `types.test.ts`, browser "the member page warns …" |
| 9 A reminder with an old valid-until day is withdrawn | `test_review_9_a_reminder_with_an_old_last_day_is_withdrawn` |
| 10 Records of archived members cannot be deleted | `test_review_10_records_of_archived_members_are_read_only` |
| 11 The scan of an archived person can be opened | browser "an archived person's scan opens, nothing else" |
| 12 The letter for the registration office is always German | `test_review_12_the_letter_is_german_whatever_the_languages_are` |
| 15 Days at the end of the calendar are answered, not a server error | `test_review_15_days_at_the_end_of_the_calendar` |
| 16 One question for the led groups per coach request | `test_review_16_the_coach_link_asks_for_the_led_groups_once` |
| 17 The digest asks the same number of questions whatever its length | `test_review_17_the_digest_asks_the_same_whatever_its_length` |
| 19 Greatest age from the setting, only for a certificate; "Received by" for a self-declaration | `test_review_8_19_the_answers_name_the_proof_and_the_greatest_age`, browser "the member page warns …" |
| 20 `?person=abc` is nobody | `types.test.ts` |
| 21 A licence without the coaching tick is marked | `types.test.ts` |
| For the owner: the coach link does not say "relevant entries" | `test_review_the_coach_link_never_says_relevant_entries` |

Found when merging (2026-12-22):

| Finding | Test |
|---|---|
| Certificate notes went on the day after the six months of § 72a (5), at month ends too | `test_notes_go_on_the_last_day_of_the_six_months_not_after_it` |
| Privacy notice: what is noted of a certificate, never the certificate, how long (setting) | `test_police_certificates_are_named_with_what_is_noted_and_how_long` in `test_privacy.py` |
| One more click deleted a kind of qualification without asking | browser "a kind of qualification is deleted only after the question" |

### First real start of the stacks (2026-12-22)

The three stacks ran with real containers (Caddy 2, Stalwart 1.3.2); the fake Stalwart now behaves like the real one
where they differed.

| Finding | Test |
|---|---|
| Caddy could not start: the app had taken its fixed address; the gateway lay among the automatic addresses | `test_stacks::test_nobody_takes_caddys_fixed_address` |
| The mail server's network and the demo's had the same default | `test_stacks::test_the_networks_do_not_collide` |
| "app" could mean the address on the mail network, where Caddy is not trusted | `test_stacks::test_caddy_reaches_the_app_through_the_edge_network_only` |
| HTTP/3 announced though no UDP port is published | `test_stacks::test_caddy_offers_only_what_is_published` |
| `up -d` leaves Caddy running with its old Caddyfile | `test_stacks::test_an_update_makes_new_containers` |
| The mail container ran with more rights than it needs | `test_stacks::test_every_container_is_hardened` |
| Expressions come back with an empty `match`, scripts without the last line break: the sender check was taken for one set by hand, lists stayed away, every sync changed the script again | `test_mailserver::test_sync_creates_everything_reloads_and_is_idempotent` |
| `list+x@` went past the list's sender check | `test_mailserver::test_list_script_rules` |
| Vereinsheim's own account could neither make mailboxes nor reload the settings | `test_mailserver::test_own_api_account_replaces_the_recovery_admin`, `test_own_account_gets_new_rights_through_the_recovery_admin` |
| The relay's password went to a server with a wrong certificate at the second try | `test_mailserver::test_relay_password_only_over_a_checked_connection` |
| Certificates never managed when only the provider had been made | `test_mailserver::test_certificates_are_managed_also_when_only_the_provider_was_made` |
| A password the mail server finds too easy: its English words with "502" | `test_mailserver::test_password_link` |
| Messages to more than ten people stopped at the 11th (ten per connection) | `test_messages::test_a_server_that_takes_few_messages_per_connection` |

### Review of the stacks and the mail server (Fable, 2026-12-22)

Tried with the real containers as well: the update of an installation made by the version before (network, mail server
account), the relay on port 465 with a wrong and an accepted certificate, and all browser tests against the image behind
Caddy (`E2E_URL`, read-only containers). Without a test, as nothing changes for the user: 10, 11, 14, 15 (texts).

| Finding | Test |
|---|---|
| 1 An own account with the rights of an older version: named with its remedy in the overview, the sync and the errors; addresses still follow | `test_mailserver::test_an_older_own_account_says_what_to_do` |
| 2 The relay only together with its encryption rule; a way chosen by hand keeps its encryption | `test_mailserver::test_relay_and_its_encryption_are_one_decision` |
| 3 The strategy waits for route and TLS rule, removing waits for the strategy | `test_mailserver::test_the_relay_is_used_only_when_route_and_encryption_are_there` |
| 4 The limit per connection answered at MAIL FROM, RCPT or DATA | `test_messages::test_a_server_that_takes_few_messages_per_connection` |
| 5, 6 Every update and step back makes new containers (Caddyfile, Caddy's fixed address) | `test_stacks::test_an_update_makes_new_containers` |
| 7 The recovery administrator goes with the line in `.env`, no file is edited | `test_stacks::test_the_recovery_administrator_goes_without_editing_a_file` |
| 8 "Make own account" names the access that was refused | `test_mailserver::test_making_the_account_names_the_access_that_was_refused` |
| 9 The password page names the upper limit | `test_mailserver::test_password_link`, `frontend/e2e/app.spec.ts` ("the mailbox password page …") |
| 12 The relay's encryption has a name of its own in the sync list | `test_mailserver::test_relay_and_its_encryption_are_one_decision` |
| 13 The server's role ids read from an object or a list | `test_mailserver::test_wire_encoding` |
| Outside the diff: Caddy read-only; the demo's Caddy without the data key | `test_stacks::test_every_container_is_hardened`, `test_the_demos_caddy_does_not_get_the_key` |

### Final review of the whole (Fable, 2026-12-22)

Three reviews (a: the fixes of SEPA, training plan, privacy notice, donations; b: work hours, honours, assemblies, halls,
qualifications; c: the stacks and the modules together). Of c only 2, 3, 4, 12 and 13 are listed here.

| Finding | Test |
|---|---|
| a 1 `/feedback` and `/helper` answered 404 with the website on; every page of `router.ts` is one of the app's | `test_homepage::test_every_page_of_the_app_answers_beside_the_website` |
| a 2 A signature day emptied and corrected no longer blocks a new mandate | `test_amendments::test_final_a2_a_corrected_signature_day_leaves_nothing_behind` |
| a 3, 6 Privacy notice: members' donations stay with the member; "attendance not sent" only with the attendance lists | `test_privacy::test_final_a3_a6_members_donations_and_the_coachs_device` |
| a 4 Brackets in the board's own text do not block publishing | `test_privacy::test_final_a4_brackets_in_the_boards_own_notes_do_not_block_publishing`, `test_13_what_counts_as_a_placeholder` |
| a 5 The import's preview knows earlier references and those of final runs | `test_amendments::test_final_a5_the_imports_preview_knows_references_used_before` |
| b 1 An open further ballot: the minutes name whom the earlier one elected, the term can be made | `test_assembly_review::test_final_b1_b2_an_open_further_ballot_and_a_term_made_again` |
| b 2 A term made again brings nobody back whose own has ended, and ends nobody who took that seat | the same |
| b 3, c 12 No hash, token or secret in the readable export | `test_backup::test_final_b3_c12_no_hash_or_secret_in_the_export` |
| b 4 The error names `{years}` with single braces | `test_volunteering_review::test_3_the_certificate_fits_the_occasion` |
| b 5 A closed year names no archived former member (page, statement, export) | `test_volunteering_review::test_final_b5_a_closed_year_names_no_archived_former_member` |
| b 6 The day in the error follows the language | `test_qualifications::test_review_5_a_changed_record_still_fits_its_history` |
| b 7 Hours in the Excel file add up to the app's sums | `test_volunteering_review::test_final_b7_the_sheets_hours_add_up` |
| c 2 A failing daily hook stops no other and takes nothing back; the board sees it on the start page | `test_archive::test_final_c2_a_failing_daily_hook_stops_no_other_and_is_shown`, browser "the start page tells the board …" |
| c 3 The message log forgets a deleted member wherever a module wrote the name | `test_archive::test_final_c3_the_log_forgets_every_place_of_the_name`; `conftest._names_have_their_ids` checks every message any test sends |
| c 4 A database of an earlier state without migration: refused at the start and on the command line with what to do; the demo starts anew | `test_backup::test_final_c4_a_database_with_gaps_is_refused_at_the_start`, `test_demo::test_the_demo_of_an_earlier_state_is_made_anew` |
| c 4 A backup of such a state: refused when tested and restored | `test_backup::test_final_c4_a_backup_of_an_earlier_state_is_refused` |
| c 13 A step left out of the mail sync is explained in the reader's language | `test_mailserver::test_the_relay_is_used_only_when_route_and_encryption_are_there` |
| Found on the way: the hooks of all modules were lost for the later tests of a process that began with `test_archive.py` | fixture `no_extra_hooks` in `test_archive.py` |

### Final review C (Fable, 2026-12-22): menu, first page, coach page, texts

| Finding | Test |
|---|---|
| 5 The menu with every module: one row on every width, every page reachable, keyboard, Escape, focus; a small club without groups | `frontend/e2e/menu.spec.ts` ("the menu with every module …", "the menu of a small club …"), `frontend/src/menu.test.ts` ("the menu") |
| 7 Accounts start on a page they can use (right and module; role homepage) | `frontend/src/menu.test.ts` ("the first page"), `frontend/e2e/menu.spec.ts` ("accounts with one role …") |
| 8 A switched-off module named as in the settings; every module has a name there (the training plan had none) | `frontend/src/menu.test.ts` ("names a switched-off module …", "asks for the same right …"), `frontend/e2e/menu.spec.ts` ("accounts with one role …") |
| Found on the way: a member with a very long name pushed the member list wider than the phone | `frontend/e2e/menu.spec.ts` ("the menu with every module on a phone …") |
| 9, 10 The coach's sections all in sight at 390 px, sessions from the left | `frontend/e2e/menu.spec.ts` ("the coach's page with every module …") |
| 11 Only the chosen language's texts are loaded, English for a missing text, du over Sie; size of the first load | `frontend/src/i18n.test.ts`, `frontend/e2e/menu.spec.ts` ("a visitor loads …"), `frontend/scripts/check-bundle.mjs` (part of `npm run build`) |

### Final review C, finding 6: one way of asking (Fable, 2026-12-22)

| Finding | Test |
|---|---|
| Browser dialogs in 26 files: refused in all of `frontend/src` but for the guard on unsaved input | vitest `confirm.test.ts` "nowhere with the browser's dialog …"; any dialog fails a browser test |
| The question takes the focus, Escape cancels, the focus goes back to the button | vitest `confirm.test.ts`; every step in `frontend/e2e/confirm.spec.ts` |
| Fee run (also a period not ended), fee category, website page; a weekly time, a break and a sign-up link asked nothing | `frontend/e2e/confirm.spec.ts` "deleting asks in the page …" (phone, desktop) |
| Buttons that turned into "really delete": cash box, category, competition, coach rate; a group | `frontend/e2e/confirm.spec.ts` "red buttons that turned into another button …" (phone, desktop) |
| Outside the finding: long group names made the website's page list, the weekly times and the structure wider than a phone | `frontend/e2e/confirm.spec.ts` on the phone, in the full run (with the long names of the tests before it) |

### Closing round (Fable, 2026-12-22)

| Finding | Test |
|---|---|
| d 1 A database without a trigger, an index or a CHECK of this version passed as complete | `test_backup::test_final_d1_a_database_without_a_guard_is_refused` |
| d 2 The demo's seed test failed when it was the first of its process | `test_demo::test_seed_works_on_any_day`, also alone (`-n 0 -k any_day`) |
| Found by the full run: a new key opened before the page had its settings started without the usual deposit | browser "halls: what is there can be changed …" (slow answer) |
| Kristian, 2026-12-22: a new general assembly votes from 18 | `test_assembly::test_a_new_general_assembly_votes_from_18`, `review.test.ts` ("a new body") |
| Kristian, 2026-12-21: payment requests by WhatsApp as a text | `test_payment_whatsapp`, browser "payment requests by WhatsApp …" |
| WhatsApp 2 Switched to by hand, queued requests were stuck | `test_payment_whatsapp::test_2_…` |
| WhatsApp 3 An archived payer blocked the whole run | `test_payment_whatsapp::test_3_…` |
| WhatsApp 4, 5 Ticks: who may set them, when they stay | `test_payment_whatsapp::test_4_…`, `test_5_…`, browser |
| WhatsApp 6, 9 Two reminders of one level, the day of another | `test_payment_whatsapp::test_6_…`, `test_9_…` |
| WhatsApp 7, 10 Part payments and paid claims | `test_payment_whatsapp::test_7_…`, `test_10_…` |
| WhatsApp 8, 19 An old page, a refused tick, names of the buttons | `MessageDetail.test.ts` |
| WhatsApp 11, 15 to 18 Counts, shared number, retention, demo | `test_payment_whatsapp::test_11_…` to `test_18_…` |

### Layout and usability of every page (Fable, 2026-12-22)

66 findings in the first look and 32 in the second, of three kinds; the tests cover the kinds, not single pages.

| Finding | Test |
|---|---|
| Pages wider than the window, texts or fields over each other, the open tab scrolled out of sight (also after turning the phone), icons between two pixels | `frontend/e2e/layout.spec.ts` "every page and tab …" at 360, 768 and 1280 px; the pages come from the menu, new ones are covered by themselves |
| A form opened from a long list appeared out of sight; one that is always there scrolled when the page opened | `frontend/e2e/layout.spec.ts` "a form opened from a long list …" |
| 17 copies of the tab bar, table cells turned into flex boxes, characters instead of icons, boxes without a frame | `frontend/src/layout.test.ts` |
| An icon moves by at most half a device pixel | `frontend/src/layout.test.ts` "icons on whole pixels" |
| Each page had its own marks, list lines, toolbars, colours and arrows for the way back (about 1,600 lines of copies) | `frontend/src/layout.test.ts` "one look (styles.css)" |
| The class of a state coloured whole lines, a card was laid out like a heading, a delete button stood in the middle | `frontend/src/layout.test.ts` "one look (styles.css)", `frontend/e2e/faults.ts` |
| A settings tab that is in no group was not shown; groups had no name for a screen reader | `frontend/src/components/SectionTabs.test.ts` |
| Amber words on the page's grey were below 4.5:1 | `frontend/src/theme.test.ts` |
| A long name of an honour made the page wider than a phone | `frontend/e2e/app.spec.ts` "anniversaries at phone size" |
| Long user names pushed the buttons of the accounts out of their card | `frontend/e2e/layout.spec.ts` (an account with long names) |
| Jobs of the first app were cut off when a test opened a second browser: a sign-in e-mail was missing now and then (the tests only) | `backend/tests/conftest.py` `make_client`, `test_memberarea::test_review_9_links_per_day_and_people_per_mailbox` |
| The week/month switch of the halls stood higher than the fields beside it | `frontend/e2e/faults.ts` (one line per toolbar), `frontend/e2e/layout.spec.ts` |
| Heads of number columns on the left over cells on the right, contents out of their card | `frontend/e2e/faults.ts`, asked on every page by `frontend/e2e/layout.spec.ts` |
| Amounts in fields with a point in German | `frontend/src/money.test.ts` |
| An old answer of the server stayed while the browser asked for a missing field | `frontend/src/components/ErrorNote.test.ts` |
| Six buttons per office at once in the assemblies | browser "assemblies: a cancelled meeting's letters, holders corrected …" (they come with *Edit*) |
| Lifecycle run (2026-12-22): through a coach link with a PIN, nothing could be saved in training, competitions, halls, shifts or the website ("database is locked") | `test_coach_pin::test_pin_check_after_the_command_has_read`, `test_coach_pin::test_a_coach_with_a_pin_saves_a_training_plan` |
| A message could not be sent at all: confirming "Send" did nothing, because the check asked for a button that was not busy while the page was already marked busy | `frontend/e2e/confirm.spec.ts` "a message is sent after the question in the page" |
| A bare "@" in a text crashed the page showing it: a sent message with an address the mail server cannot take stayed empty, and the backup page's address hint | `frontend/src/locales.test.ts` "has no message that fails to compile" |
| The treasurer could type into name, address and membership of a member, and saving dropped it without a word | `frontend/e2e/app.spec.ts` "the treasurer changes bank data and only reads the rest of a member" |
| While `set-password` waited at its prompt, the running app could not write anything (every sign-in answered 500) | `test_review_gaps::test_set_password_does_not_lock_the_database_while_asking` |
| A collection arriving after its debits counted as collected was offered as a donation | `test_camt::test_a_collection_arriving_after_the_debits_count_as_collected` |
| Periods in a bank statement's suggestions were ISO days in German | `test_camt::test_heuristic_suggestion_by_name_and_amount_is_not_preselected` |
| "… e.V.." in the footer of e-mails | `test_messages_review::test_footer_of_a_club_whose_name_ends_in_a_stop_has_one_stop` |
| "1 Einträge" on the coach page; the import column "account_details" without a name; a Saturday proposed as collection day; e-mails announced for an invitation that become letters without a mail server | `frontend/src/findings.test.ts` |
| Seen, fixed without a test of their own: coach statistics with a decimal point in German; setup preview showed `true`, `month` and module keys; the honour form gave no way to kinds when there are none; a missing creditor address was not said and showed as "–" on the mandate | |
| After the merge: long names over the statistics' bars, wide headings, the menu's page 1 px too wide at 1100 px (found only by the full run, whose other tests leave long names behind) | `frontend/e2e/layout.spec.ts` "every page and tab …" makes such names itself and looks at 1100 px too |
| A choice field did not open again on a second click; an error above a long form was out of sight on the phone (training plan) | `frontend/src/components/fields.test.ts` |
| The settings of training and competitions listed internal names (warmup, league) | `frontend/src/nameList.test.ts` |
| Docs link 1 A trial copy of the club could clear the club's documents out of Docs | `test_docslink::test_review_1_…`; page: `frontend/e2e/docs.spec.ts` |
| Docs link 3 Documents went to Docs before the board had chosen, also of modules switched off | `test_docslink::test_review_3_…` |
| Docs link 4 The privacy notice did not say that the copies are readable | `test_docslink::test_review_4_…` |
| Docs link 5 An unexpected error or unreadable file stopped everything without a word | `test_docslink::test_review_5_…` (three) |
| Docs link 6 A document refused once stayed out for ever | `test_docslink::test_review_6_…` |
| Docs link 7 A new server dropped the backup's link silently | `test_docslink::test_review_7_…` |
| Docs link 8 The page failed on an error without a next try | `test_docslink::test_review_8_…`; page: `frontend/e2e/docs.spec.ts` |
| Docs link 9 Titles in Docs never followed | `test_docslink::test_review_9_…` |
| Docs link 10 A run went on over a restore, deletions waited for a long run | `test_docslink::test_review_10_…` (two) |
| Docs link 11 The daily comparison wrote every row | `test_docslink::test_review_11_…` |
| Docs link 13 The steps of `docs/ops/docs.md` broke at the code block | seen in the built page, no test |
| Docs link 14 Untested: the thread, confirming, tokens, data key, names of kinds | `test_docslink::test_review_14_…` |
| Docs link 2, 12 Same login was the same person; no audit entry for reading in Docs | replaced: access through Vereinsheim, `test_docslink::test_everyone_finds_exactly_what_they_may_download_here`, `…::test_docs_network_reaches_nothing` (decisions 2026-12-22) |
| Docs search 1 Read access of a group in Docs came back by itself after disconnecting and connecting again | `test_docslink::test_disconnecting_removes_the_copies`; in Docs `test_app_readers::test_only_the_app_lets_groups_read` |
| Docs search 2 A slow Docs could hold many connections for minutes | `test_docslink::test_a_slow_docs_does_not_block_the_server` |
| Docs search 3 Hits behind the best 500 were missing without a word | `test_docslink::test_more_hits_than_are_looked_through_are_named` |
| Docs search 4 Signs alone listed everything one may open | `test_docslink::test_signs_alone_are_no_search` |
| Docs receipts 1 A late answer of Docs must not reach the next entry, and what somebody typed stays | page: `frontend/e2e/docs.spec.ts` ("a receipt fills in amount and day") |
| Docs receipts 2 Only what the box can book is suggested (its days, the club's currency, a sensible amount) | `test_docslink::test_only_what_can_be_booked_is_suggested` |
| Docs receipts 3 Receipts are read only where the board lets them go to Docs, and only for one's own box | `test_docslink::test_receipts_are_read_only_where_they_may_go_to_docs`, `…::test_a_keeper_reads_for_their_own_box_only` |
| Docs receipts review 1, 2, 3, 6, 7, 8, 9 Errors and suggestions that stayed beside the wrong receipt, a day somebody chose, switched off meanwhile | page: `frontend/e2e/docs.spec.ts` ("a receipt fills in amount and day"); two photos overtaking each other and the change of the box: by reading, no test |
| Docs receipts review 4, 5 The privacy notice said receipts are read although that was switched off | `test_docslink::test_the_privacy_notice_names_what_goes_to_docs` |
| Docs receipts review 10, 12 Which box is in the audit log, a slow or busy Docs, the demo | `test_docslink::test_a_slow_reading_blocks_nobody`, `…::test_the_demo_reads_no_receipts` |
| Docs receipts review 13 A date Docs is unsure of was suggested | `test_docslink::test_what_docs_is_unsure_of_is_not_suggested` |

### Desktop app (2026-12-22)

| What | Test |
|---|---|
| One-time ticket, every right, CSRF header, another host name, password on/changed/off/forgotten, no links and no server modules | `test_local.py` |
| The data key: made once, never replaced, only in encrypted desktop backups; new computer; server with its own key | `test_local.py` |
| The process: says where it listens, one per data folder, ends with its input, says why it cannot start | `test_local.py` ("the process") |
| Which pages open inside, downloads never replace a file, the child process ends | `cargo test` in `desktop/src-tauri` |
| No page, tab or step of a procedure speaks of links, a website or a server (every page read with its forms open, in German and English) | `e2e/desktop.spec.ts`, `test_local::test_the_procedures_have_no_steps_for_a_server`, `test_only_texts_the_desktop_app_uses_can_be_replaced`, `src/i18n.test.ts`, `check-i18n.mjs` |
| In the browser: opens without signing in, nothing of a server shown, settings at phone size, the password asked at the next start | `e2e/desktop.spec.ts` |
| Folder names with #, ? or % in the path; stored paths without backslashes, so a Windows backup fits a server | `test_local::test_folder_names_of_any_kind_work`, `test_stored_paths_are_the_same_on_every_system` |
| `rotate-key` missed the coach payments' accounts and the mail server's secrets | `test_local::test_rotation_reaches_every_encrypted_column` |

Findings of the review of the desktop app (Fable, 2026-12-22):

| Finding | Test |
|---|---|
| 1 One unreadable value stopped the server's rotation after a restore; the bank data was lost. The key is taken before anything is replaced | `test_local::test_a_value_no_key_can_read_does_not_cost_the_others`, `test_a_restore_that_cannot_take_the_key_changes_nothing` |
| 2 The privacy notice spoke of a server, a VPN and personal links | `test_local::test_the_privacy_notice_speaks_of_a_computer_not_of_a_server` |
| 3, 6, 7, 14, 15 The workflow: one failed system kept back all installers, tags without a version, Debian and Ubuntu versions, the signed app never started, a new Python without wheels | the workflow itself, at its first run |
| 4 Closing cut off a backup or restore; the work of the day was in no backup | `test_local::test_closing_backs_up_what_changed_since_the_last_backup`, `test_a_restore_cut_off_between_files_and_database_is_put_right` |
| 5, 22, 23 Downloads on a Mac without a sign, one window for every page, no way back to the default backup folder | by hand (`desktop/src-tauri/src/main.rs`) |
| 8 API tokens got past the password | `test_local::test_an_api_token_does_not_get_past_the_password` |
| 9, 13, 17, 18 The guide: waiting after wrong passwords, WebView2, work only while open, the keys when moving to a server | `docs/ops/desktop.md` |
| 10 The window made the data folder readable for everybody | `test_local::test_other_users_cannot_look_into_the_data_folder` |
| 11 The backup's hour counted | `test_local::test_the_hour_of_the_backup_does_not_count_on_a_desktop` |
| 12 After 30 days a sign-in page without a password to give | `test_local::test_the_session_lasts_as_long_as_the_program`, `test_the_sign_in_page_knows_whether_there_is_a_password` |
| 16 Three copies of Python | `build_server.py`, the size it prints |
| 19 The hall calendar gave out a link | `test_local::test_a_hall_gets_no_calendar_link` |
| 21 Network paths | `cargo test` ("python_gets_a_path_it_understands"), `test_local::test_folder_names_of_any_kind_work` |

Findings of the review "nothing of a server in the desktop app" (Fable, 2026-12-22):

| Finding | Test |
|---|---|
| 1 The set-up file, its prompt and schema knew terms, imprint and modules of a server | `test_local::test_the_set_up_file_leaves_out_what_only_a_server_has` |
| 2 The imprint offered when the look arrived late | `views/guides/tools.test.ts` |
| 3, 9, 16 The privacy notice named a host, reminders to people in charge and coaches with access | `test_local::test_the_privacy_notice_speaks_of_a_computer_not_of_a_server` |
| 4, 5, 6, 8, 11, 12, 17 Switches for a website, accounts of cash boxes, texts with a server | `e2e/desktop.spec.ts` "no page speaks of what only a server has" (forms open), `check-i18n.mjs` |
| 7 Printing the privacy notice | `e2e/desktop.spec.ts` "the privacy notice goes on paper …"; on a Mac by hand |
| 10 "Published" and modules counted that are not there | `test_local::test_what_was_in_force_is_said_so` |
| 13 The account was called "local" | `test_local::test_an_account_made_before_it_had_a_name_gets_one`, `e2e/desktop.spec.ts` (the word on any page), `local.NAME` |
| Second look: digests to accounts of a restored server; colours of the print in dark mode | `test_local::test_accounts_of_a_restored_server_get_no_digest`, `e2e/desktop.spec.ts` |
| 14 A text in both overlays; an overlay that did not load is asked for again | `check-i18n.mjs`; `i18n.ts` (`setDesktop`) |
| 15 An empty club with a password | `test_local::test_an_empty_club_starts_there_with_a_password_too`, `e2e/desktop.spec.ts` |
| 19 A document's day in UTC; a club's word taken for one of ours | `test_shared_trouble::test_what_members_handed_in_is_readable_unless_switched_off` |

### Shared folder for several computers (`app/shared`)

The ways it goes when nothing is wrong are in `test_shared.py` and `e2e/shared.spec.ts` (two programs, one folder). What
the reviews of 2026-12-22 found is in `test_shared_trouble.py`; Sonnet played it through with real programs, a slow cloud
and random steps, Fable read and measured it.

| Finding | Test (`test_shared_trouble.py` unless named) |
|---|---|
| F1 A change made while another state was taken over disappeared | `test_a_change_while_another_state_is_taken_over_is_not_lost`, `test_nobody_writes_while_the_data_is_replaced` |
| F2, S1 Half a state stopped everybody for good, without a word | `test_a_state_whose_description_cannot_be_written_leaves_no_half`, `test_its_own_half_state_is_removed`, `test_a_half_state_is_waited_for_only_a_while`, `test_old_halves_are_removed` |
| F3 The description beside a state could be forged: an old state came back | `test_an_old_state_under_a_new_number_is_refused` |
| F4 One document that cannot be written held every state up; names over 255 bytes | `test_one_document_that_cannot_be_written_holds_nothing_up`, `test_shared::test_names_every_system_takes` |
| F5 A state nobody can read stopped the computer that worked, and only its writer could help | `test_an_unreadable_state_stops_nobody_who_works`, `test_a_computer_that_reads_gets_out_of_an_unreadable_state_too`, `test_a_damaged_state_is_read_only_once`, `test_a_task_names_what_is_missing` |
| F6 The background work went on after the computer was told to read | `test_the_worker_stops_also_when_a_change_takes_long` |
| F7 The progress of a mailing was dropped, so members got it twice | `test_the_progress_of_a_mailing_counts_as_a_change` (and the note at *Continue*) |
| F8 Missing documents were forgotten by a restart | `test_missing_documents_are_counted_again_after_a_start` |
| F9 Leaving while the folder is away left the others in the dark | `test_leaving_while_the_folder_is_away_is_asked_twice` |
| F10 A fault while opening the folder kept the app from starting | `test_whatever_is_wrong_with_the_folder_the_app_starts` |
| F11 A damaged note of a computer | `test_a_damaged_note_of_a_computer_blocks_nobody` |
| F12 Times of two clocks compared | `test_clocks_do_not_make_two_states` |
| F13 A sign-in alone made a second state | `test_a_sign_in_alone_makes_no_second_state` |
| F14 Two that began in the same second | `test_two_that_began_in_the_same_second` |
| F15 A state that arrived while somebody chose was thrown away unseen | `test_a_state_that_came_later_is_not_thrown_away_unseen` |
| F16 A later format looked like one that is still coming | `test_a_state_in_a_later_format_asks_for_the_update` |
| F17 Applications with bank details lay readable in the folder (kept so by Kristian's choice; the app and the privacy notice say it) | `test_what_members_handed_in_is_readable_unless_switched_off`, `test_privacy.py` |
| F18 A lost list flipped the switch; a start that failed left files | `test_a_lost_list_changes_nothing_of_the_choice`, `test_a_start_that_failed_leaves_nothing` |
| F19, S2 Documents of the version that does not count, renamed and doubled ones stayed readable | `test_documents_of_the_version_that_does_not_count_leave_the_folder`, `test_copies_of_documents_go_and_other_files_stay`, `test_a_copy_goes_when_everything_is_encrypted` |
| F20 Two computers pushed to one backup repository | `test_only_the_computer_that_works_pushes_backups` |
| F23–F25 Work for nothing | `test_only_a_look_costs_little`; the rest measured by hand |
| F26–F30 Windows and Macs: files that are open, letters with accents, a drive that hangs | `test_after_a_failure_the_next_attempt_waits`, `test_an_own_file_that_is_open_is_deleted_later`, `test_names_are_compared_like_every_system_writes_them`, `test_a_chosen_folder_that_cannot_be_read`, `test_closing_says_when_the_last_changes_stay_here` |
| F21, F22, F31–F35 Guide, wording, the page while somebody reads | `docs/ops/desktop.md`, `e2e/shared.spec.ts` |
| S3 A version under another key could not be chosen | `test_choosing_a_version_under_another_key` |
| S4 Taking part began to work at once | `test_taking_part_does_not_begin_to_work` |
| S5 An empty folder ended sharing without a word | `test_a_folder_set_up_anew_that_is_still_empty` |
| S6 Switched off while taking part | `test_switched_off_while_taking_part_for_the_first_time` |
| S7 Opened just before the other one's note went | `test_opened_just_before_the_other_ones_note_goes` |
| S8 No word when closing without the folder | `test_closing_says_when_the_last_changes_stay_here`, `cargo test` ("the_server_ends_when_its_input_closes") |
| S9 An old failure stayed on the page | `test_a_failure_is_said_until_something_else_is_the_case` |
| S10 Clocks that differ | `test_a_clock_that_is_ahead_is_named` |
| S11 The choice showed no difference; "a backup is running" | `test_the_choice_says_how_much_was_changed`, `test_a_task_waits_for_a_backup_that_runs` |
| Found when it was played through again: a note that somebody works, which had arrived only half was taken for none | `test_half_a_note_that_somebody_works_is_waited_for` |
| Found while fixing: a computer told to stop lost the chance to hand its changes over | `test_an_overruled_computer_tries_again_to_hand_its_changes_over` |

### Guided procedures (2026-12-22)

| What | Test |
|---|---|
| Step states from the data, own ticks, rights per kind and step, people, handing over groups together or not at all, retention, forgetting deleted members | `backend/tests/test_guides.py` |
| A new coach on the phone from start to finish, a change of coach with the way back from another page, unsaved input asked about, a change of the board, ticks taken back, deleting | `frontend/e2e/guides.spec.ts` |
| Every step of all four procedures at 360, 768 and 1280 px with long names | `frontend/e2e/guides.spec.ts` "every step of every procedure …" |

### Review of the guided procedures (Fable, 2026-12-22)

| Finding | Test |
|---|---|
| A new coach replaced the contact person a group already had | `test_guides.py` `test_a_contact_person_already_there_stays` |
| Saving in a step threw the page into the next one, "Saved." was never seen | `guides.spec.ts` "a change of coach …" |
| After giving up groups to nobody no successor could be added | `test_handover_to_nobody_yet_then_a_successor` |
| Days of a handover could not be corrected; a planned end was ignored; a time as participant planned for later was dropped | `test_days_of_a_handover_are_corrected_in_the_run`, `test_handover_moves_a_planned_end_and_keeps_a_planned_time_as_participant` |
| Two runs handed over the same group | `test_a_group_is_handed_over_in_one_run_only` |
| Archived members stayed in the runs | `test_archived_members_leave_the_runs` |
| Details showed keys and payments to accounts without that right; ticking steps of others is allowed on purpose | `test_details_only_for_who_may_see_them_but_everybody_ticks` |
| Days after leaving the club; somebody who left changing to the joining side | `test_nobody_leads_or_joins_after_leaving_the_club`, `test_somebody_changing_sides_must_be_a_member` |
| Groups led before counted as done for a new coach | `test_groups_led_before_do_not_count_for_a_new_coach` |
| Unsaved input lost on a reload or when another form of the step was saved | `guides.spec.ts` "input not saved …", "another form's save …" |
| The set-up opening after the first account was not tested | `guides.spec.ts` "after the first account …" |
| Found by the long names of these tests: group names cut off or over the edge in statistics, attendance and the member list | `layout.spec.ts` "every page and tab …", `menu.spec.ts` at 1100 px |

### The guided procedures played through (Sonnet, 2026-12-22)

| Finding | Test |
|---|---|
| Contact persons and the old link were ticked before the handover; a link that opens nothing counted as open | `test_guides.py` `test_what_follows_the_handover_waits_for_it` |
| The offices stayed open on the day of the election; a term with its last day today counted as overdue | `test_board_change_follows_offices_and_contacts` |
| A second run showed the handover as done | `test_a_second_run_says_that_the_groups_go_elsewhere` |
| The proof step did not look at the groups to come and did not say who enters the proof | `test_proof_step_looks_at_the_groups_to_come` |
| Asked about input that was saved, or typed only for a test e-mail; the imprint published with gaps of the template | `guides.spec.ts` "what is saved, or typed only for a test …" |
| The focus was lost after "Stay here" when a link had asked | `guides.spec.ts` "input not saved …" |
| Words and dates broken apart in the accounts of the set-up | `guides.spec.ts` "every step …" (looked at in the browser) |

### Second review of the guided procedures (Fable, 2026-12-22)

| Finding | Test |
|---|---|
| "The link opens nothing any more" was said of a link that still opens payments, qualifications or shifts; the step was missing with only those modules on | `test_guides.py` `test_the_old_link_says_what_it_still_opens`, `test_the_old_link_step_is_there_with_any_module_the_link_opens` |
| Input typed in a step was forgotten without a question after a tick or a change of the people; the back button after the question led forward; the focus was lost when a button below had asked; signing out was held up; choosing the prompt's language counted as input | `guides.spec.ts` "input not saved survives a tick …" |
| A deleted successor could not be replaced | `test_a_successor_who_is_deleted_can_be_replaced` |
| The proof step measured helpers by what coaches need | `test_proof_step_asks_a_helper_for_what_helpers_need` |
| Correcting a handover showed a wrong first day, and mixed groups with different days | `guides.spec.ts` "a handover is corrected with the days …" |
| Days changed on the member's page blocked a correction, or it did nothing | `test_days_changed_on_the_members_page_can_still_be_corrected`, `test_a_correction_keeps_a_lead_that_was_there_before` |
| A term with its last day today was still listed as ending soon | `test_assembly.py` `test_a_term_ending_today_is_settled_and_neither_overdue_nor_ending_soon` |
| Afterwards nothing after "participant" was not tested | `test_days_of_a_handover_are_corrected_in_the_run` |
| "Afterwards helper" took over the end of a planned time; a participant's own end was lost by a correction | `test_afterwards_does_not_take_over_the_end_of_a_planned_time`, `test_a_correction_gives_an_earlier_time_only_the_end_it_had` |
| A finished run with its last day ahead let a second one hand over the same group | `test_a_finished_run_with_its_last_day_ahead_keeps_the_group` |
| A helper's groups were shown like a coach's | `test_leads_of_a_helper_say_so` |
| Found by the full run: the list of accounts in a step was wider than the page with a long e-mail address | `guides.spec.ts` "every step …" (with such an account) |

### Members' area (2026-12-22)

Backend tests in `test_memberarea.py` (pure rules at the top, then through the API as a browser), rights, module switch and public site in `test_registry.py`, the demo's sign-in in `test_demo.py`, browser tests in `frontend/e2e/memberarea.spec.ts` (phone and desktop, both address forms).

| What must hold | Test |
|---|---|
| Nobody sees anybody but themselves and their children under 18; other ids answer like missing ones | `test_the_personal_link_opens_the_own_data_again_and_again`, `test_the_family_payer_sees_the_children_but_no_grown_up`, `test_a_parent_who_is_no_member_sees_all_their_children` |
| Access ends by itself: 18th birthday, contact taken out, leaving, archiving, deleting | `test_at_18_the_parents_access_ends_by_itself`, `test_a_contact_taken_out_loses_the_child`, `test_leaving_archiving_and_deleting_end_the_access` |
| New link, blocking and a way switched off end what is signed in | `test_a_new_link_stops_the_old_one_and_signs_its_devices_out`, `test_a_blocked_access_stays_shut_until_the_club_opens_it`, `test_the_club_chooses_link_or_login_or_both` |
| No token in the database; the same answer for unknown addresses; a mailbox is not flooded | `test_a_sign_in_link_by_email_replaces_a_forgotten_password`, `test_a_mailbox_cannot_be_flooded` |
| Guessing links and passwords is slowed down | `test_guessed_links_are_slowed_down`, `test_wrong_passwords_lock_the_login_for_a_while` |
| The two sign-ins open nothing of each other; changes need the header | `test_a_member_is_no_administrator_and_an_administrator_no_member`, `test_changes_need_the_web_apps_header` |

### Review of the members' area (Fable, 2026-12-22)

In `test_memberarea.py`, named after the finding. 20 and 22-33 (privacy notice, wording, phone keyboards, comments) are texts and markup; the notice is checked by `test_privacy.py`, the pages by `frontend/e2e/memberarea.spec.ts`.

| Finding | Test |
|---|---|
| 1, 11. A block or password was lost with the first child's contact row | `test_review_1_a_parents_account_outlives_the_first_child` |
| 2, 16. A second account of the same person survived a block | `test_review_2_a_guardian_who_becomes_a_member_keeps_one_account`, `test_review_2_accounts_tied_together_later_are_blocked_and_joined_together` |
| 3. A new link left the password and sessions of the old one's holder | `test_review_3_a_new_link_ends_everything_the_old_one_opened` |
| 4. The account followed the contact row to another person, or vanished when contacts were written anew | `test_review_4_*` |
| 5. The father's name in the family was enough to be the parent | `test_review_5_*` |
| 6. Parents read each other's phone and e-mail | `test_review_6_parents_do_not_read_each_others_phone_and_address` |
| 7, 8. Guesses per IPv6 address; strangers locked members out | `test_review_7_an_ipv6_network_counts_as_one_guesser`, `test_review_8_a_stranger_does_not_lock_the_member_out` |
| 9. Links by e-mail without a daily limit | `test_review_9_links_per_day_and_people_per_mailbox` |
| 10. A link that works once stayed signed in for 90 days | `test_review_10_a_link_that_works_once_stays_only_when_asked` |
| 12. Looking up sign-in names; "Jörg" and "JÖRG" | `test_review_12_sign_in_names_compare_without_case_and_are_not_looked_up` |
| 13. The list asked the database per person | `test_review_13_the_list_asks_a_fixed_number_of_questions` |
| 14, 15. The address of a later child; the invitation's words for both | `test_review_14_and_15_the_address_of_any_child_and_the_words_for_both` |
| 17, 18. The reason for being signed out; the link by e-mail | browser "a sign-in that ended says why, and asking for a link by e-mail gives the same answer for every address" |
| 19. The earlier person's sign-in stayed alive | `test_review_19_signing_in_as_another_ends_the_first` |
| 21. Accounts with nothing to show stayed for ever | `test_review_21_accounts_with_nothing_to_show_go_after_a_while` |
| 34. Deleting, expired links, attachments | `test_review_34_*` |
| 35. Comments and names in the code | (no test) |

### Second review of the members' area (Fable, 2026-12-22)

The rework after the first review was reviewed again: 29 findings, tests in `test_memberarea.py` named after them (`test_second_*`).

| Finding | Test |
|---|---|
| 1. Correcting a blocked guardian's name lifted the block and lost the password | `test_second_1_*` |
| 2. A block went with archiving, or after 90 idle days | `test_second_2_*` |
| 3. A son with his father's name and the family mailbox fell into the father's access | `test_second_3_*` |
| 4. Every request read all guardian contacts of the club | `Club` filters in the database; 2000 members measured by hand |
| 5, 18. Checks that no test noticed when taken out | `test_second_5_*`, `test_second_18_*`, `test_review_8_*` |
| 6. A stranger used up a member's sign-in links for the day | `test_second_6_*` |
| 7. "＠" as sign-in name | `test_second_7_*` |
| 8, 10, 11. Try again kept a once-link's device for 90 days; the hour after a link passed with the form open; a used link hid that one is signed in | browser "a used link and an hour gone by" |
| 9. The server's end of a short sign-in | `test_review_10_*` |
| 12. Who asked for a link counted as invited | `test_second_12_*` |
| 13. The account outlived the last child | `test_second_13_*` |
| 14. One IPv6 customer locked the member out | `test_second_14_*` |
| 15. A new link left the other's sign-in name | `test_second_15_*` |
| 19. Links that ended piled up | `test_second_19_*` |
| 27. The last day of a link | `test_second_27_*` |
| 16, 17, 22, 23, 26, 28, 29. Texts, guide, privacy notice, demo | read again |

A third look at these fixes found two more ways for accounts to reach somebody of the same name:

| Finding | Test |
|---|---|
| 1. "Klein Eva" or "Dr. Eva Klein": the other parent got the account or the block | `test_third_1_*` |
| 2. A son whose own record does not name the father of the same name and mailbox | `test_third_2_*` |
| 5. Accounts of unrelated people of the same name | `test_third_5_*` |
| 6. Changes no test held | `test_third_6_*` |

### Automatic e-mails (2026-12-22)

All in `test_automails.py`; the pages in `frontend/e2e/automails.spec.ts`.

| Rule | Test |
|---|---|
| Off at first; without a mail server nothing is queued and everything else works | `test_off_at_first_and_silent_without_a_mail_server`, `test_requests_need_the_public_address_confirmations_do_not` |
| Sign-up received and accepted, in the language of the sign-up, with mandate reference and never the IBAN; a child's goes to the guardian who signed | `test_a_sign_up_is_confirmed_when_it_arrives_and_when_it_is_accepted`, `test_the_guardian_who_signed_gets_a_childs_confirmation` |
| The log forgets who never became a member, and a deleted member's sign-up | `test_the_log_forgets_*` |
| Cancellation confirmed (link, entered, unticked, withdrawal), not one taken back before sending | `test_a_cancellation_*`, `test_a_withdrawal_before_the_start_says_so` |
| Requests carry a working link that is kept nowhere and ends the older one; who answered meanwhile is not asked | `test_requests_by_hand_carry_a_working_link_that_is_kept_nowhere`, `test_who_answered_meanwhile_is_not_asked` |
| The daily round asks once about everything new, not about corrections or texts from before; a link handed over stays | `test_the_daily_round_*`, `test_terms_of_use_ask_members_only_where_the_club_says_so` |
| Only the board switches them | `test_only_the_board_switches_them` |

Findings of the review (Fable, 2026-12-22), same file; 11 (the switch after a refused save) and 21 (no address: said in the form)
in `frontend/e2e/automails.spec.ts`; 15–18 are wordings, 9 and 14 (one e-mail per family) see decisions.

| Finding | Test |
|---|---|
| 1 A refused request leaves the earlier link working | `test_1_*` |
| 2 Nobody is asked twice at once; a new request replaces one left unsent | `test_2_*` |
| 3 A restart or a broken mail server: sent later, shown as waiting; a refused address is not tried again | `test_3_*` |
| What was cut off on another computer (shared folder) is not sent by itself | `test_what_was_cut_off_on_another_computer_is_left_to_somebody` |
| The desktop app confirms cancellations only | `test_local::test_only_cancellations_are_confirmed_by_themselves`, `desktop.spec.ts` |
| 4 A child is never written to itself | `test_4_*` |
| 5 Switching off stops what waits, not what somebody sent by hand | `test_5_*` |
| 6 Both confirmations go to the guardian who signed | `test_6_*` |
| 7 A confirmed cancellation taken back is told | `test_7_*` |
| 8 More than 2,000 members at once | `test_8_*` |
| 10 A name that looks like a link gets no confirmation, a name with a dot does | `test_10_*` |
| 12 Texts published without a mail server are not asked about later | `test_12_*` |
| 13 The privacy notice names requests by hand | `test_13_*` |
| 14 The child's name in the subject | `test_14_*` |
| 19 The log in the reader's language | `test_19_*` |
| 20 No job stays of a deleted sign-up | `test_20_*` |
| 23 Whom it is about is as queued | `test_23_*` |
| A long address made the recipients of a new message wider than the page | `confirm.spec.ts` "a message is sent after the question in the page" |

## My training and the Sports Badge (2026-12-22)

| What must hold | Tests |
|---|---|
| Trainings of the own groups only, with cancellations and breaks, inside the time in the group; no note of a session | `test_member_training.py`: `test_the_coming_trainings_with_cancellations_and_breaks`, `test_joining_and_leaving_a_group_bounds_the_trainings`, `test_the_own_attendance_of_the_last_weeks` |
| An absence: own people, own groups, until the training begins; the coach sees it; it is no attendance; it goes after a while and with the member | `test_an_absence_*`, `test_a_cancelled_training_takes_no_absence_and_the_club_can_switch_it_off`, `test_absences_go_after_a_while_and_with_the_member` |
| A plan shows only once opened, to people of the group, without notes | `test_a_plan_shows_only_once_opened_and_without_notes`, `test_the_coach_opens_a_plan_through_the_link`, `test_a_free_plan_opened_stands_among_the_trainings` |
| Results without fees, notes and other people | `test_the_own_results_without_fees_and_notes` |
| The badge's rules: points, levels, age, swimming | `test_badges.py`, first part |
| Coaches enter for their groups, this and the last year; no badges | `test_a_coach_enters_for_the_own_groups_only`, `test_an_old_result_is_not_moved_into_this_year_through_the_link`, `test_the_club_can_keep_the_entering_to_itself` |
| Parents see their child only; everything goes with a deleted member | `test_a_parent_sees_the_child_and_nobody_else`, `test_everything_goes_with_a_deleted_member` |
| Lines: what is drawn, the best, the grid | `curves.test.ts` |
| The whole way in the browser, phone and desktop, long names | `frontend/e2e/mytraining.spec.ts` |

### Review of my training and the Sports Badge (Fable, 2026-12-22)

11, 14 to 17 and 19 are texts, markup and code. 18 (times moved after an absence) stays: an absence is told for the day.

| Finding | Test |
|---|---|
| 1. One early entry closed absences for everybody | `test_review_1_an_early_entry_for_another_child_leaves_absences_open` |
| 2. Two groups of one name overwrote each other's counts | `test_review_2_two_groups_of_one_name_are_counted_apart` |
| 3, 4. The badge offered was stale; days of another year vanished | `BadgeEditor.test.ts` |
| 5. The permanent log kept absences | `test_review_5_an_absence_leaves_no_trace_in_the_log` |
| 6, 7. A plan opened where nobody sees it, or left over from a deleted time | `test_review_6_*`, `test_review_7_*` |
| 8. Coaches see ages: said in the privacy notice and the guide | `test_every_module_has_a_paragraph` |
| 9, 10. Counted against today's list; no tab before the first group begins | `test_review_9_and_10_somebody_whose_group_begins_soon` |
| 12. Archived members were not hidden | `test_an_archived_member_is_hidden_and_stays_as_it_is` |
| 13. The rest present, told ones excused; the turn of the year | `CoachAttendance.test.ts`, `test_in_january_*`, `test_the_counts_of_this_and_the_last_year_at_the_turn_of_the_year` |

## Resting memberships (2026-12-22)

Server tests in `test_pauses.py`, browser tests in `frontend/e2e/pauses.spec.ts`.

| Behaviour | Test |
|---|---|
| Only whole months of membership rest; times without a gap are one | `test_pauses::test_only_whole_months_rest`, `test_only_days_of_membership_count` |
| Free, a share or the full fee; whole periods; a family rests only together | `test_pauses::test_fee_free_share_full`, `test_whole_periods`, `test_family_rests_only_together`, `test_fee_run` |
| The vote rests on the meeting's day, a setting of the body; an office keeps its vote | `test_pauses::test_votes` |
| Who rests is invited all the same, told so, and neither counted nor checked in as a voter | `test_pauses::test_invited_without_a_vote` (also: a rest changed after inviting, no birth date) |
| Work hours, anniversaries, statistics, federation report, export, attendance lists | `test_pauses::test_work_hours` and the tests after it |
| Joining again starts awake | `test_pauses::test_joining_again_starts_awake` |

Findings of the review (Fable, 21; those without a test are texts, guide sentences, layout rules or judgements in
`docs/decisions.md`):

| Finding | Test |
|---|---|
| 1 A period charged in full spoke of a lower rate | `test_pauses::test_review_1_a_whole_period_names_no_lower_rate` |
| 2, 3, 4 Who rests was missing on attendance lists; now marked, last, not expected | `test_pauses::test_attendance_list`, `pauses.spec.ts` "a resting member on the coach's list" |
| 5, 6 Joining again dropped or reopened planned times | `test_pauses::test_review_5_6_joining_again_keeps_what_belongs_to_the_new_membership` |
| 7 A time outside every membership was taken | `test_pauses::test_review_7_a_time_outside_every_membership_is_refused` |
| 8, 10 Supplementary runs after a change of the times or the share | `test_pauses::test_review_8_10_supplementary_runs_follow_the_times_and_the_share` |
| 9, 19 Free months were not named; a family says it once | `test_pauses::test_review_9_the_free_months_are_named` |
| 12 The work hours did not say why they are lower | `test_pauses::test_review_12_work_hours_say_that_the_membership_rested` |
| 15 The treasurer reads the times, cannot change them | `test_pauses::test_treasurer_may_not`, `pauses.spec.ts` "the treasurer reads the times" |
| 16 One query more per session | `test_pauses::test_review_16_the_list_needs_no_query_more` |
| 21 Cases without a test | `test_pauses::test_review_21_*`, `pauses.spec.ts` "the settings of resting memberships" |
| Second look (Fable): a long name of an honour left the card on a phone | `app.spec.ts` "anniversaries at phone size: a long name of an honour wraps inside the card" |

## Review of every function from set-up to leaving (2026-12-22)

Looked for dead ends and for things that were possible though they should not be. Tests in
`test_lifecycle_review.py`.

| Finding | Test |
|---|---|
| A family formed or dissolved after the main run was charged again by the supplementary run | `test_a_family_formed_after_the_run_is_not_charged_again`, `test_a_family_dissolved_after_the_run_is_not_charged_again`, `test_somebody_new_is_still_charged_by_the_supplementary_run` |
| A main run made again charged those of a standing supplementary run twice | `test_a_main_run_made_again_leaves_out_what_the_supplementary_run_collected` |
| A family without payer in a final run could never be asked | `test_a_family_that_gets_its_payer_after_the_run_can_be_asked` |
| Joining again brought old groups back (and with them a coach's link) | `test_joining_again_does_not_bring_the_old_groups_back` |
| A notice after the last day blocked joining again | `test_a_notice_entered_after_the_last_day_does_not_block_joining_again` |
| The consent link of an archived member still took answers | `test_the_consent_link_ends_with_the_archive` |
| A paid session, deleted and entered again, was paid twice | `test_a_paid_session_is_not_deleted_and_paid_again` |
| Deleting a weekly time made its recorded sessions wait for the board | `test_planned_sessions_stay_payable_when_the_weekly_time_is_deleted` |
| Coach links could not be listed or blocked with only coach payments, work hours or qualifications on | `test_a_coach_link_that_opens_can_be_seen_and_blocked` |
| Who left kept the shifts after the last day | `test_who_leaves_gives_up_the_shifts_after_the_last_day` |
| A meeting opened by mistake could be neither moved nor cancelled | `test_a_meeting_opened_by_mistake_can_be_moved_again` |
| An exercise with a discipline could not be saved with competitions off | `test_an_exercise_with_a_discipline_can_be_saved_with_competitions_off` |

## Confirmation of membership (2026-12-22)

`test_membership_letter.py`: what the PDF says for current, resting, leaving, former and future members, who may make one, by e-mail to the member or a guardian, nothing sent once the person has left, signed on screen as PDF and by e-mail (each e-mail with its own signature, encrypted while it waits, gone once sent, skipped or replaced and after a day, never in the readable export, none in the demo), and that members fetch only their own and their children's. Browser: `frontend/e2e/proof.spec.ts` (the member's page and the members' area, phone and desktop).

## The modules' tables in a migration of their own (2026-12-22)

| Behaviour | Test |
|---|---|
| Migrations 1 and 2 never change; the core's tables refer to none of a module | `test_migrations::test_migrations_1_and_2_never_change`, `test_the_core_stands_alone` |
| A database with the core only gets the modules' tables and keeps its data | `test_migrations::test_a_core_database_gets_the_modules_tables` |
| A complete database of a development state (all tables in version 1) starts, only its number changes; its backup is restored, its demo stays | `test_migrations::test_a_complete_development_database_starts`, `test_a_backup_of_a_development_state_is_restored`, `test_the_demo_of_a_complete_development_state_stays` |
| One with gaps is refused before anything changes, also when it has only the core | `test_migrations::test_a_development_database_with_gaps_is_refused_unchanged`, `test_a_core_database_with_gaps_is_refused` |
| App and command line starting at once: the second finds the migrations done | `test_migrations::test_two_programs_starting_at_once` |

Findings of the review (Fable, 10; two are guide texts, one was settled by checking the installers' data):

| Finding | Test |
|---|---|
| A later migration that rebuilds a table would delete the rows that refer to it | `test_migrations::test_a_migration_may_rebuild_a_table`, `test_a_migration_that_loses_rows_others_refer_to_changes_nothing` |
| One that uses `vh_plain` would break every start after it | `test_migrations::test_a_migration_may_use_the_apps_own_functions` |
| Renumbering beside a faster second program | `test_migrations::test_a_development_database_goes_on_to_later_migrations_once` |
| The refusal named images and volumes in the desktop app, and called damage a development state | `test_migrations::test_the_refusal_says_what_fits` |
| Tables without a version ended in a raw error | `test_migrations::test_tables_without_a_version_are_refused` |
| Demo with gaps, state of an earlier installer in the shared folder | `test_migrations::test_the_demo_with_gaps_is_dropped`, `test_shared::test_a_state_from_before_the_modules_had_their_migration` |

## VPN (2026-12-22)

Server tests in `test_vpn.py`, the compose file in `test_stacks.py`, the page in `frontend/e2e/vpn.spec.ts` (both play the
container through its state file). `scripts/smoke-vpn.sh` starts the real containers, invites a device on the command
line, connects through a real tunnel and checks what can be reached; it runs with `./ci.sh image` and before images are
published. Not tried: the WireGuard apps on real phones, a router's port forwarding, arm64.

| Behaviour | Test |
|---|---|
| Both ends of an invitation fit; only the server goes through the tunnel | `test_vpn::test_an_invitation_fits_the_servers_side` |
| The private key is stored nowhere | `test_vpn::test_no_private_key_stays_behind` |
| Blocking, a new code, a disabled or deleted account cut off | `test_vpn::test_blocking_and_letting_in_again`, `test_a_new_code_ends_the_one_before`, `test_an_access_goes_with_its_account`; real: `smoke-vpn.sh` |
| An older backup shuts nobody out and lets nobody back in | `test_vpn::test_a_restore_keeps_this_servers_accesses`, `test_a_new_server_takes_the_backups_accesses` |
| The club's name never leads past the VPN (also not by IPv6); other containers and networks stay closed | `smoke-vpn.sh` |

Review of the VPN over the whole cycle (Opus): dead ends, and accesses that stayed after somebody left.

| Finding | Test |
|---|---|
| The first access, made on the server, belonged to nobody and stayed when the person left | `test_vpn::test_the_first_access_gets_its_account_and_ends_with_it`, `vpn.spec.ts` "the first access gets its account" |
| Roles taken away (as the change of the board says), the access stayed | `test_vpn::test_an_account_without_a_role_keeps_no_access` |
| A new code for a blocked access never connected | `test_vpn::test_a_new_code_for_a_blocked_access_works` |
| Restoring a backup from before let somebody in whose account was disabled since | `test_vpn::test_a_restore_does_not_let_in_who_left_since` |

## The walk through the whole app (Fable, 2026-12-22)

Every page and tab of the administration at 1280 and 390 px, every opening button at phone size, the public pages,
the join form, the coach, helper and members' pages, each role's menu, a first start and a fee run in the browser;
security by hand (Markdown, links of others, CSRF, throttles, production mode behind the admin site). What it found:

| Finding | Test |
| --- | --- |
| Names in the badge table broke letter by letter on a phone | `findings.test.ts` "breaks a name in the badge table between words" |
| A fee run's line said "1 Monate" | `findings.test.ts` "says one month in the singular in a fee run's lines" |
| The coach page still said "Saved." with new ticks that were not saved | `CoachAttendance.test.ts` "says that ticks are not saved yet, and no longer that it saved" |
| The coach page started offline only from the second visit | `coachSw.test.ts` "keeps the shell of the first visit when the page asks, and nothing else of the site" |
| A tap on "Cancel" on the helper page gave the place away at once | `volunteering.spec.ts` "a member signs up for a festival shift on the phone" (asks first, "Close" keeps the place) |
| A wrong phone number, e-mail address or mandate reference of a member was answered with the server's regular expression | `patterns.test.ts` "patterns at the field" |
| With a key just set, the backup page still said beside "Back up now" that there is none | `BackupSettings.test.ts` "no longer says that the key is missing once there is one" |
| A member number with "/" went into the name of the confirmation's e-mail attachment | `test_membership_letter::test_the_attachments_name_is_a_files_name` |
| The VPN's name server wrote the names a phone asked for into the container's log when a question failed, though the guide says it keeps none | `test_stacks::test_the_vpns_name_server_keeps_no_log` |
| A damaged state file of the VPN's container ended the page and the blocking of an access in an error | `test_vpn::test_whatever_the_container_wrote_an_access_can_be_blocked` |
| Without `VH_ADMIN_URL` the VPN's last step ended in a colon with nothing after it | `findings.test.ts` "ends the VPN's last step without a colon" |

## Release and grace period (2026-12-23)

Not a review: what the feature promises (`backend/app/releases.py`), and the double collection found while building it.

| Promise or finding | Test |
|---|---|
| Off at first; a run and a message wait for a release, a grace period or both | `test_releases::test_off_at_first_everything_goes_at_once`, `test_a_run_waits_for_its_release`, `test_the_grace_period_makes_the_run_final`, `test_both_release_then_grace_period`, `test_a_message_to_many_waits_for_its_release` |
| Taken back, nothing went out | `test_releases::test_a_run_taken_back_is_a_plain_draft_again`, `test_a_message_taken_back_reaches_nobody` |
| Nothing goes out that nobody has seen: changed text, fees or creditor account | `test_releases::test_a_changed_text_needs_a_new_release`, `test_changed_fees_are_never_released_unseen`, `test_another_creditor_account_is_not_released` |
| A program or, if wanted, the same person never releases | `test_releases::test_a_program_asks_but_never_releases`, `test_somebody_else_releases_if_the_club_wants_it` |
| Long overdue or restored from a backup: asks again | `test_releases::test_a_grace_period_that_ended_long_ago_asks_again`, `test_a_restored_backup_sends_nothing_a_second_time` |
| An invitation that waits counts from the day it goes out | `test_releases::test_an_invitation_counts_from_the_day_it_goes_out` |
| A run cancelled after its file was downloaded could be collected twice without a word | `test_feeruns::test_finalize_writes_valid_pain008`, `releases.spec.ts` "a fee run waits for its release and its grace period" |
| The pages, on the phone too | `frontend/e2e/releases.spec.ts`, `frontend/src/releases.test.ts` |

## Formatted texts, pictures and files (2026-12-23)

Not a review: what the feature promises (`backend/app/richtext.py`, `messages.py`, `homepage/content.py`).

| Promise | Test |
|---|---|
| Text typed without any marks looks as before | `test_richtext::test_plain_typing_stays_as_it_was` |
| No HTML of the writer, no address but http(s), mail and phone, nothing loaded from elsewhere | `test_richtext::test_html_is_safe_and_loads_nothing` |
| E-mails have an HTML and a text part, pictures inside, PDFs attached | `test_richtext::test_pictures_travel_inside_and_files_are_attached` |
| Files are checked, limited, and go with the message | `test_richtext::test_files_are_checked` and the tests after it |
| Attachments of dates survive the update | `test_migrations.py` (migration 6) |
| Photos of dates follow the consents and the date; members-only ones need the sign-in | `test_homepage::test_photos_of_a_date`, `test_memberarea::test_photos_of_dates_only_for_members` |
| Coaches change only their own drafts | `test_homepage::test_coach_adds_photos_and_files_to_own_draft_dates` |
| Consent texts and the coach's preview are formatted safely | `test_portal::test_consent_texts_are_formatted`, `test_attendance::test_coach_messages_reach_own_groups_by_consent` |
| Names, amounts and values are never read as formatting, in any shape | `test_richtext::test_what_somebody_typed_never_becomes_formatting`, `test_owntexts::test_own_texts_are_markdown_and_values_are_not` |
| PDFs print headings, lists, tables, links with their address and pictures; nothing leaves the page | `test_richtext::test_a_formatted_text_on_paper`, `test_long_tables_and_words_stay_on_the_paper` |
| Assemblies: formatting and pictures in e-mail, letter and minutes; only the meeting's own pictures | `test_assembly::test_texts_with_formatting_and_pictures_in_mail_letter_and_minutes` |
| Removing a picture the minutes show takes the first signature back | `test_assembly::test_removing_a_picture_of_the_minutes_takes_the_signature_back` |
| "Back to the default" works for texts with a required placeholder (it was refused) | `test_owntexts::test_own_text_wins_and_reset_brings_the_default_back` |
| The visual editor keeps placeholders like `{first_name}` whole; the hint below the editor is not cut off at its bar | `frontend/e2e/markdown.spec.ts` |
| The pages, on the phone too | `frontend/e2e/markdown.spec.ts`, `frontend/src/markdown.test.ts` |
