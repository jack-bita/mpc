---
paths:
  - "backend/**"
---

# Backend rules — Django + DRF

<!-- Source: 03 §5, §9, §11. Loads when Claude reads or edits a file under backend/. -->

## Apps and layers (ADR-0043)

An app imports only from lower layers; import-linter checks it in CI.

| Layer | Apps |
|---|---|
| 0 | `core`, `control` — `control` may import `core` |
| 1 | `shops` |
| 2 | `people` |
| 3 | `catalog`, `contacts` |
| 4 | `inventory`, `money` — `inventory` may import `money` |
| 5 | `sales`, `services`, `staffpay` — `services` may import `sales` |
| 6 | `sync`, `reports` |
| 7 | `demo` — the demo seed (`manage.py seed_demo`, DATA-1) and the one-tap demo's two routes (`apps/demo/api/`, OPS-3), which alone may read the seed's people, PINs and the manager's public login (OPS-13): no tables; it may import every app, and no app imports it |

Every app may import `control`; `control` imports only `core`. A model may name a higher-layer model by string (`"sales.Sale"`) — that is not an import.

## Inside an app

`models.py` tables and every rule the database can enforce · `services.py` every write, one function per action, each in a transaction (grown too long to read in one sitting, a package `services/` whose `__init__.py` names what the rest of the code may take, as `staffpay`'s, WAGE-3) · `selectors.py` every read the API and reports use · `calculations.py` pure functions, mirrored in TypeScript · `documents.py` handlers for offline document types · `permissions.py` · `tasks.py` background tasks, which with management commands are the only code that may open every shop (03 §5.11) · `api/` thin serializers, views and urls · `admin.py` · `tests/`

## Writing services

- Take explicit arguments (who, which shop) and return results. The audit trail's two books name the visit's device from its note, not from an argument: `audit()` and the edit history's trigger both read it (`apps/core/acting.py`, AUTH-8). A counter document's own `device` is a separate fact of the document, and arrives with it (SYNC-4). Raise domain errors with codes (`sale.below_floor`); one exception handler turns them into `{"code", "message", "fields", "params"}`.
- Check that every record you link to belongs to the same shop (T1).
- Record changes for sync: save inside `with recording_changes(shop):` (`apps/core/changes.py`) in place of `transaction.atomic()`, and call `record_change(row)` after each change, at the block's own level: after an `atomic()` or `editing()` part within it, never inside one, as that part could roll back alone (it is refused). The change numbers come at the block's end (SYNC-1). Code that calls more than one saving service opens the block itself, never a plain `atomic()`, so the services join it: inside a plain transaction the first block to end holds the shop's counter until the commit, and every save of the shop waits for the whole job. One service in an `atomic()` of its own (an office route's create, `CreateOnceMixin`) is fine. A change to a person (their language, font, name or switch-off), who belongs to no shop, writes a staff line in every shop where they work, in one transaction: the shops come from the person's door (`shops_of_person`, ADR-0045, read before any shop is open or inside the visit that makes the change), in id order, and each gets a block of its own, opened one after another, never one inside another, or two such saves could deadlock (SYNC-15).
- Posting one document is one transaction (03 §5.5): the document → rule checks (online: an error; from offline: accept and raise a Flag) → payments and allocations → stock movements + `StockBalance` → debt + `ContactBalance` → flags → change log and jobs → commit.
- Locks: atomic increments for balances; lock the drawer, then its session of the day, for cash (`_locked_drawer`, CASH-1); posting stock locks each product it names, in id order (`_lock_products`, STK-1); lock a contact's open debts for repayments; change-log numbers last, from the shop's `ShopSequence` row. A document takes them in that order, the order it posts in (03 §5.5), so two documents never deadlock. `post_movements` has no retry guard of its own: the document's idempotency keeps its stock once. Lock an office row other rows link to with `select_for_update(no_key=True)`, or two people acting on each other deadlock at commit (AUTH-8). A save that changes a plain unique column takes the full lock anyway, so don't let a service change one on an office row without thinking this through. The change log's lines link to their shop, so taking change numbers takes a light lock on the shop's row: a service that holds the shop's row's full lock (as changing its unique code would) and then records changes could deadlock with another save of that shop; no service does today (SYNC-1 review).
- Rules come from `get_setting(key, shop, side=None, on=date)`. A new key goes in the registry in `core` with its type, default, scope and description. Copy the values a record used onto the record (T4).
- Base classes from `core`: `ShopScoped`, `Editable` (a stale `version` → 409 `version_conflict`), `CounterRecord`, `AppendOnly`.

