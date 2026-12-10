# Data file schemas

Every file in `data/` is a JSON array of records, read and written only through `JsonStore`.
`data/` is not committed; `python -m smart_bookstore.seed` fills it for a demo.

Shared rules (issue #6):
- IDs are integers. `user_id` is null only for a visitor's browse view or a failed sign-in.
- Money is integer cents.
- Times are ISO 8601 strings in UTC. The window shows them in local time.

## Accounts (S1)

| File | Fields |
|---|---|
| `users.json` | `user_id`, `name`, `role` (`RC`, `VC`, `SU`), `status` (`Active`, `Suspended`), `balance` (cents), `warnings`, `demoted` (bool), `created_at` |
| `suspensions.json` | `suspension_id`, `user_id`, `reason`, `suspended_at`, `reinstated_at` (null while open), `reinstated_by` (SU's `user_id` or null) |
| `notifications.json` | `notification_id`, `user_id`, `type` (`reinstate_ready`), `created_at`, `resolved_at`, `resolved_by`. Written by S3 on event A, closed by S1 |
| `biometric_profiles.json` | `user_id`, `face_label`, `voice_label`, `face_sample_dir`, `voice_sample_dir`, `enrolled_at` |
| `face_index.json`, `voice_index.json` | `user_id`, `vector` (list of floats). One row per enrollment sample |
| `auth_log.json` | `timestamp`, `face_present`, `voice_present`, `face`, `voice` (match details), `face_threshold`, `voice_threshold`, `outcome`, `user_id` |

Folders: `face_samples/<user_id>/`, `voice_samples/<user_id>/`.

## Catalog (S2)

| File | Fields |
|---|---|
| `books.json` | `book_id`, `title`, `author`, `category`, `year`, `price_cents`, `stock`, `cover_path` (relative to `data/`, or null), `avg_rating` (null when unrated), `is_active` (false after removal), plus seed fields `openlibrary_key`, `page_count`, `external_rating`, `external_ratings_count` |
| `browse_log.json` | `view_id`, `book_id`, `user_id`, `viewed_at` |
| `image_index.json` (optional) | `image_id`, `book_id`, `image_path` (relative to `data/`), `kind` (`figure`) |

Folders: `covers/`, `models/open_clip_model.safetensors`.

## Transactions (S3)

| File | Fields |
|---|---|
| `orders.json` | `order_id`, `user_id`, `book_id`, `price_paid_cents` (after any VIP discount), `ordered_at` |
| `ledger.json` | `entry_id`, `user_id`, `order_id` (null for deposits and fines), `type` (`purchase`, `deposit`, `fine`), `amount_cents` (negative for purchases and fines), `created_at` |

## Moderation (S4)

| File | Fields |
|---|---|
| `reviews.json` | `review_id`, `user_id`, `book_id`, `rating` (1 to 5), `comment` (masked text, or null when blocked), `is_verified_purchase`, `taboo_word_count`, `blocked`, `created_at` |
| `taboo_words.json` | `word_id`, `word` |
| `order_list.json` | `book_id`, `to_order`, `no_order` |

## Assistant and inventory (S5)

| File | Fields |
|---|---|
| `documents.json` | `doc_id`, `title`, `source_path`, `access_level` (`public`, `customer`, `vip`, `admin`), `updated_at`, `digest` |
| `vector_index.json` | `chunk_id`, `doc_id`, `text`, `embedding` (list of floats) |
| `inventory_log.json` | `log_id`, `book_id`, `action` (`add`, `remove`, `prune`), `performed_by`, `timestamp` |

## Badges

| File | Fields |
|---|---|
| `badge_awards.json` | `user_id`, `badge_id` (badge slug), `earned_at` |
