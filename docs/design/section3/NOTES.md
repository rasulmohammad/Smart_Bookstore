# Section 3 notes (paste-ready)

Files:
- `3.1-full-er-diagram.png`: the image for 3.1 (source: `3.1-full-er-diagram.puml`).
- `section3-er-tables.csv`: every table for 3.2 to 3.6, plus the 3.7 shared entities table.

How to use the CSV: in Google Sheets, File > Import > Upload, pick the CSV, choose "Insert new sheet". Each table starts with a "Table:" row. Select one table's rows (header and data), copy, and paste into the Google Doc. Docs pastes it as a table.

---

## 3.1 Full System E-R Diagram

**Image:** `3.1-full-er-diagram.png`

**Text to paste (replaces "[explain the E/R diagram for this system]"):**

The E-R diagram shows the 15 entities stored by the system and the links between them. Each entity is stored as a JSON array in its own file, and the header color shows which subsystem owns it. Links use crow's foot notation: a bar means exactly one, a circle means zero, and a crow's foot means many.

User and Book are the center of the model. A User places Orders, writes Reviews, receives Warnings, has balance changes in the Ledger, views books in the BrowseLog, and can have one BiometricProfile and many Suspension records. A Book appears in Orders, Reviews, BrowseLog records, BookImages, and InventoryLog records, and can be on one order list. Document and DocumentChunk form a separate group that holds the text used by the RAG assistant. TabooWord is a stand-alone word list.

The design follows four rules:
- All money is stored as whole cents (integer), so prices, balances, and ledger amounts never have rounding errors.
- Each fact is stored once. For example, the face and voice models use user_id as their label, so no separate label fields are needed.
- Books are not deleted. Removing a book sets is_active to false, so orders, reviews, and logs that point to it stay valid.
- Every event record (Order, LedgerEntry, Review, Warning, Suspension, BrowseLog, InventoryLog) has its own ID and a timestamp, so the SU can audit what happened and when.

## 3.7 Shared entities

**Text to paste above the table:**

The entities below are owned by one subsystem but read or changed by others. Only the owner writes the main fields. Other subsystems change them only through the owner's class methods (for example, S4 adds a warning through AccountManager, not by editing User directly).

**Table:** the "3.7 Shared entities" block at the end of the CSV.

---

## What changed from the tables in the report (tell each owner)

**S1 (Rasul)**
- User: `balance` (decimal) is now `balance_cents` (integer).
- BiometricProfile: removed `face_label` and `voice_label` (they were always equal to user_id). Fixed the copied descriptions.
- Suspension: `user_id` was string, now integer. `reinstated_by` now has the type integer.

**S2 (Thierno)**
- Book: added `is_active` so removed books do not break old records.
- BookImage describes covers and internal figures. The local JSON index registers image paths.
  The app computes and caches embeddings in memory as it searches.

**S3 (Dair)**
- Order History is named Order. Added `price_paid_cents` and `ordered_at`. TierPolicy needs the amount spent for the $200 VIP rule.
- Ledger is named LedgerEntry. `amount` is now `amount_cents` with a sign (negative for purchases and fines). Added `order_id` so a purchase or fine links to its order. `date` is now `created_at` (datetime). `type` values are purchase, deposit, fine.

**S4 (Bryant)**
- Review: `id` is now `review_id`. Fixed the spelling `filiter_comment` to `filtered_comment`. Added `is_verified_buyer` and `created_at`.
- Warning: added `warning_id` (the table had no primary key), `review_id`, and `issued_at`.
- Taboo words is named TabooWord, with `word_id`.
- Added OrderList (to-order or no-order). Rosina's 3.6 refers to it, but it had no table.

**S5 (Rosina)**
- Document: `access_level` type was "String / Path", now string.
- InventoryLog: `timestamp` is now datetime (was date).
- `remove_book` in 4.5 should set `is_active` to false instead of deleting the record.