## Data conventions

- IDs are UUIDv7 (`uuid.uuid7()`). Clients send the UUID on create, so a retry can't duplicate.
- Money `numeric(14,2)`, quantities `numeric(14,3)`, times `timestamptz` in UTC; `business_date` in shop time (Africa/Dar_es_Salaam).
- Phones are stored as `+255…` through the normaliser in `core`. Generic links are a short type code + UUID.
- Indexes lead with `shop`, but a trigram index (GIN) for a search, which can't without one more extension (03 §9, CAT-3).

## API (03 §5.10)

- Office REST under `/api/v1/<app>/` (staff session); sync under `/api/sync/v1/` (device key); the device's own routes under `/api/devices/v1/` (device key); PIN login under `/api/auth/`; passwords through allauth at `/_allauth/browser/v1/`.
- Device routes build on `DeviceView` (`apps/people/api/base.py`), which logs in by the device's key (`apps/people/api/authentication.py`), opens the device's shop for the visit and CSRF-checks every change. A route a new device calls with no key says `device_optional = True` and reads no shop's table then. The sweep calls each one as a device of each shop and with no key; one with no GET names its own leak test in `DEVICE_ROUTES_WITHOUT_A_LOOK` (`backend/tests/sweep_lists.py`). The key never sits in a variable outside a function marked `@sensitive_variables` (AUTH-2).
- The one staff-session route that changes a person's own data with no permission key: their language and font (`PATCH /api/auth/me/settings/`, `OwnSettingsView`), beside logout, as everyone may change their own. It uses the office routes' login, so a suspended person is refused, and is on `NOT_SHOP_ROUTES` by UI-9's decision, kept by SYNC-15's, its answer proven by its own test (`test_settings_answer_holds_nothing_of_a_shop`). Its save writes the person's staff line in every shop where they work (`change_own_settings`, SYNC-15), reading only their own job in each, inside the shop the person's door names. A new route of this kind needs a card's decision too (UI-9). The reads of a person's own, with no key, are office routes on `ShopViewSet` instead, `SEES_THE_SIDE` as `me` is: a worker's own days and pay (`MineViewSet`, `/api/v1/staffpay/mine/`, WAGE-4) read only the job the login names, never an id they are sent, through answers of their own that list what a worker may read, never the manager's with fields taken off; never cached (`no-store`).
- snake_case JSON; money and quantities as strings; ISO 8601 UTC times; cursor pagination; throttles on login, PIN and pairing.
- Office routes build on `ShopViewSet` (`apps/core/api/base.py`): rows come from `get_queryset()` on each visit, never a class-level `queryset`; a route that needs more from its rows writes over `base_rows()`, never `get_queryset()`, which keeps every read to the person's sides (PPL-5). A create adds `CreateOnceMixin` (the client's UUIDv7 makes it safe to send twice), an edit adds `EditMixin` (PATCH with `version`). Name where rows keep their side in `side_field` (None for rows of the whole shop). Name what each action needs in `action_permissions`, every action, the route's own @actions included: a permission code, or `SEES_THE_SIDE` for one that only shows rows; a forgotten action is refused, a change always names a key of its own. A show action may name one too: a route of sides' rows then keeps every read, and every change's row, to the sides where that key is held, and the whole shop's rows to the key on every side, all else "not found", and refuses someone who holds it nowhere (CTRL-4); a route of the whole shop's rows (`side_field` None) asks it on the whole shop, as the workers' list does (PPL-4). The test clients `staff_client_a` and `staff_client_b` hold every key, so they can't catch a route that asks for the wrong one: pin each route's `action_permissions` in a test, and give each change it takes a refusal test by someone without its key. An action on one row finds it with `get_object()`, which checks the row's side. Refusals reach the app through the one error handler (`apps/core/api/errors.py`).
- After changing a serializer or a view, regenerate the schema and the TypeScript types (`cd frontend && pnpm gen:api`), and commit both files it writes: `test_committed_schema_matches_the_code` fails until they match the code. A new error code goes in `shared/error-codes.json`, in its group or a new one: under `sentences`, with its two sentences in `frontend/messages/`, or under `no_sentence` if no screen can get it (a table's rule only a bug could break, a command's). `backend/tests/test_error_codes.py` fails on a code the server raises that is in neither (CORE-8); it sees the ways its docstring lists, so a code a function returns, a dictionary's key or a text given by position is added by hand.
- A route whose body is a photo reads it with `photo_sent` (`apps/control/api/uploads.py`), which asks its length first; one that brings the photo whole, with no record ahead of it, keeps it with `adding_attachment` (`apps/control/services.py`), whose `with` block names it and whose file is kept last. A path names one row at most, as the tenancy sweep calls it: a second id goes in the query (PPL-9). A route that hands a photo out answers with `photo_answer` (`apps/control/api/downloads.py`), never a cache's to keep, once it has asked who may (PPL-14); but a product's photo asked by its own id, whose bytes never change, is kept by the browser a year (`may_keep`, CAT-8). A kind that only its record's route hands out says `own_route` in `ATTACHMENT_KINDS`, and the general route refuses it; only a kind whose rule says `added_by_the_system` may be added with `by=None`.
- A card that raises a flag of a kind not raised before adds the kind to `RAISED_KINDS` and its words (`frontend/src/features/flags/`, both books; `test_flag_kinds.py` fails until then) and its sentence (`flag-words.ts`), and the model its flags are about answers `flag_facts()` (`apps/control/facts.py`, CTRL-4).
- A breaking change gets a `v2` route beside `v1` while devices update.

