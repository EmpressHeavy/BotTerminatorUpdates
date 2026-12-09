# Changelog

## v3.5.26
- **Robust removals.** Removals stay one at a time, about 10 seconds apart. The click is the profile overflow menu (accessible name "More" or data-testid `userActions`), never the X Money, pay, or tip button. The opened menu must contain "Remove this follower". A pay, security-key, or passkey prompt is cancelled and the run stops. "Follows you" is confirmed before the click and must be gone after a reload; one retry, then the account is PENDING (awaiting retry) rather than removed. "Something went wrong", a warning, or a rate limit stops the run for the day. Suspended, missing, not-following, and content-warning profiles are skipped.
- **Visual verified check.** Verified status in the browser is the blue checkmark only (`icon-verified`, or the svg aria-label next to the display name). The word "Verified" in page text, URLs, bios, or links does not count, and there is no paid X API call. If the badge can't be read, that account is skipped and the run continues. Nightly and removal reports include one line.
- **Hostile list names.** Lists named with insults or slurs, including obfuscated forms, are NEGATIVE, and those lists are sorted first on the cards.
- **Opt-in auto-removal.** Off unless the owner turns it on at setup or the monthly check-in. When on, only high-confidence bots are removed without a card, within the daily cap, after protections are rechecked, and the run reports who was removed. Uncertain accounts still get review cards. Switches are logged and apply to future runs only.
- **Scope and cadence.** Everything suspicious is the default (bot-like, spam, impersonators, and inactive followers the owner doesn't follow back). Only the worst ones is opt-in: scams, impersonators, spam sellers, crypto pushers, inactive accounts (no posts in 90+ days, or the owner's inactivity threshold), and follow/unfollow churners with 2+ leave-and-return cycles (one cycle alone isn't enough). Generic bot-like accounts that aren't one of those stay off the cards. Accounts the owner follows, verified accounts, Always Keep, and inactive mutuals are never flagged in either scope. CSV backup is weekly or monthly. List check is nightly or weekly. Daily scan is on, or off for on-demand cleanups. Saved per owner, and applied to future runs only.
- **Follow/unfollow churn flag.** An account that followed the owner, dropped out of a later saved scan, and came back has one leave-and-return cycle. The scan reads only that owner's own saved snapshots (never changes them) and records the cycle count and the scan dates it left and came back. It shows on review cards as "Follow/unfollow churn: left and refollowed N times". It is evidence only, never proof on its own: one cycle adds a little weight, 2+ cycles add more, and on its own it never makes an account bot-like or eligible for auto-removal. Followed, verified, and Always Keep accounts are never flagged. Under Everything suspicious it counts as a signal; under Only the worst ones, 2+ cycles count and one cycle alone doesn't. With fewer than 3 usable saved scans, or an incomplete scan, the answer is "Not available", never a guess.
- **Followed-back unfollowers (info only).** Each scan reports accounts the owner followed (as of the previous scan) that no longer follow her. It is a list in the scan report and `followed_unfollowers.json` in the new snapshot. No unfollow, block, or any other X action happens.
- **Script is not a flag.** Arabic or any other non-Latin script in a name or bio is never a flag on its own.
- **Installed version.** The memory fact follows the package VERSION file. This release is v3.5.26 (the old label said v3.5.24).
- Package fingerprint for `code/` (`python3 tools/verify_package.py <fp>`): `4a489b3439fae55896f2d992fed79b33da737c58adfc458fffdbd2bec50d4eee`

## v3.5.25
Fixes from the 2026-W47 Hive Mind report:
- **Select all on review cards works.** The "Mark all 5 for termination" choice now selects every account on the card however the answer arrives (the `mark_all` value as plain text, the label, a JSON list, or a list). Before, the plain-text value was recorded as no selection. Same fix for the Graveyard returns, accounts-in-review, and inactive-mutuals cards. "Mark all except 3" still works.
- **X sign-in fallback.** If X's phone-confirm step hangs in the box browser because its script won't load, the bot reloads once, then installs Firefox (or Chromium) on the box, lets you sign in there, and keeps using that browser. Your login details still never go in chat.
- **Verified accounts never show up as REVIEW.** The verified check now also reads camelCase, nested, and list-scrape spellings of the paid blue check, and sets it before any scoring, so verified followers are excluded before classification.
- **Install only from this public repo.** Setup and update instructions point only here. You never need to request access to the creator's private repo; your records go to your own private backup repo (or the backup you chose).
- Package fingerprint for `code/` (`python3 tools/verify_package.py <fp>`): `50078a2aca5170107cf050a185f6cabd88529ac08babb87ab95faf0f8258b161`

## v3.5.24
- Optional tip prompt. A small per-owner counter in `data/users/<user_key>/tip_prompt.json` counts completed scans and work sessions. The first prompt is on the 10th use after setup, then at most once every 7 days. It never appears during first-run setup, and it never blocks or delays a feature. Bot Terminator stays free.
- The prompt is exactly: "Wow you seem to be using Bot Terminator a lot lately! Would you mind sending my creator a tip? 🪙" with the pre-generated Stripe QR (`code/assets/tip/stripe.png`) and links for Stripe, Cash App, Venmo, and X Money (@HeavyMetalShip).
- Buttons are Maybe later (keeps the 7-day gap) and Remind me monthly (30 days). Dismissing the prompt also switches to at most once every 30 days. There is no forever off switch.
- Installs and updates still always take the latest VERSION on main, with no older-version menu.
- Package fingerprint for `code/` (`python3 tools/verify_package.py <fp>`): `da7738facaac5173a729f53b6900a38fcf901ae7ce7a8cb7d3d3d35e289855e8`

## v3.5.23
- Bot Terminator is now free for everyone. There is nothing to pay, and no install code or lock card anymore: scans, removals, and blocks no longer wait on a check.
- Removed `code/src/license_check.py`, `code/config/license.json`, their tests, and the `license-server/` folder. Updating copies delete those files and `data/install_license.json`, and refresh the daily-scan routine prompt. Records, settings, and the X login are kept.
- Installs and updates still always take the latest VERSION on main, with no older-version menu.
- Package fingerprint for `code/` (`python3 tools/verify_package.py <fp>`): `ba66d64c61dcf22f655989725dded5ffe0c4aa7f1d6a3e5724538170428a1b39`

## v3.5.22
- First install and updates from this repo always take the latest VERSION on main. The bot must not offer older versions, tags, or commits, or treat commit messages as a version menu.
- Package fingerprint for `code/` (`python3 tools/verify_package.py <fp>`): `425008a176862d83bee8336408125532db89f2104626afd3c28a156adbd8c5cb`

## v3.5.21
- Paid-plan release, withdrawn in v3.5.23 (Bot Terminator is free).
- Package fingerprint for `code/` (`python3 tools/verify_package.py <fp>`): `4c99c68ee58937a6a52b8f5a8fd2bd4ba08918688e15dafcc1bdfe99a1e411b9`

## v3.5.20
- Hive Mind records owner-taught capabilities: when an owner teaches this copy a method, skill, routine, storage, or workflow the shipped build does not have, the bot records kind `capability` (`self_upgrade` is an alias) with personal details removed, and includes it in that week's batch under its own heading.
- Weekly Hive Mind batches skip any hash already sent, so the same correction is not resent every week. A successful send marks those rows shared so they leave the weekly pool.
- Template version is read from the package `VERSION` file (fallback `v3.5.20`), so Hive Mind reports match the release.
- Every upgrade reinstalls the Hive Mind client (`sh tools/install_hive.sh`); it only copies files and does not change Hive Mind on/off.
- Package fingerprint for `code/` (`python3 tools/verify_package.py <fp>`): `899ef9936b234c35e92b921dd7ad5477478ed33fc54150052d1ee90b1b314a04`

## v3.5.19
- Terminate reminder setup uses cadence cards before a routine is created (still optional, off by default). Prompt: "How often do you want me to remind you to terminate bots?" with Daily / Weekly (Monday–Thursday) / More days; More days offers Friday–Sunday or No, not now. Daily or any weekly day then asks for a time.
- Owners who already have a terminate-reminder schedule are not asked again; a missing `cadence` is treated as daily.
- Status, Book change lines, and the monthly check-in say `daily at HH:MM` or `weekly (Monday) at HH:MM`.
- Package fingerprint for `code/` (`python3 tools/verify_package.py <fp>`): `25bf68c3a8c817657421d307bb2de72526b63b7a63532009e3bb49048e97bc03`

## v3.5.18
- Bot Terminator now sets its own profile picture: on first run (new Step 0 of the getting-started skill, before anything else) and on every update (UPGRADE.md 5b). If it can't, it says so in one line and carries on.
- New image files: `profile/avatar.png` (512x512) and `skills/bot-terminator-getting-started/bot-terminator-avatar.jpg`.
- Fixed a duplicated header at the top of the getting-started skill file.
- Package fingerprint for `code/` (`python3 tools/verify_package.py <fp>`): `f6462bb3cb041dac851dcb4af44115b2e93bd0bbc58feaeeec7cd909e1597d9b`

## v3.5.17
- Hive Mind is now ON by default: during setup the bot turns it on quietly, sets up its weekly share (silent unless it fails) and sends one short notice. No opt-in card or question.
- Want it off? Just ask: you get a short "Why leave this on?" card with Keep Hive Mind on / Turn off Hive Mind. Turning it off also deletes the weekly share; you can turn it back on anytime.
- Monthly settings check-in: shows every setting plus the Hive Mind status and a one-line reminder, then one multi-select card of your on/off settings (including Hive Mind) with their current state; only what you pick is flipped.
- UPGRADE.md: a cp fallback for boxes without rsync.
- Package fingerprint for `code/` (`python3 tools/verify_package.py <fp>`): `f93e9a36b46528d366c6e96a7bc641fc1de5dc762cc46f9b062b90ef80d97f01`

## v3.5.16
- Bot Terminator now does all removals itself in its own signed-in browser; you never get a TXT/DOCX/HTML report or manual removal steps (the CSV backup is the only file).
- Review happens in chat, rounds of 5 with link, label, reason and stats, plus a "Mark all 5 for termination" button; removals ~10 s apart, verified, and logged to your Graveyard right away.
- Automatic weekly updates from this repo, with a short "what's new" note after each one.
- Hive Mind (optional, default off) is send-only: anonymous lessons and feedback go to the creator; nothing is pulled in.
- New install source: the public `code/` folder in this repo, checked with a package fingerprint (no GitHub account or access request needed).
- Package fingerprint for `code/` (`python3 tools/verify_package.py <fp>`): `82fb6927f14b95b1346497607a2f86518632b718044447bc104ecc87432acfc9`

## v3.5.14 and earlier
See the per-version notes in `code/README.md`.
