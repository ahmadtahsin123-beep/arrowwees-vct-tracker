# Notification System

Status: **COMPLETED WITH FIXTURE TESTS**; real 15-minute Discord pings are
**NOT LIVE TESTED**.

## Roles

Created in the server (no automatic assignment):

| Role | ID |
|---|---|
| VCT Match Alerts | `1586000506696769667` |
| VCT Americas Alerts | `1586000509012021288` |
| VCT EMEA Alerts | `1586000511461761034` |
| VCT Pacific Alerts | `1586000513885806602` |
| VCT China Alerts | `1586000516989718589` |

All five roles have zero permissions, no hoist, and are not generally
mentionable. The bot mentions the main `@VCT Match Alerts` role with the real
role ID `<@&1586000506696769667>`. It never mentions `@everyone`.

The bot posts a persistent self-selectable panel via
`/vct admin setup-alerts`. Buttons toggle the main role or a regional role.
No role is assigned automatically. The bot needs Manage Roles, and its role
must be above the alert roles.

## 15-minute reminder flow

1. Discovery stores `scheduled_at` for each approved match.
2. A reminder row is created with `due_at = scheduled_at - VCT_REMINDER_MINUTES`
   (default 15) and `status = pending`.
3. The poll loop calls `send_due_reminders()` every minute.
4. A due reminder is sent only when the match is still `upcoming` and
   `scheduled_at > now`.
5. On Discord success, `status = sent`, `sent_at` and the reminder message ID
   are stored. Later runs do not send it again.
6. If Discord fails, the reminder increments `attempts`, records the error and
   remains `pending` for a later retry.

## Edge cases

- **Match starts before the reminder:** pending reminder becomes `skipped_live`
  and is never sent stale.
- **Schedule changes:** a new `scheduled_at` resets the reminder row to
  `pending` with a new `due_at`; a fresh alert is allowed for the new official
  time. The old time is never reused because the row's `scheduled_at` changes.
- **Postponed:** status and reminder become `postponed`/`skipped_postponed`;
  the due query ignores it.
- **Cancelled:** `/vct admin cancel` or two complete syncs without the match
  cancels it and marks the reminder `cancelled`.
- **API outage:** discovery failure does not delete matches or reminders. If
  the match is already live, the card shows the stale-data warning.
- **Credential failure:** GridAuthError is surfaced in `/vct status` and logs;
  no reminders are sent from invented data.
- **Restart:** reminder status and message IDs are in SQLite, so restarts do
  not duplicate already-sent reminders.

## Fixture checks

- One reminder at T-15 minutes with the correct role mention and no `@everyone`.
- No duplicate reminder on a second run.
- A reminder after kickoff is skipped.
- Reschedule resets the reminder and sends once for the new time only.
- Postponed/cancelled matches do not send reminders.
- A simulated Discord failure stays retryable and then sends once.