## Tests (03 §11)

- pytest + pytest-django on real PostgreSQL, never SQLite; factory_boy; Hypothesis for ledger properties.
- Names state the rule: `test_pin_lockout_doubles`. Worked examples: `test_e5_debt_clears_oldest_first`. Spec §8.1 rows: `test_arrives_0750_full_day_minus_fine`.
- Calculations also pass `shared/test-vectors/*.json` (inputs and outputs as strings), the same files Vitest runs.
- Every bug fix adds a test. The tenancy sweep (`backend/tests/test_tenancy_sweep.py`) is never loosened, nor edited, to let a table, a route or a file pass. What grows instead: in `backend/tests/conftest.py`, a row of each new route's table for the sweep's two shops, with values only shop A has, and the query parameters a route needs (`sweep_queries`); in `backend/tests/sweep_lists.py`, only by a decision written on the card, the allowed lists: a table with no `shop`, a route under `api/` that reads no shop's table, a route whose answers the sweep can't read, with its own leak test (`OWN_LEAK_TESTS`), a file that builds a query by hand (`HAND_BUILT_QUERIES`), and a file that runs SQL by hand outside migrations, system jobs and tests (`RAW_SQL`: today only `apps/core/acting.py`, which tells PostgreSQL who acts, CTRL-2). Teaching the sweep something new, such as calling a route that reads shop tables with a device's key (pairing, PIN login, sync), or a new kind of allowed list, as `RAW_SQL` was, is a new check, added in a reviewed change.
- The edit history's check (`backend/tests/test_edit_history.py`, ADR-0036) finds by itself every shop table that is not a ledger: each must carry the `record_edits` trigger, switched on, with its type code from `apps/core/links.py`. A table that keeps its history another way goes on `NO_EDIT_HISTORY` in `backend/tests/sweep_lists.py`, with its reason, only by a decision written on the card.

## Privacy

- Logs are JSON lines with request id, shop, side, device and staff id — never names, phone numbers or amounts.
- Buying prices, PIN hashes and passwords never leave the server; payslips are never stored on shared devices: a worker's own, shown on the shop's laptop after a PIN (WAGE-4), is answered `no-store`, and the app's store lets it go as the page closes. The one exception is the demo's public login, which the README prints: taken from the seed's own list (`PEOPLE`, `apps/demo/services.py`), never from the database, and handed over only by the one-tap demo's answer, beside the sellers' PINs (OPS-13).
