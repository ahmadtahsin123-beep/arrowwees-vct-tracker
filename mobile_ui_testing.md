# Mobile UI testing checklist

Discord on phones is narrower than desktop and has no hover. Use this list
when you test the redesign inside Discord.

## Setup

1. Open the bot's server in Discord on a phone or narrow window.
2. Run `/vct home` in a private or test channel.
3. Open a channel with the persistent dashboard and a live or upcoming match card.
4. Open a finished match card and press FULL SCORECARD.

## What to check

### `/vct home` dashboard
- [ ] Header is readable; timestamp and timezone show.
- [ ] Live block (or green "no live matches" line) is clear.
- [ ] Each upcoming match is one short block, no text cut off.
- [ ] Events and recent results show one entry per block.
- [ ] Button labels are clear in three rows.
- [ ] No attached image, no tiny text.

### Live / upcoming / finished match card
- [ ] Team names and series score are easy to find.
- [ ] Current map and map score are clear.
- [ ] Team logo thumbnail (when present) does not push text away.
- [ ] Buttons are understandable; link buttons open the right page.
- [ ] Score edits the same message, no new message per update.

### Scorecard
- [ ] Map select and Previous/Next buttons work.
- [ ] Player sections show K/D/A, ADR, KPR and do not wrap badly.
- [ ] Long player names do not overflow.

### Player / team / event panels
- [ ] Player profile: no image, stats and buttons readable.
- [ ] Team profile: logo thumbnail shows; record and form are clear.
- [ ] Event panel: schedule and results readable; no wide tables.

### Long lists
- [ ] Upcoming and Results lists use the select menu to open a match.
- [ ] Text does not hit Discord limits; lists paginate or cap entries.

## Result log

Record the date, device/Discord version and any screenshot. Keep test
messages in a private channel, not in production channels.
