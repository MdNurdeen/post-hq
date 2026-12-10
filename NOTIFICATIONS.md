# Post HQ notifications — how to send one

There are two kinds of notification in the Post HQ bell:

1. **Personal** — scheduler warnings for your own videos. These live in
   `schedule.json` and are created by the scheduling script. You don't send
   these by hand.
2. **Broadcast announcements** — messages you send to users. These live in
   **`notifications.json`** in this repo. Every Post HQ app reads that file
   when it opens and when Refresh is tapped, and shows new announcements in
   the notification centre (the bell, top-right).

## Send an announcement

Add one entry to the `announcements` list in `notifications.json`, commit,
and it automatically appears in every user's notification centre on their
next open/refresh — nothing else to do. Easiest way: tell
Muse "send a Post HQ notification saying …" and it will add the entry and
publish it. Or edit the file yourself:

```json
{
  "version": 1,
  "announcements": [
    {
      "id": "2026-12-10-welcome",
      "at": "2026-12-10T09:00:00-04:00",
      "severity": "info",
      "category": "update",
      "title": "Welcome to Post HQ",
      "message": "Your videos, schedule and numbers — all in one place.",
      "audience": "all"
    }
  ]
}
```

Fields:

| Field        | Required | Meaning                                                        |
|--------------|----------|----------------------------------------------------------------|
| `id`         | yes      | Unique, never reuse. Date + short slug works: `2026-12-10-welcome`. A reused id will not show again to users who already read/deleted it. |
| `at`         | yes      | When it was sent (ISO time with timezone). Newest shows first. |
| `severity`   | no       | `info` (blue, default), `success` (green), `warning` (amber), `error` (red). Sets the dot colour. |
| `category`   | no       | Small label shown above the message, e.g. `schedule`, `update`, `general` — anything works. Use it for schedule notices, app updates, or general news. |
| `title`      | no       | Short headline, shown before the message.                       |
| `message`    | yes      | The notification text.                                          |
| `audience`   | no       | `"all"` for now. Reserved for future targeting (e.g. one user, a plan, a platform). |
| `expires_at` | no       | ISO time after which it stops showing. Omit to keep it until deleted. |
| `link`       | no       | An `https://…` URL; shows an "Open" link under the message.     |

## What users can do

Each user can **mark all read** or **clear history** in the bell panel.
For announcements that state is stored **on their own device only** — one
user deleting an announcement never removes it for anyone else, and it
never comes back for them after refresh. The red badge counts unread
announcements + personal warnings together.

To stop an announcement for everyone, delete its entry from
`notifications.json` (or set `expires_at` in the past).

## When Post HQ goes public

This file is today's version of the database. The structure is designed to
move as-is to a server database later:

- an **announcements** table with the fields above (plus real audience
  targeting), written by an admin screen instead of a GitHub file;
- a **per-user read/cleared** table (`user_id`, `announcement_id`, `state`)
  replacing the on-device lists, so read/deleted state follows the user
  across devices;
- optionally, a push-notification helper so announcements can also arrive
  as phone notifications, not only inside the app.

The app side (bell, badge, panel, mark-read, delete) stays the same; only
where the list is fetched from changes.
