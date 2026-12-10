# Achievement Badges (creative feature, UC-14)

Owner: Rasul. See the repo root `AGENTS.md` for the shared rules.

## Classes and methods

| Class | Methods |
|---|---|
| BadgeController | `list_badges()`, `images()` |
| BadgeService | `get_badges(user_id)`, `progress(user_id)`, `remove_badge(user_id, slug)` |

## Rules

- Members and VIPs only.
- The 14 rules are `BADGES` and `BadgeService.progress` in `service.py`.
- Only awards are stored (`badge_awards.json`: `user_id`, `badge_id`, `earned_at`). A badge
  stays earned. `admin.py` removes one; it returns at the next check if the rule is still met.
- Reads `users.json`, `books.json` and `reviews.json` through `JsonStore`. Writes only
  `badge_awards.json`.
- Doorstopper, Quick Read and Hidden Gem Hunter need `page_count`, `external_rating` and
  `external_ratings_count` on books. They stay locked for books without these fields.
- Art: `public/badges/<slug>.png`. The rule text is part of each image, so a rule change
  needs new art.
- The window calls `list_badges()` after the actions that can earn a badge (`view.py`). No
  other subsystem calls this package.
