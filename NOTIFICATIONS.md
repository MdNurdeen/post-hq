# Post HQ notifications (private)

Rule: every page/data shown after the Post HQ password is private.
Announcements are **not** published in `notifications.json` anymore — that
file is a public stub with an empty list, and the app no longer reads it.

Announcements now live in the encrypted master schedule (`schedule.enc`,
behind the Post HQ password) in its `notifications` list. The bell reads
them from there after unlock, together with read/cleared state.

To send an announcement, add it to the encrypted schedule through the app
(or ask Muse to add it there). Never put announcement text, titles, or
times in any plaintext file in this public repo.
