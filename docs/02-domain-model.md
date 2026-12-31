# 02 — Domain Model

**Product:** shop system for agro-vet and farm-supply shops (name to be decided)
**First shop:** MPC — Mabatini Pumba Center, Usa River, Arusha, Tanzania
**Version:** 1.89 · 31 Dec 2026 · Portion 2 of the planning pack
**Built from:** `01-product-spec.md` v1.0; updated by `03-architecture.md` v1.0 (v1.1) and `04-build-plan.md` v1.0 (v1.2)
**Status:** living document. Everything here is decided unless marked *(default)*, which means our best guess and is safe to change while building. The key decisions are in §2 and are recorded as ADRs in `docs/adr/`; small open items are in the parking lot (§20) and are settled while building.

**Changes in v1.1** (18 Oct 2026): applies the changes made by the architecture (`03-architecture.md`, Appendix B). `Device` moves to `people` and gains `DeviceOutage`; `PaymentAllocation` moves to `sales`; new `ContactBalance` cache; a document is one action; payments get `duplicate_of`; opening the drawer works offline; the server fills `unit_cost`; generic links are a type code + UUID; devices get future-dated prices and settings but no PIN hashes; dated-rule rows are insert-only; new Flag kinds; password users need an email; `Sale.paper_receipt_no`; the Foods hand-off is decided. Each change is marked **(v1.1)** below.

**Changes in v1.2** (18 Oct 2026): T2 now lists attendance events among the records that can only be voided, as §12 already described (`04-build-plan.md` Appendix A #3), and names allocations among the append-only rows, as 03 §5.6 does; §2 points to the ADRs. Each change is marked **(v1.2)** below.

**Changes in v1.3** (27 Oct 2026, SHOP-1): two decisions by Jack, made while building SHOP-1. A shop's code is 2–10 capital letters, the short form people already say (`MPC`), and its currency is fixed once the shop exists, because amounts don't carry their own currency. A shop's kind is fixed too, and a practice shop copies only a live shop (ADR-0014). The `Shop` itself is the one shop table without a `shop`: it is the tenant (§1, T1). Marked **(v1.3)**.

**Changes in v1.4** (27 Oct 2026, PPL-2): a staff member's photo is optional (Jack, while planning PPL-2). On the PIN login screen, a person with no photo shows their full name in large letters, with their nickname under it, in the photo's place. §5 also records the staff rules PPL-2 built: a job left is final and a returning worker gets a new one, one current job per person per shop, nicknames unique among current staff, a leaving date never in the future, and the PIN rules; §1 says `created_by` is empty for rows the system makes. Marked **(v1.4)** below.

**Changes in v1.5** (27 Oct 2026, SHOP-2): §4 records the side and account rules SHOP-2 built: a side's letter is one capital, unique within its shop, and a new side starts switched off; one default stock location per side; a payment account's sides are kept as link rows, each with its shop; a cash drawer has no provider and no number, and the other kinds have both. §14 gives a payment account's status: `active` ⇄ `archived`. Marked **(v1.5)**.

**Changes in v1.6** (27 Oct 2026, CORE-3): a payment has no `status` column (§10). It is void once its void stamp is filled, and valid until then. CORE-3's trigger lets a void change the stamp and nothing else (03 §5.6), so a separate status could never be set (Jack, while building CORE-3). Marked **(v1.6)**.

**Changes in v1.7** (27 Oct 2026, CORE-4): a setting and a price have no `set_by` column (§4, §6). Who set a value is the row's `created_by`, which every shop row has (§1): two columns for one fact could one day disagree (Jack, while planning CORE-4). §4 also says each setting key has a scope, as ADR-0013 does. From CORE-4's review, §4 says which row wins on one date, and that a side's row beats even an older shop row, so devices can pick the same row offline. Marked **(v1.7)**.

**Changes in v1.8** (29 Oct 2026, CTRL-1): three decisions by Jack, made while building CTRL-1. A flag may be resolved or dismissed straight from `open`, always with a note, as a bank's reconciliation queue works. When a flag names several people, each may explain it, and every explanation is kept; a flag's notes are never edited. A person a flag names may explain it, but never close it: someone else decides (§13, §14). A new permission, `flag.review`, closes flags on a side (§5). Marked **(v1.8)**.

**Changes in v1.9** (29 Oct 2026, CTRL-2): an audit event's `actor` and `at` are the row's `created_by` and `created_at` (§1), and it always has a reason (T3); its `device` and `approval` come with their tables. A new append-only record, `EditEvent`, keeps every change to an office record, written by the database itself (Jack, while planning CTRL-2; 03 §5.16, ADR-0036); payment accounts and stock locations are office records too (Jack, at CTRL-2's review). T2 names it (§13, §16). Marked **(v1.9)**.

**Changes in v1.10** (29 Oct 2026, PPL-3): a decision by Jack, made while planning PPL-3. Goods that arrive are weighed on the shop's scale before they go in, a few sacks at a time; the device adds up the sacks and the kg at once, offline too, and the stock goes in at the scale's kg (§7, §17). Weighing is its own permission, `stock.weigh`, which any role may have; completing the delivery with its buying prices stays `stock.receive`, because buying prices never go to devices (§5). Also from PPL-3: a role's fields, who may give a role or a permission (Jack), and what a person holds on a side and on the whole shop (§5); a new code reaches the shops that already exist through a data migration (§5, 03 §5.8). Marked **(v1.10)**.

**Changes in v1.11** (30 Oct 2026, AUTH-1): decisions by Jack, made while planning AUTH-1. A new device waits for a manager's yes in a `PairingRequest`, which belongs to no shop: until a manager confirms it, the device is nobody's, and anyone may ask. The `Device` is made in the confirming manager's shop, so a device is never `pending`: it is `active` ⇄ `blocked` (§5, §14). `PairingRequest` joins T1's exceptions (§16). Who confirmed a device is the row's `created_by`, so `registered_by` goes, as `set_by` did in v1.7. Blocking and unblocking need a reason and are written in the audit trail; unblocking keeps the device's key, so its unsent records can still arrive (§5). Marked **(v1.11)**.

**Changes in v1.13** (3 Nov 2026, AUTH-5): a choice by Jack, made while planning AUTH-5, and a rule the card built. Whoever works on a side sees its devices, a seller included, and changes none of them; renaming a device needs `device.manage` on its home side and the version that was read (§5). Marked **(v1.13)**.

**Changes in v1.12** (30 Oct 2026, AUTH-2): a choice by Jack, made while planning AUTH-2. A pairing request holds the hash of the device's key only while it waits: confirming moves it to the `Device`, so the hash lives in one place at a time, and no path leads from a key through a request to a device of some shop past the guard (§5). A device's `last_seen_at` moves at most every 5 minutes, and never fills the edit history (§5). Marked **(v1.12)**.

**Changes in v1.14** (3 Nov 2026, AUTH-3): a choice by Jack, made while planning AUTH-3. A password user needs no email: the owner sets a first or forgotten password face to face, and the person chooses their own at the next login; anyone who has an email may also reset by an email link (§5; ADR-0038, which supersedes ADR-0017). Marked **(v1.14)**.

**Changes in v1.15** (4 Nov 2026, AUTH-6): a choice by Jack, made while planning AUTH-6. A person has a "must change password" mark, on while their password is one someone else typed. Someone with `staff.manage` on the whole shop may set a temporary password, under the giver rule: for someone who holds no key the setter lacks, and never for the owner. While it is open, a key its setter lacks waits (§5). Marked **(v1.15)**.

**Changes in v1.16** (4 Nov 2026, AUTH-4): what building AUTH-4 settled (04 v1.34, 03 v1.21). A PIN lock's wait stops growing at an hour (Jack), and a new PIN lifts it and ends the old sessions (Jack); `PinLock` keeps the count (§5). Marked **(v1.16)**.

**Changes in v1.17** (4 Nov 2026, AUTH-4's review): a choice by Jack. A PIN logs in as the whole person, so who may set one follows the rule for a temporary password, and only the superuser sets an owner's (§5). Marked **(v1.17)**.

**Changes in v1.18** (4 Nov 2026, AUTH-8): both books name the device a visit came from, and are empty for a visit with none (§13, X3; 03 v1.24, 04 v1.37). Marked **(v1.18)**.

**Changes in v1.19** (5 Nov 2026, AUTH-8's review): X3 now says what §13 already allowed: a visit with no device names none (§16). Marked **(v1.19)**.

**Changes in v1.20** (5 Nov 2026, the design-system cards): a choice by Jack. A person's font is on `User`, beside their language, so it follows them to every device (§5, ADR-0039, 04 v1.40). Marked **(v1.20)**.

**Changes in v1.21** (10 Nov 2026, SYNC-4): a new Flag kind, `invalid_document`: a document a device pushed that the server can't save, raised about its line in the push's answer log, a new append-only record (§13, T2; 03 v1.41). A word for a document a device sends: *kumbukumbu* (Jack, §21). Marked **(v1.21)**.

**Changes in v1.22** (11 Nov 2026, SYNC-5): two choices by Jack. A `device_gap` flag closes itself once every number it was missing has arrived: the system resolves it, with a note of its own that says so. It is the one kind the system may close; every other flag is closed by a person, as v1.8 says (§13, §17; 04 v1.57). And X2 covers a person who has left, as it covers one suspended: what they did offline after they left is flagged (§16). Also what SYNC-5 built: a device's last number and its report on itself (§5), and the offline periods it reports, kept as reported and never changed (§5, T2). Marked **(v1.22)**.

**Changes in v1.25** (13 Nov 2026, SYNC-12's review): Jack's choice: a clock-in carried in a rescue file from a dying laptop is never trusted, and waits for a manager (§12), as its time came from a file anyone could edit. Marked **(v1.25)**.

**Changes in v1.26** (14 Nov 2026, SYNC-14): a device keeps its clock error from its last push, for the sync health page; and an offline period the device's app lost sight of ends where the app last saw it. Marked **(v1.26)**.

**Changes in v1.27** (14 Nov 2026, SYNC-14's review): Jack's choice: an offline period the device's app lost sight of says its end is unknown (`end_unknown`), as the device may have gone off in a power cut. Marked **(v1.27)**.

**Changes in v1.28** (15 Nov 2026, SHOP-3): two choices by Jack, made while planning SHOP-3 (§4, Setting). A rule's new value starts on the shop's today or later, never on a past day, so what a past day answers, and the pay worked out from it, never changes. A side's rule is set one side at a time, never for the whole shop, so a side's old row can never hide a newer shop value. Marked **(v1.28)**.

**Changes in v1.29** (15 Nov 2026, from Jack): the workers pay for their own meals (spec §8.1). A new append-only record, `MealMoney`, the day's money for the meals, typed each day by whoever holds `meals.record`, a key the owner gives to whoever he chooses. It is split equally among the workers who came that day, half days included, and the cook pays no share (`PayRate.shares_meals`). Each `AttendanceDay` carries its `meal_share`, so a worker who leaves mid-month has their pay up to their last day at once, and gets their payslip then, on its own (§12, §15, §16, §18 E11, §20, §21). Marked **(v1.29)**.

**Changes in v1.30** (16 Nov 2026, from Jack): a money rule is whole shillings (§4, Setting): the shop's money has no cents, and every screen refuses them (04 §20, item 25). Marked **(v1.30)**.

**Changes in v1.31** (16 Nov 2026, SHOP-4): a side says which band it shows under the top bar (§4, Side): a field of the side, not a dated setting (04 §20, item 19). Marked **(v1.31)**.

**Changes in v1.32** (16 Nov 2026, ATT-2): the owner's attendance rules (OWN-7), through Jack: the day's times and its two fines as dated settings (§12, the day's rules), and `Holiday`, a closed day (ATT-8); §20 item 6 is settled. The fines start at nothing, as this public repo names no real amount; E10 takes a made-up fine (spec v1.3, 04 v1.86). Marked **(v1.32)**.

**Changes in v1.33** (16 Nov 2026, ATT-8, from Jack): `Holiday`, one date, becomes `Closure`, a span of days from a first day to a last, as the shop also closes for a family funeral; its last day can move, earlier or later, with a reason; every closed day is off and not paid (§12; spec v1.4, 04 v1.89). Marked **(v1.33)**.

**Changes in v1.34** (17 Nov 2026, CTRL-3): §13, an attachment's fields as built: its kind and the record it is pinned to, its label, and its file's three states, waiting, kept and removed, with who removed it, when and why (04 v1.96). Marked **(v1.34)**.

**Changes in v1.35** (17 Nov 2026, PPL-4): §5, who may suspend a person, bring them back or mark them left: the PIN's rule *(default)*, asked once both people's rows are locked, so of two managers suspending each other at once the first wins (04 v1.100). Marked **(v1.35)**.

**Changes in v1.36** (18 Nov 2026, PPL-10): §5, who may fix a worker's details, their full name, nickname, job title, first day and phone: the PIN's rule *(default)*, as a phone is a login name; every change asks why and writes an audit line, as the full name and the phone are the person's, which no shop's edit history keeps (Jack: A, 04 v1.110). Marked **(v1.36)**.

**Changes in v1.37** (18 Nov 2026, PPL-10's review): §5, a phone that is a person's only way in, as they have a password and no email, can't be taken off, only changed (Jack: A, 04 v1.113). Marked **(v1.37)**.

**Changes in v1.38** (18 Nov 2026, PPL-11): §5, a person hired again: the same person, with a new job, found from the page of a job that ended or by their phone on *Ongeza*; who may is the add's *(default)*; never while they work at another shop, until AUTH-7; one the superuser switched off stays off (Jack: A); a phone of anyone else is refused as in use and joins nobody (04 v1.115, v1.117). Marked **(v1.38)**.

**Changes in v1.72** (26 Nov 2026, WAGE-9): §12, a new append-only record, `PayslipPayment`, a payslip handed out: the whole amount, at once (Jack: A), in cash with the worker's signature drawn on the screen (Jack: A), or by M-Pesa or a bank with its transaction number; voided only, never one's own. §13, a new kind of attachment, `signature`, never removed. §5 says what `pay.run` opens; §3, §14, §16 (T2, a new A5), §19 and §21 name it. A mistake found after an approval is WAGE-10's now (04 v1.209, 01 v1.13). Marked **(v1.72)**.

**Changes in v1.73** (27 Nov 2026, WAGE-10): §12, a new append-only record, `PayCorrection`, a mistake found after a month's approval put right in a later month's pay, plus or minus, with its reason, a payslip line of its own; typed and crossed out only by whoever approves pay, never on one's own (Jack: A); none for one who left whose pay is approved (Jack: A), §20 item 15. §12 and §13, a tap a laptop sends after its day's pay was approved raises a `late_record` flag naming its worker. §3, §15 (8), §16 (T2, A3), §19 and §21 name them (04 v1.213, 01 v1.14). Marked **(v1.73)**.

**Changes in v1.89** (31 Dec 2026, CASH-1's review): §10 and §15: a drawer's opening is the money in it at `opened_at`, which may come after a sale of the same day, so the expected cash adds only what moved after it; adding the whole day's cash would count that sale twice; and the screen refuses an opening that starts with 0 (Jack) (04 v1.332). Marked **(v1.89)**.

**Changes in v1.88** (31 Dec 2026, CASH-1): §10, the most a drawer's opening may be on the screen (Jack); §21, *Droo* and *Fungua droo* (04 v1.331). Marked **(v1.88)**.

**Changes in v1.87** (30 Dec 2026, CASH-1's card): §10 and M9 (§16): a drawer has one day per date, and a day nobody counted never stops the next one's opening (Jack), where M9 said one open session per drawer; a day's opening, and cash for a day nobody opened (04 v1.330). Marked **(v1.87)**.

**Changes in v1.86** (27 Dec 2026, STK-11): §15, item 12, which batches the expiry alert lists; §21, its words, *Zinazokaribia kuisha muda*. Marked **(v1.86)**.

**Changes in v1.85** (24 Dec 2026, STK-10): §21, the words for a side's stock (*Mzigo*, *Kilichobaki*), for nothing left (*Hakuna*, never *Imeisha*) and for a lot (*Bechi*). Marked **(v1.85)**.

**Changes in v1.84** (21 Dec 2026, SALE-15): §13, two new Flag kinds, raised about a sale pushed from a laptop and kept: `not_for_sale`, a product or selling unit archived, or a product not sold on the sale's side; `below_floor`, a line below its floor with no approval, until SALE-6 carries one (M5; 04 v1.297). Marked **(v1.84)**.

**Changes in v1.83** (20 Dec 2026, SALE-1's card): §9 and §15 item 3, a line keeps its `list_amount`, rounded as its total is, and its `discount` is `list_amount` − `line_total`, so the discount is whole shillings and list − discount = total on every line and every sale; before, (list − unit) × quantity left half a shilling on 0.35 kg at 1,310 (Jack: A, 04 v1.289). Marked **(v1.83)**.

**Changes in v1.82** (18 Dec 2026, CAT-8's review): §6, a product keeps one photo (`photo`); §13, a fourth kind of attachment, a product's photo, opened only through its product's own route, by the product's sides, never by keys on the whole shop; and only it may be added by the system, with no person named, as the demo's seed does (04 v1.263). Marked **(v1.82)**.

**Changes in v1.81** (1 Dec 2026, CAT-2's review): §6, a product's base unit is kept once a selling unit or a buying price counts in it, as switching Pumba from kg to litres would make its 50 kg bag 50 litres (Jack: A); P1 reads "frozen from the moment it is saved" (04 v1.240). Marked **(v1.81)**.

**Changes in v1.80** (1 Dec 2026, CAT-2's card): §6, a selling unit keeps its word for one and for many (`word_one`, `word_many`: "mfuko", "mifuko"), and its factor and product are fixed once it is saved, a new size being a new unit (P1); a price and a buying price are whole shillings and start today or later, and of two rows on one day the one written last counts, so a typo is fixed the same day; who may add or change a selling unit, a price and a buying price (04 v1.238). Marked **(v1.80)**.

**Changes in v1.79** (30 Nov 2026, CAT-1's review): §6, taking a product off one side, or a tag off a product, asks no reason: who and when are kept in the row's history (Jack: B) (04 v1.236). Marked **(v1.79)**.

**Changes in v1.78** (30 Nov 2026, CAT-1 built): §6, who may add or change a tag *(default)*: the key on a side at least to add one, on each side to change one; a tag taken off a product is switched off, never deleted (04 v1.235). Marked **(v1.78)**.

**Changes in v1.77** (30 Nov 2026, CAT-1): §6, who may add or change a product: `product.manage` on the product's sides, and on every side it is sold on for a change to the product itself, so a writer on one side alone can't rename or hide a product the other side sells too (Jack: B); a side's own row, on that side alone; a product is sold on one side at least (04 v1.234). Marked **(v1.77)**.

**Changes in v1.76** (28 Nov 2026, DATA-2): §4, the demo's seed starts its rules on the 1st of last month, not three weeks back, so the demo always holds a whole month gone by, whose pay a visitor may approve on any day (04 v1.226). Marked **(v1.76)**.

**Changes in v1.75** (28 Nov 2026, WAGE-5): §12, an approved month's payslips print on A4, each line as kept, with the month's sheet of every payment and its signature, and the month goes into an Excel file; §21 names the payslip, *Hati ya malipo* (04 v1.221). Marked **(v1.75)**.

**Changes in v1.74** (27 Nov 2026, WAGE-4): §16, A4 says where a worker reads their own days and pay, *Siku na malipo yangu*, online, after any login, the job they are logged in as, with nothing kept on a shared laptop; §21 names the page (04 v1.217). Marked **(v1.74)**.

**Changes in v1.71** (25 Nov 2026, WAGE-3's review): §12, an approval closes the months before it too; a month's whole is what it pays, with those approved alone in it; one who left may still be given the rate of a day of theirs until their pay is approved. Marked **(v1.71)**.

**Changes in v1.70** (25 Nov 2026, WAGE-3): §12, the approval. `PayRun` is one row per shop and month, made at the approval, with no status of its own (§14); a `Payslip` is a job's, its lines kept in a new record, `PayslipLine`, and one who left has theirs before the month's run, with none; an attendance day a payslip paid names it, and is frozen. A total below 0 pays nothing, and is the next month's debt (§15; Jack: A). What an approved month refuses (§12, A3), and whom an approval waits for (Jack: A). §16 T2 and §19 name the three (01 v1.12, 04 v1.205). Marked **(v1.70)**.

**Changes in v1.69** (25 Nov 2026, WAGE-8's review): §12, the month's draft pay is worked out from the advances too; §20, item 7, in full is no longer marked a default (04 v1.203). Marked **(v1.69)**.

**Changes in v1.68** (25 Nov 2026, WAGE-8): §12, a new append-only record, `Advance`, money given to a worker before payday, typed on an office page on the day it is given and taken off that month's pay, in full; until the drawer exists (CASH-2), it is the advance's one home. Whoever holds `money.advance` types one, and nobody their own (Jack: A, A). §3, §5, §16 and §19 name it; §20, item 7, in full is decided (04 v1.201). Marked **(v1.68)**.

**Changes in v1.67** (25 Nov 2026, WAGE-2's review): §12, a daily rate is at most ten million, a technical guard; and the day still running waits at once when one of its taps has no trusted time (04 v1.199). Marked **(v1.67)**.

**Changes in v1.66** (25 Nov 2026, WAGE-2): §12 and §14, a month's draft pay is worked out each time it is asked for and never kept, so a `PayRun` and its `Payslip`s are made at the approval (Jack: A); the day a worker leaves counts once they tap Toka, with that day's meals (Jack: A). §15, a fine takes no more than its day pays (Jack: A), half a day is rounded once, and an off day pays nothing (04 v1.197). Marked **(v1.66)**.

**Changes in v1.65** (25 Nov 2026, WAGE-7's review): §15, the meal share is a person's, once, whichever of their jobs they came under (Jack: A), and never an off day's, whatever was decided on it (04 v1.195). Marked **(v1.65)**.

**Changes in v1.64** (24 Nov 2026, WAGE-7 built): §5, the code `meals.record`, one of the owner's own, not the Manager's; §12, a row of meal money is at most ten million, and never without who typed it (04 v1.194). Marked **(v1.64)**.

**Changes in v1.63** (24 Nov 2026, WAGE-7): §12 and §15, meal money: where it is typed and for which days; who shares it, by the decision where there is one, and not on office duty (Jack: A); a waiting day, and a date with nobody to share it (04 v1.193). Marked **(v1.63)**.

**Changes in v1.62** (24 Nov 2026, CTRL-4): §13, who sees a flag in the office: whoever may close it; being named on one counts by the person, not the job; and deciding a day closes no flag (Jack: A). Marked **(v1.62)** below.

**Changes in v1.61** (24 Nov 2026, PPL-14's review): §5, the laptops hold the photos only of people with a PIN, who have a tile (Jack: A). Marked **(v1.61)** below.

**Changes in v1.60** (23 Nov 2026, PPL-14): §5, a worker's tile on the PIN login screen shows the face, then the full name and the nickname (Jack). Marked **(v1.60)** below.

**Changes in v1.59** (23 Nov 2026, PPL-9's review): §5, setting a worker's photo names the one it replaces, as taking one off does: a newer one stays (Jack: A). Marked **(v1.59)** below.

**Changes in v1.58** (23 Nov 2026, PPL-9 built): §5, taking a worker's photo off names the photo: a newer one stays. Marked **(v1.58)** below.

**Changes in v1.57** (23 Nov 2026, PPL-9): §5, a worker's photo is their job's at that shop, a `staff_photo` attachment; it is set or taken off on their page by whoever may fix their details, a new one in the old one's place (Jack). Marked **(v1.57)** below.

**Changes in v1.56** (21 Nov 2026, ATT-13's review): §12, a tap is added only while attendance was switched on that day; one added for a worker suspended or gone counts, as the manager's word (Jack: A). Marked **(v1.56)**.

**Changes in v1.55** (21 Nov 2026, ATT-13): §12, a tap a manager enters in the office, for one a worker forgot, is an `AttendanceEvent` with no laptop: `created_by` says who entered it, in place of an `entered_by` of its own, with `entry_reason`; its time is the one typed, trusted (`entered`), and it has no photo (`entered`). A wrong tap is crossed out with who, when and why, never by its own worker; a fix keeps a decided day's decision, and the day says its taps changed (Jack: A). Marked **(v1.55)**.

**Changes in v1.54** (21 Nov 2026, ATT-6's review): §12, a day whose time is in doubt is decided with no fine (Jack: A), and only a day the book answers may be decided (04 v1.167). Marked **(v1.54)**.

**Changes in v1.53** (20 Nov 2026, ATT-6): §12, a day's decision: `override` and `absence_type` become one decision beside what the book worked out (what, its kind on an absence, its fine, who, when, why), never on one's own day; a decided day's fine read from its first Ingia and its own rules; how a decided day counts (04 v1.166). Marked **(v1.53)**.

**Changes in v1.52** (20 Nov 2026, DATA-8): §4, on the demo the seed alone may start a rule on a past day: the demo's seed makes a new shop each morning, where no day has been worked out yet, and starts its rules three weeks back, so the month page has days to show. A person never may, there or anywhere. Marked **(v1.52)**.

**Changes in v1.51** (20 Nov 2026, ATT-5): §12, each `AttendanceDay` that needs review keeps why, one of nine reasons, the book's before the rule's, for the month page to show beside it (04 v1.154). Marked **(v1.51)**.

**Changes in v1.50** (20 Nov 2026, WAGE-1's review): §5, seeing a worker's pay needs the same two keys as setting it (Jack: A); §12, a rate reads no job's first or last day, so the month page and the pay keep to the days the book answers (04 v1.151). Marked **(v1.50)**.

**Changes in v1.49** (19 Nov 2026, WAGE-1): §5, who may set a pay rate: the PIN's rule, and the key to the shop's rules and rates too; §12, `PayRate` gains its `note`, is in force as a setting is, and starts on any day of the job, never before its first (04 v1.149). Marked **(v1.49)**.

**Changes in v1.48** (19 Nov 2026, ATT-11's review): §12, which days: a day before a first day moved later is read again when the job tapped on it, and needs review (04 v1.144). Marked **(v1.48)**.

**Changes in v1.47** (19 Nov 2026, ATT-11 built): §12, a clock-in keeps the record its time disagrees with (`disagrees_with`), and only a tap timed by the laptop's clock is in doubt for a disagreement (04 v1.143). Marked **(v1.47)**.

**Changes in v1.46** (19 Nov 2026, from Jack, ATT-11): §12, a day needs review when one of its taps is in doubt: made while its worker was suspended or gone, disagreed with by a later tap's time, or outside the job's first and last day (04 v1.142). Marked **(v1.46)**.

**Changes in v1.45** (19 Nov 2026, ATT-10's review): §12, the book keeps a day for every job, the owner's too; who is shown or paid is the month page's and the pay run's, by the daily pay rate (Jack: A; 04 v1.140). Marked **(v1.45)**.

**Changes in v1.44** (19 Nov 2026, ATT-10 built): §12, which days the book keeps: one per job and date, worked out again each time it is asked for, only once the day is over, while attendance is on and the job lasts (04 v1.139). Marked **(v1.44)**.

**Changes in v1.43** (19 Nov 2026, from Jack, ATT-10): §12, a closed day on which a worker clocked in all the same needs review, and the owner or a manager decides whether it is paid (04 v1.138). Marked **(v1.43)**.

**Changes in v1.42** (19 Nov 2026, from the owner, through Jack, ATT-4): §12, a late arrival who leaves for the morning's half day loses the fine of their arrival too, so §15's pay takes off each day's fine; and Toka ends the day, so a day keeps its first Toka, `first_out` (Jack, at ATT-4's review) (01 v1.6, 04 v1.128, v1.130). Marked **(v1.42)**.

**Changes in v1.41** (19 Nov 2026, PPL-7's review): §5, a key given after a record made offline counts for it, as a slow laptop clock may put the record first, unless the same key had been taken away by then: given back after the record, it leaves a gap the record fell in, as a suspension and a return around it would (04 v1.124). Marked **(v1.41)**.

**Changes in v1.40** (19 Nov 2026, ATT-3): §12, a clock-in's photo: an attachment pinned to the event, and a tap never refused for want of one, saved with `no_photo` and its reason (Jack). Marked **(v1.40)** below.

**Changes in v1.39** (19 Nov 2026, PPL-7): §5, how a role or an extra permission ends: an edit of its row, with who, when and why, never a delete, and given again as a new row; who may take one away is the PIN's rule (Jack: A); the Owner role is given and taken away only by the superuser (Jack: A); an ended row counts nowhere, and a record made offline is checked against what its maker held when it was made (04 v1.119). Marked **(v1.39)**.

**Changes in v1.24** (13 Nov 2026, SYNC-11): the clock-in screen's words, and how a time of day is written (§21): *Ingia kazini* and *Toka kazini*, as *Toka* alone is logging out; times as `07:55`, never Swahili time (Jack's choice; 04 v1.64). Marked **(v1.24)**.

**Changes in v1.23** (11 Nov 2026, ATT-1): how an attendance event's time is trusted (§12): sent at once, the server's; sent later, the laptop's, unless a sign says its clock moved, and then none, with a flag. Each event names whose it is and keeps its evidence. One choice by Jack: clocking in needs no key, on any of the shop's laptops (§12; 04 v1.58). Marked **(v1.23)**.

---

## 0. How to read this

- A **domain model** lists the things the system knows about (**entities**), how they connect, and the rules that must always be true (**invariants**). It is not the database yet: `03-architecture.md` turns the modules into Django apps and tables. Field lists show the important fields only.
- Names in code are **English**; the UI is **Swahili** (§21).
- Tags: **[R1]** **[R1b]** **[R2]** **[R3]** **[Later]**, as in spec §10. **✚** = added beyond the spec.
- "→" means "belongs to".

## 1. Big ideas

1. **Everything belongs to a shop.** The shop is the tenant. A shop has sides. A record only ever points at records of its own shop.
2. **Documents in, ledgers out.** ✚ People make *documents*: a sale, a delivery, a stock count, a clock-in. When a document is confirmed, the **server** writes *ledger rows*. Documents have a status; ledger rows are never rewritten. A document is everything that happened in one action — a sale with its lines, the payments taken with it, its debt and its approvals — and the server posts it in one transaction **(v1.1)**.
3. **Four ledgers.** Every number the owner cares about is a sum over one of them:
   - **Stock** — `StockMovement`: what came into and left each place.
   - **Money** — `Payment` and `MoneyMovement`: what landed in or left each drawer, Lipa Namba and bank account.
   - **Balances** — `BalanceEntry`: what each customer, partner and supplier owes, or is owed.
   - **Attendance** — `AttendanceEvent`: every clock-in and clock-out.

   Mistakes are fixed with new rows that point at the wrong one (money rows can only be voided, with a reason). History is never rewritten.
4. **Expected vs actual → Flags.** ✚ The system works out what *should* be there; a person records what *is* there. A difference beyond the tolerance becomes a **Flag** in one review queue, with names. Drawers, counts, deliveries, transfers, open bags and production all use it.
5. **Snapshots.** A record copies the values it was made with — price, floor, unit size, buying price, daily rate, rule values, formula version — so changing a setting never changes history.
6. **Dated settings.** Every rule and rate is a row with a start date. A change is a new row; the old one stays.
7. **Offline facts are accepted, then checked.** ✚ A sale made offline already happened: the money changed hands. The server never rejects it. If it breaks a rule only the server can check (stock, a duplicate code, a credit limit, a suspended worker), the server raises a Flag.

### Common fields

Every entity, except the global ones (`User`, `Unit`) and the `Shop` itself, has **(v1.3)**:

| Field | Meaning |
|---|---|
| `id` | UUIDv7 (time-ordered, so database indexes stay fast). Made on the device for counter records, on the server otherwise. |
| `shop` | The tenant. |
| `created_at`, `created_by` | When, and who (a `StaffMember`; empty for rows the system makes **(v1.4)**). |
| `updated_at`, `updated_by`, `version` | For office records that can be edited. An edit sends the `version` it read, so two people editing at once can't overwrite each other. ✚ |

Records made at the counter also have `device`, `device_seq` (a counter per device: a gap means a missing record, and a time that runs backwards against it means a changed clock ✚), `client_time` (the device clock, not trusted) and `received_at` (server time).

**Time:** `occurred_at` = when it happened in the shop; `recorded_at` = when it was entered; `business_date` = the shop's local date (Africa/Dar_es_Salaam). Stored in UTC, shown in shop time.

**Numbers:** money is an exact decimal with 2 places in the shop's currency (TZS), shown without decimals; a line total is rounded half-up to the rounding step *(default: 1 shilling)*. Quantities are exact decimals with 3 places in the product's base unit. Never floats.

**Links:** a generic link — a ledger row's `source`, a flag's `subject` — is stored as a short type code plus a UUID **(v1.1)**. Two infrastructure tables sit outside the domain modules: the change log that devices pull from, and per-shop counters (03 §5.1, §6.4).

## 2. Key decisions

Each is an ADR in `docs/adr/`: D1 = ADR-0001 … D14 = ADR-0014 **(v1.2)**. "Cost" = how hard it is to change later.

**D1 — A side is a section of one shop.** (confirmed)
Sides share products, prices and contacts. Each side has its own stock, drawer, staff roles and debts. A second branch one day = more sides, grouped under a branch.
*Why:* matches how MPC works; cross-side sales and combined debts stay simple. *Cost:* high.

**D2 — Stock is kept per stock location.** ✚
R1 has exactly one location per side, created automatically and hidden in the UI.
*Why:* store-room counts (Later) and transfers come free, with no ledger migration. *Cost:* high.

**D3 — A sale belongs to one side; a bill groups sales.** (confirmed)
When a customer takes goods from both sides and pays once, one **bill** holds one sale per side (R2).
*Why:* each side's stock, money and debts stay separate by design. *Cost:* high.

**D4 — Credit is the unpaid part of a confirmed sale.**
It is posted as a `debt` in the balance ledger, held by a named contact with a phone. The balance ledger only holds debts and what settles them — like the madeni book. Customers, partners and suppliers all use it.
*Why:* spec §8.2; one balance system. *Cost:* high.

**D5 — Repayments clear the oldest debt first.** (confirmed)
Starting on the side where the customer pays; staff can pick specific debts. Each match is stored.
*Why:* exact "who owes what, since when"; ends arguments. *Cost:* high.

**D6 — Anything charged to a customer is a sale.** ✚
Goods, machine services and job charges all go through `Sale`.
*Why:* one path for prices, bargaining, payments, credit, receipts and reports. *Cost:* medium.

**D7 — IDs and numbers are made on the device.**
UUIDv7 IDs, and human numbers like `D2-0457` (side, device, counter).
*Why:* an offline device can't ask the server for the next number, and a printed slip must stay valid. *Cost:* high.

**D8 — Documents in, ledgers out.** ✚
Devices send documents; only the server writes ledger rows.
*Why:* business rules live in one place, and re-sending is safe. *Cost:* high.

**D9 — Stock leaves when goods are handed over.**
For a normal sale that is the moment it is confirmed; "collect later" holds it until pickup. MPC ingredients in a job leave when the job starts.
*Why:* the system matches the shelf, and it works even if loaders have no device. *Cost:* medium.

**D10 — The stock number never blocks a real sale.** *(default)*
Negative stock is warned at once, and flagged if it is still negative at day close.
*Why:* a shop that can't record a real sale stops using the system. *Cost:* low (a setting).

**D11 — Profit uses the last buying price.** *(default)*
For drugs, the batch's own cost. It is copied onto every sale line; no cost = "unknown".
*Why:* simple and honest. Switching to average cost later only affects new lines. *Cost:* low.

**D12 — One person is one user.** ✚
A `User` can belong to several shops; the shop membership (`StaffMember`) holds the PIN. PIN login only works on registered shop devices.
*Why:* the same person can work at MPC and in the demo shop; a PIN is useless off the shop's devices. *Cost:* high — Django's user model must be fixed before the first migration.

**D13 — Every rule is a dated setting.** ✚
*Why:* "a change applies from a date forward" (spec §5) works the same everywhere. *Cost:* medium.

**D14 — Practice mode is a separate practice shop.** ✚
A copy of the shop's products, with fake customers and money.
*Why:* shop isolation already guarantees practice never touches real money. *Cost:* low.

## 3. Map

```
Shop
├── Side (Drugs, Foods)
│   ├── StockLocation ─ StockMovement* ─ StockBalance
│   ├── PaymentAccount (drawer) ─ DrawerSession ─ MoneyMovement*
│   ├── Sale ─ SaleLine;  Payment* ─ PaymentAllocation ─ Sale
│   ├── Delivery, StockCount, Return
│   └── Job, Exchange, ProductionRun, Transfer, BagOpening   (R2)
├── Product ─ SellingUnit ─ Price;  ProductSide;  Batch;  ProductCost
├── Contact ─ BalanceEntry* ─ Allocation;  ContactBalance
├── StaffMember ─ RoleAssignment;  AttendanceEvent*;  PayRate;  Advance*;  PayCorrection* **(v1.73)**;  Payslip* ─ PayslipLine*, PayslipPayment* **(v1.72)**
└── Device ─ DeviceOutage;  Setting, Flag, AuditEvent, EditEvent, Attachment, ImportJob

* = ledger (append-only)
```

`PairingRequest` sits outside the tree: it belongs to no shop until a manager confirms it (§5) **(v1.11)**.

A full diagram for GitHub is in Appendix A.

## 4. Shop & setup — module `shops`

**Shop** [R1] — one business (the tenant).
- `name`, `code`, `timezone`, `currency` (TZS), `default_language` (sw)
- `code`: 2–10 capital letters, unique — the short form people already say, like `MPC` (confirmed) **(v1.3)**
- `currency` is fixed once the shop exists: amounts don't carry their own currency, so a change would relabel every one of them (confirmed) **(v1.3)**
- `kind`: `live` | `demo` | `practice` ✚, fixed once the shop exists **(v1.3)**; `practice_of` → a live Shop (ADR-0014) **(v1.3)**
- `status`: `active` | `suspended`

**Side** [R1] → Shop (D1)
- `name`, `code` (one letter used in numbers: D, F)
- `code`: one capital letter, unique within the shop — two sides with one letter would print the same numbers **(v1.5)**
- `sale_flow`: `one_screen` | `writer_cashier_loader`
- `is_live` — each side is switched on in settings (spec §11); a new side starts switched off **(v1.5)**
- `band`: `blue` | `striped`, the band under the top bar that tells a worker at a glance which side a screen is for; blue unless told otherwise, and the owner picks it in settings. A field of the side, not a dated Setting: a colour has no "from 1 December" and changes nobody's pay **(v1.31)**
- [Later] `branch` → Branch, for a second site

**StockLocation** [R1] ✚ → Side (D2)
- `name`, `is_default`. R1: one per side, automatic, hidden. At most one default per side **(v1.5)**.

`Device` moved to module `people` (§5) in v1.1: it is access control.

**PaymentAccount** [R1] → Shop — where money lands.
- `kind`: `cash_drawer` | `mobile_money` | `bank`; `name`, `provider`, `number`, `sides`, `status`
- MPC: one cash drawer per side; one Lipa Namba shared by both sides (each payment still records its side); bank accounts.
- `sides` is kept as one link row per side (`PaymentAccountSide`), each with its shop like every record (T1) **(v1.5)**.
- A cash drawer has no `provider` and no `number`; a Lipa Namba or a bank account has both **(v1.5)**.
- `status`: `active` | `archived` (§14) **(v1.5)**

**Setting** [R1] ✚ → Shop (optional Side) — one dated rule value (D13).
- `key` (from a fixed list in code, each with a type, a default and a scope: one value for the whole shop, or one a side may override **(v1.7)**; since SHOP-3, a side's rule is set one side at a time **(v1.28)**), `value`, `effective_from`, `note`. Who set it is the row's `created_by` (§1) **(v1.7)**.
- In force on a date = the latest row with `effective_from` ≤ that date. On one date, the row written last wins (`created_at`, then `id`), so a mistake is fixed with a new row **(v1.7)**. A side row beats a shop row, even an older one, and only for a key a side may override **(v1.7)**. Devices need each row's `created_at` to pick the same row offline **(v1.7)**.
- A new value is a new row, written only through `set_setting` (SHOP-3), from the shop's today on: a row for a past day would change what that day answers, and the fines and the draft pay run worked out from it (Jack, 15 Nov 2026). The one exception is the demo's seed, on the demo alone, which makes a new shop each morning, with no day worked out yet, and starts its rules on the 1st of last month (three weeks back until DATA-2 **(v1.76)**); it says so by name (`as_the_demo_seed`), so the superuser and other system jobs are still refused (DATA-8) **(v1.52)**. A side's rule (`cash.tolerance`, `count.tolerance_pct`, `expiry.alert_days`, `stock.block_negative`) gets a row per side, never one for the whole shop: since a side row beats even a newer shop row, a shop value written later would be hidden behind a side's old one, and nobody would see why (Jack, 15 Nov 2026) **(v1.28)**.
- A money rule (the late fine, the rounding step, the drawer's tolerance) is whole shillings: stored with two places, as every amount is, but always zeros, as the shop's money has no cents and every screen writes money without them; a value with cents is refused (`setting.value_invalid`) (Jack, 16 Nov 2026) **(v1.30)**.
- Examples: `attendance.on_time_until` 07:35 · `attendance.late_fine`, 0 until the owner types one **(v1.32)** · the other rules of the attendance day (§12) **(v1.32)** · `cash.tolerance` · `count.tolerance_pct` · `expiry.alert_days` 90 · `stock.block_negative` false · `money.rounding_step` 1

## 5. People & access — module `people`

**User** [R1] — one human, across shops (D12). Global.
- `full_name`, `phone` (optional, unique, +255…), `email` (optional, for password users too: the owner sets a first or forgotten password face to face, and the person chooses their own at the next login; anyone who has an email may also reset by an email link through django-allauth **(v1.14)**), `password` (optional: only for people who log in from their own phone), `must_change_password` (on while the password is one someone else typed: the person reaches no office screen until they choose their own **(v1.15)**), `language`, `font` (`default` or `second`: the person's own choice, which follows them to every device, ADR-0039 **(v1.20)**)

**StaffMember** [R1] → Shop, User — a person's job at one shop.
- `display_name`, `photo` (optional: the PIN login screen shows the face, with the full name and the nickname under it **(v1.60)**; without one, the full name in large letters with the nickname under it) **(v1.4)** (on the laptops, only the photos of people with a PIN, who have a tile to show it on; someone who gets a PIN gets their face there with it; Jack: A **(v1.61)**) (the job's own, an Attachment of kind `staff_photo` (§13): a person who works at two shops has one at each, as a file belongs to one shop) **(v1.57)**, `pin` (hashed), `job_title`, `started_on`, `left_on`
- `status`: `active` ⇄ `suspended` → `left`. Never deleted. `left` is final: a person who comes back gets a new `StaffMember`, so the old one keeps its history **(v1.4)**.
- One current job (not `left`) per person per shop. Nicknames are unique among a shop's current staff, whatever the letter case: the login screen and receipts show them **(v1.4)**.
- `left_on` is set exactly when the status is `left`: never before `started_on`, and never after the shop's today, because leaving takes effect at once **(v1.4)**.
- PIN: 4 digits, not 1234 and not four of a kind, hashed with Argon2 plus a server secret (03 §5.9). `pin_changed_at` tells devices to drop their offline check. A person who has left gets none **(v1.4)**. Five wrong PINs lock that person on that device for a minute, doubling each time, up to an hour; a new PIN lifts the lock, and ends the sessions made with the old one. `PinLock` keeps the count, one row per person per device: only the system moves it, and it names nobody **(v1.16)**.

**Role** [R1] → Shop — a named bundle of permissions. Copied from templates (Owner, Manager, Seller, Order writer, Cashier, Worker — spec §6); the owner can edit them.
- `template` (the one it was copied from; blank for a role an owner makes later), `name` (blank on a copied role: the screens show the template's name), `permissions` (its codes, one list). One role per template per shop. The six templates hold what Jack chose for MPC; they live in code, beside the codes (03 §5.8) **(v1.10)**.

**RoleAssignment** [R1] → StaffMember — `role` + `side` (empty = all sides, a side added later included). Given once per side, "all sides" included, and never to someone who has left **(v1.10)**.

**PermissionGrant** [R1] → StaffMember — one extra `permission` for one person, optionally on one `side`. Given once per side, as a role is, and never to someone who has left; a suspended person may still be given a role or a permission, which counts once they are brought back **(v1.10)**.

**Who may give** a role or a permission **(v1.10)**: someone with `staff.manage` on that side, and only codes they hold there themselves, so a manager handed `staff.manage` to add a loader can't make himself Owner (Jack, PPL-3). The system or the superuser sets up a shop's first owner.

**How a role or a permission ends** **(v1.39)**: taking one away is an edit of its row, never a delete: the row stays, marked ended, with who, when and why (PPL-7). An ended row counts nowhere: not in what the person holds, nor in what they were given. The same role or permission can be given again later, as a new row. A person who has left keeps theirs as they were, as history.

**Who may take a role or a permission away** **(v1.39)**: taking one away changes what a person may do, as a suspension does, so the PIN's rule applies (Jack, 19 Nov 2026: A), not the giver rule. Someone with `staff.manage` on the whole shop, who holds every key the person was given. Never their own: a manager who took away his own role by a slip of the finger would lock himself out. An owner's, or a person's who can open the admin, only by the superuser. Not a person who has left; a suspended one, yes. Every end asks why.

**The Owner role** **(v1.39)**: given and taken away only by the superuser (Jack, 19 Nov 2026: A), as an owner's PIN and password are. Whoever holds it can be suspended or changed only by the superuser, so a manager who held every key and gave himself the Owner role could no longer be stopped by the owner.

**Who may set a temporary password** **(v1.15)**: whoever sets a person's password can log in as them, so this is the giver rule for a whole person (Jack, AUTH-6). Someone with `staff.manage` on the whole shop: the owner, or someone that key has been handed to. Only for someone who holds no key the setter lacks, side by side, counting everything they were given even while suspended. Never for themselves, who change their own with the current password. Only the superuser, in the admin, for an owner, or for someone who can open the admin. Never for someone with no phone and no email, who could not log in with it. A job at another shop isn't looked at until AUTH-7, as a visit reads no other shop's rows. While a temporary password is open, a key its setter lacks is not given: the person chooses their own first, or someone holding that key sets a new one, so the setter gains nothing by knowing it. Honest limit: a setter who logs in as the person and chooses a new password themselves takes the mark off, and no system can tell who typed it. So before giving someone a big key, the owner sets a fresh password for them.

**Who may set a PIN** **(v1.17)**: whoever sets a person's PIN can log in as them, so the same rule applies (Jack, AUTH-4's review). Someone with `staff.manage` on the whole shop, who holds every key the person was given. Never their own. An owner's, or a person's who can open the admin, only by the superuser.

**Who may suspend, bring back or mark left** **(v1.35)**: a suspension stops a person working at once, and a leaving is final, so the PIN's rule applies *(default)* (PPL-4). Someone with `staff.manage` on the whole shop, who holds every key the person was given, so a manager can't suspend the owner. Never themselves. An owner's, or a person's who can open the admin, only by the superuser. Who may is asked once both people's rows are locked: when two managers suspend each other at once, the first wins, and the second, now suspended, holds nothing and is refused (Jack, AUTH-8).

**Who may fix a worker's details** **(v1.36)**: their full name, nickname, job title, first day and phone, typed wrong. A phone is a login name, so whoever sets it could then set a temporary password and log in as the person: the PIN's rule applies *(default)* (PPL-10). Someone with `staff.manage` on the whole shop, who holds every key the person was given. Never their own. An owner's, or a person's who can open the admin, only by the superuser. Not a person who has left; a suspended one, yes. Every change asks why, and writes an audit line with each field before and after (Jack, 18 Nov 2026: A): the full name and the phone are the person's, across shops, and no shop's edit history can keep them. A phone another person has is refused, saying only that it is in use. A phone that is a person's only way in, as they have a password and no email, may change, as they then log in with the new number and the same password, but is never taken off: they could never log in again (Jack, 18 Nov 2026: A) **(v1.37)**.

**Who may set a worker's photo** **(v1.57)**: whoever may fix their details, the PIN's rule (Jack, PPL-9): someone with `staff.manage` on the whole shop, who holds every key the person was given. Never their own. An owner's, or a person's who can open the admin, only by the superuser. Not a person who has left. A new photo takes the old one's place: the old one's file is removed, and its row stays, saying who added it and who removed it. A new photo names the one its page showed: one set or taken off since is not replaced, and whoever asked is told it changed (Jack: A) **(v1.59)**. Taking a photo off asks why, and names the photo that was seen: one set since stays, and whoever asked is told it changed **(v1.58)**. On the demo no photo is kept, as every visitor there sees what one saves (Jack).

**A person hired again** **(v1.38)**: one whose job at a shop ended, and who is hired there again, comes back as the same person, with a new job (PPL-11): their history and their login stay one, and the old job keeps what it said. Who may is the add's, `staff.manage` on the whole shop *(default)*, as they come back with no role, key or PIN, so whoever hires them gains nothing over them. Not while they work at another shop, until AUTH-7. The first day is never before the old job's last day; the same day may be, so a leaving marked by mistake is mended at once *(default)*. A person the superuser switched off may be hired again, and stays off: only the superuser switches a person on (Jack, 18 Nov 2026: A). A phone typed for a new worker that is such a person's finds them; any other phone a person has is refused as in use, saying nothing of whose, and never joins them to the shop, as whoever joins a person could then set their PIN or a temporary password and log in as them.

**Who may set a pay rate** **(v1.49)**: whoever sets a worker's rate sets their pay, so the PIN's rule applies *(default)* (WAGE-1). Someone with `staff.manage` on the whole shop, who holds every key the worker was given, and `settings.manage` on the whole shop too, the key to the shop's rules and rates, so a manager handed `staff.manage` to reset PINs can't change anyone's pay *(default)*. Never their own. An owner's, or a person's who can open the admin, only by the superuser. Not a worker who has left. Seeing a worker's rates needs the same two keys, as whoever sees a worker's pay should be whoever may change it: a manager handed `settings.manage` only to change the late fine sees nobody's pay (Jack, WAGE-1's review: A) **(v1.50)**.

**What a person holds** **(v1.10)**: on a side, the codes of every role and grant given on that side, plus those given on all sides; for an action on the whole shop, only those given on all sides. A person who is suspended, or has left, holds nothing; brought back, they hold it all again. A role or a permission that ended counts nowhere; a record made offline is checked against what its maker held when it was made, by the device's clock, as their status is (X2), so a sale made before a role was taken away, and synced after, breaks no rule **(v1.39)**. A key given after the record counts for it, as only a slow laptop clock could put a record before its key, unless that key had been taken away by then: a sale made between a key's end and its return breaks the rule, whichever role or extra key gives it back **(v1.41)**.

**Permissions** are fixed codes in code (not a table). A new code reaches the shops that already have their roles through a data migration: their Owner gets it, and their Manager unless it is one of the owner's own (03 §5.8) **(v1.10)**, five of them since `meals.record`: the day's final approval, the pay's approval, the shop's rules, who works there, and the meal money **(v1.64)**:
`sale.write` · `sale.take_payment` · `sale.hand_over` · `sale.bargain` (down to the floor) · `sale.below_floor_approve` · `sale.jumla_switch` · `sale.cancel` · `sale.refund` · `credit.give` · `credit.approve` · `debt.view` · `debt.adjust` · `price.change` · `cost.view` (buying prices, profit) · `product.manage` · `contact.manage` · `stock.receive` (complete a delivery, with its buying prices) · `stock.weigh` (weigh goods as they arrive: any role may have it, and it shows no buying price) **(v1.10)** · `stock.loss` · `stock.count` · `stock.count_approve` · `stock.transfer` · `money.expense` · `money.advance` (type an advance, and cross out a wrong one, on the whole shop, never one's own) **(v1.68)** · `money.withdraw` · `drawer.count` · `drawer.confirm` · `drawer.approve` (approve the day) · `staff.manage` · `attendance.manage` · `meals.record` (type the day's meal money, and cross out a wrong one, on the whole shop) **(v1.64)** · `pay.run` (hand out an approved month's pay, and cross out a payment marked by mistake, on the whole shop, with the two keys of pay, never one's own) **(v1.72)** · `pay.approve` · `settings.manage` · `device.manage` · `flag.review` (resolve or dismiss a side's flags) **(v1.8)** · `report.view` · `job.manage` (R2) · `production.run` (R2)

**Approval** [R1] ✚ → Shop — a permitted person says yes on the spot.
- `action`, `subject`, `requested_by`, `approved_by`, `method`: `pin_here` (they type their PIN on the same device; works offline) | [Later] `remote`; `note`
- Used for below-floor prices, credit over a limit, cancellations, refunds, debt adjustments, attendance fixes and backdating.

**Device** [R1] ✚ → Shop — a registered shop laptop or phone. (Moved here from `shops` in v1.1.)
- `name` ("Laptop ya Dawa"), unique in the shop whatever the letter case **(v1.11)**; `code` (used in numbers; never reused: the shop's own counter gives it **(v1.11)**); `home_side`
- `status`: `active` ⇄ `blocked` **(v1.11)**; `last_seen_at` (the last time its key reached the server, blocked or not, kept to the nearest 5 minutes and outside the edit history **(v1.12)**), `last_synced_at`, `last_device_seq`; `unsent_count` and `app_version`, reported at each sync **(v1.1)**; `last_device_seq` is the number its next record should follow, and `unsent_count` the records it holds besides the push that reported it; all four outside the edit history, as they move at every push **(v1.22)**; `clock_error`, its clock minus the server's at its last push, empty before its first, moved and kept like them **(v1.26)**
- The hash of its device key, never the key (03 §5.9). Who confirmed it is the row's `created_by` (§1) **(v1.11)**.
- Only active devices allow PIN login and offline work.
- Blocking and unblocking need someone with `device.manage` on the device's home side, and a reason, written in the audit trail (T3). Unblocking keeps the device's key, so the records it holds can still arrive (Jack, AUTH-1) **(v1.11)**.
- Renaming needs `device.manage` on the home side too, and the `version` that was read: a rename made on an old copy is refused (§1). Only the name changes; the code never does **(v1.13)**.
- Whoever works on a side sees its devices, a seller included, with their names and when each was last seen, but changes none of them (Jack, AUTH-5) **(v1.13)**.

**PairingRequest** [R1] ✚ (no shop) — a device waiting for a manager's yes **(v1.11)**.
- `code` (8 characters with no look-alikes such as 0/O or 1/I, valid 10 minutes, works once), `expires_at`, the hash of the device's key while it waits, and, once confirmed, the `Device` it became. Confirming moves the hash to the `Device`: from then on the request holds none (Jack, AUTH-2) **(v1.12)**.
- No shop: until a manager confirms it, the device belongs to no shop, and anyone may ask. Confirming needs `device.manage` on the home side chosen, and makes the `Device` in the manager's own shop (T1).

**DeviceOutage** [R1] ✚ → Device — one offline period the device recorded: `started_at`, `ended_at`, reported at the next sync **(v1.1)**. Feeds the sync health page and the R2 decision on a local hub (03 AD16). Its id is made on the device, so a resent report keeps it once; its times are the device's clock, kept as reported, and the row is never changed (T2) **(v1.22)**. A period begins when the device can't reach the server and ends when the server answers again; one the device's app lost sight of, closed or asleep, ends where the app last saw it **(v1.26)**, and says its end is unknown (`end_unknown`): the device may have gone off, its battery flat in a power cut, so the cut may have lasted far longer (Jack) **(v1.27)**.

## 6. Products & prices — module `catalog`

**Unit** [R1] — global, fixed: `kg`, `L`, `pcs`, `m` (pipes, rope ✚).

**Product** [R1] → Shop — one product list per shop.
- `name`, `other_names` (search words in Swahili and English), `kind`: `goods` | `service` (R2), `base_unit`
- `base_unit` is kept once a selling unit (archived ones too) or a buying price counts in it: switched from kg to litres, Pumba's "Mfuko 50 kg" would be 50 litres and its buying price a price per litre (Jack, CAT-2's review: A) **(v1.81)**.
- `tags`, `barcodes` (scanning Later), `tracks_batches` (drugs), `prescription_only`
- `status`: `active` ⇄ `archived` (with a reason and a name)
- `photo` **(v1.82)**: the one photo it shows, on its page and its box on *Bidhaa*, an `Attachment` (§13), or none (CAT-8). Set or taken off by whoever holds `product.manage` on every side it is sold on, as any change of it; a new one takes the old one's place, whose file goes and whose row stays. Its version stays as it is, so a *Badilisha* half-typed on another screen still saves. None for a stopped product.

**Tag** [R1] → Shop — `group` (`animal` | `use` | `brand` | `type`), `name`, `synonyms`. Powers searches like "dawa ya kupe".

**ProductSide** [R1] → Product, Side — the product on one side: `sold_here`, `shelf_label`, `reorder_level`, `reorder_qty`.

**Who may add or change a product** **(v1.77)**: someone with `product.manage`, checked on the product's sides, never on the whole shop (Jack, CAT-1: B). Adding a product needs it on every side the product starts on, so an Order writer on one side may add that side's products. Changing a product's own fields or its tags, archiving it or bringing it back needs it on every side the product is sold on: a change to a product on both sides reaches both, so a writer on one side alone can't rename or hide it. A side's own row (`ProductSide`) needs it on that side alone, and putting the product on a new side needs it on the new side. A product is sold on one side at least: taking it off its last side is refused, and it is archived instead. Taking it off one side asks no reason: who and when are kept in the row's history (Jack, CAT-1's review: B) **(v1.79)**. `price.change` follows the same rule (CAT-2). A selling unit is part of the product: adding or changing one needs `product.manage` on every side the product is sold on; a price, `price.change` on every one; a buying price is read with `cost.view` on every one, and typed with `cost.view` and `price.change` both (CAT-2) **(v1.80)**.

**Who may add or change a tag** **(v1.78)** *(default)*: a tag is the whole shop's, one list of words for both sides' searches. Adding one needs `product.manage` on a side at least, as a new word changes no product; changing one, its name or its synonyms, needs it on each side of the shop, as it changes how every product carrying it is found. A product's tags are a change to the product: the rule above. A tag taken off a product stays as a link switched off, never deleted, and asks no reason, as for a side (Jack: B) **(v1.79)** (CAT-1).

**SellingUnit** [R1] → Product — a way of selling: "Mfuko 50 kg", "Kilo", "Chupa 100 ml".
- `name`, `factor` (base units in one: 50, 1, 0.1), `is_weighed` (decimal quantities), `barcode`, `is_default`, `status`
- `word_one` and `word_many`: the words stock is written with, "mfuko 1", "mifuko 26", both typed by the shop, as no rule turns one into the other ("chupa", "chupa") **(v1.80)**.
- The factor and the product are fixed once the unit is saved (P1): a new size is a new unit, the old one archived. One default per product, the first added; the default is never archived **(v1.80)**.

**Price** [R1] → SellingUnit — a dated price row.
- `retail`, `jumla` (empty = none), `floor` (empty = no bargaining), `effective_from` (can be in the future), `note`. Who set it is the row's `created_by` (§1) **(v1.7)**.
- Current price = the latest row with `effective_from` ≤ now. Of two rows on one day, the one written last counts, so a typo made this morning is fixed with one more row for today, as a setting is (§4) **(v1.80)**.
- Whole shillings above 0, as the shop's money has no cents (§4); from today or a day to come, never a day gone by **(v1.80)**.

**ProductCost** [R1] → Product — a dated buying price per base unit.
- `cost`, `effective_from`, `source`: `delivery` | `opening_count` | `manual` | `import`
- Only `cost.view` sees it. No row = unknown.
- Whole shillings above 0, dated as a price is, the same-day fix included **(v1.80)**.

**Services** [R2] are products of kind `service`, base unit kg, one selling unit "kg" priced per kg. They never have stock.

## 7. Stock — module `inventory`

**StockMovement** [R1] — the stock ledger. Append-only.
- `location`, `product`, `batch`, `quantity` (signed, base units), `type`, `unit_cost` (per base unit; empty = unknown), `occurred_at`, `source` (the document), `reason`, `recorded_by`, `reverses`

| Type | Sign | Written when | Release |
|---|---|---|---|
| `opening` | + | opening count approved | R1 |
| `receipt` | + | delivery completed | R1 |
| `sale` | − | goods handed over (job: when it starts) | R1 |
| `sale_return` | + | return | R1 |
| `loss` | − | loss button: spilled, damaged, expired, missing, other | R1 |
| `count_adjustment` | ± | count approved | R1 |
| `reversal` | ∓ | fixing any row | R1 |
| `transfer_out` / `transfer_in` | − / + | transfer sent / received | R2 |
| `production_use` / `production_output` | − / + | production run done | R2 |
| `exchange_in` / `exchange_out` | + / − | exchange | R2 |
| `supplier_return` | − | goods sent back to a supplier | Later |

**StockBalance** [R1] ✚ — the running total per location × product × batch, updated in the same database transaction as each movement.
*Why:* adding up a growing ledger on every search gets slow. The ledger stays the truth: the balance can always be rebuilt, and a nightly check flags any mismatch.

**Batch** [R1] → Product — one lot of a batch-tracked product.
- `lot_number`, `expiry_date` (empty = unknown → flagged), `supplier`, `unit_cost`, `first_received_at`. Unique per product + lot + expiry.

**Delivery** [R1] → Side, StockLocation — goods arriving from a supplier.
- `supplier`, `supplier_doc_no`, `arrived_at`, `received_by`, `photos`
- `status`: `pending_details` → `completed` | `cancelled`
- `payment`: `paid` (a `supplier_payment` money movement) | `on_credit` (R1: marked only; R2: posted as `supplier_credit`) | `mixed`
- Lines: `product`, `selling_unit`, `qty_on_paper`, `qty_received`, `cost` (per selling unit), `lot_number` + `expiry_date` (drugs), `note`
- **Weighing** **(v1.10)**: goods that arrive are weighed on the shop's scale before they go in, a few sacks at a time (Jack). Each weighing is a number of sacks and the kg the scale shows; the device adds them up at once, offline too, and the line's `qty_received` is the total kg: 3 sacks 152.5 kg + 2 sacks 101.0 kg + 1 sack 50.4 kg = 6 sacks, 303.9 kg, never 6 × 50. Weighing needs `stock.weigh`; adding the cost and completing the delivery needs `stock.receive` (§5).
- **"Received, pending"** = a photo and a note only. Nothing is posted until it is completed (next morning); its movements are dated at arrival.
- Completing posts `receipt` movements and new `ProductCost` rows, and flags paper-vs-received differences. [R2] If the cost went up, the system suggests a new selling price.

**StockCount** [R1] → StockLocation
- `kind`: `opening` | `daily` | `full` | `spot`; `status`: `open` → `submitted` → `approved` | `cancelled`; blind by default
- Lines: `product`, `batch`, `counted_qty` (the UI can take "bags + kg"), `counted_at`, `counted_by`, `expected_qty` (hidden until submitted), `difference`
- Approval posts `opening` or `count_adjustment` movements; differences beyond tolerance become Flags with the counter's name.
- **Daily 5** *(default)*: the system picks the products not counted for the longest, plus any with negative stock or an open flag.

**RestockRequest** [R1] → ProductSide — the "running low" button: `raised_by`, `note`, `status`: `open` → `ordered` → `closed`.
**Shopping list** = products at or below their reorder level, plus open requests.

**Transfer** [R2] — from one location to another; `status`: `sent` → `received` | `cancelled`; lines with `qty_sent` and `qty_received`. Differences → Flag.

**ProductionRun** [R2] → StockLocation — MPC grinding or mixing its own stock.
- `service`, `formula_version` (optional), inputs (product, batch, kg), `output_product`, `expected_output`, `actual_output`, `operator`; `status`: `planned` → `done` | `cancelled`
- Output cost = input cost ÷ output kg (unknown if any input cost is unknown). Loss beyond tolerance → Flag.

**BagOpening** [R2] → StockLocation — "I opened a new bag for loose sale": `product`, `selling_unit`, `opened_at`, `opened_by`.
Loose kg sold until the next opening is compared with the bag size; beyond tolerance → Flag naming who sold loose kg in that window. It moves no stock (stock is already in kg).

## 8. Contacts & balances — module `contacts`

**Contact** [R1] → Shop — anyone the shop deals with by name. One record can be customer, supplier and partner at once.
- `name`, `phones` (first = main, stored as +255…), `whatsapp`, `place`, `kind`: `person` | `business` | `institution`, `tin`
- `is_customer`, `is_supplier`, `is_partner` (R2), `default_price_tier`: `retail` | `jumla`
- `credit_limit` (empty = none set *(default)*), `notes`, `status`: `active` ⇄ `archived`, `merged_into` (for duplicates made offline)
- [R3] `user` — customer login
- A walk-in sale needs no contact. Credit always needs a contact with a phone.

**BalanceEntry** [R1] → Contact, Side — the balance ledger (D4). Append-only.
- `kind`, `amount` (signed: **+ the contact owes the shop; − the shop owes the contact**), `occurred_at`, `description` (e.g. "2 × Mfuko pumba 50 kg"), `source`, `recorded_by`, `approval`, `reverses`

| Kind | Sign | From | Release |
|---|---|---|---|
| `debt` | + | the unpaid part of a confirmed sale | R1 |
| `repayment` | − | a payment from the contact (one entry per side it clears) | R1 |
| `return_credit` | − | goods returned from a credit sale | R1 |
| `opening_balance` | ± | debts imported at launch (with the original date if known) | R1 |
| `adjustment`, `write_off` | ± | a manual fix, with approval and a reason | R1 |
| `supplier_credit` | − | a delivery taken on credit | R2 |
| `supplier_payment` | + | money paid to a supplier against their credit | R2 |

Balance per side = the sum of its entries; combined = the sum over sides.

**ContactBalance** [R1] ✚ — the running balance per contact × side, updated in the same transaction as each balance entry; rebuilt from the ledger and checked nightly, like `StockBalance` **(v1.1)**. Devices pull it.

**Allocation** [R1] — which settlement cleared which debt (D5).
- `from` (repayment, return credit, write-off) → `to` (debt, opening balance), `amount`
- Default: the oldest open debt on the paying side, then the other sides. Staff can pick instead.
- A device may suggest allocations offline; the server allocates again at posting (oldest first), unless staff picked specific debts **(v1.1)**.
- Open amount of a debt = its amount − its allocations. Aging buckets: 0–30, 31–60, 61–90, 90+ days.
- A repayment with nothing left to clear stays as customer credit (a negative balance) and clears the next debt automatically.
- [R2] Supplier balances work the same way, mirrored.

**Partners** [R2] — a contact with `is_partner`. Goods a partner takes = a sale to the partner on credit. When a partner delivers to a customer and collects the money for MPC, the sale's `debt_holder` is the partner: they owe MPC until they bring the money.

## 9. Selling — module `sales`

**Sale** [R1] → Side — one purchase on one side (D3, D6).
- `number` (e.g. `D2-0457`), `channel`: `counter` | `phone` (R2) | `online` (R3)
- `customer` (empty = walk-in), `customer_name`, `customer_phone`
- `price_tier`: `retail` | `jumla`
- `status`: `draft` → `awaiting_payment` → `confirmed` → `completed` | `cancelled` (§14)
- `written_by`, `confirmed_by`, `handed_over_by`, each with its time
- `handover`: `now` *(default)* | `collect_later`; [R2] `collected_by_name`, `collected_by_phone`
- `debt_holder` (default = the customer), `credit_approval`, `efd_receipt_no`
- `paper_receipt_no` ✚ — set when a sale is entered late from the numbered paper receipt book after a total blackout (03 §6.11) **(v1.1)**
- Totals (stored for speed, always recomputable): `list_total`, `discount_total`, `total`, `paid`, `credit`
- [R2] `bill`, `job`; cancel `reason`, `by`, `approval`

**SaleLine** [R1] → Sale
- `product`, `selling_unit`, `quantity` (in selling units; decimals if weighed), `factor` (copied), `base_qty` = quantity × factor
- `list_price` (copied from the tier's price when the line is written), `floor_price` (copied), `unit_price` (agreed)
- `line_total` = quantity × unit price, rounded; `list_amount` = quantity × list price, rounded the same way; `discount` = `list_amount` − `line_total`, so a line's list − discount is its total, in whole shillings **(v1.83)**
- `below_floor_approval`, `unit_cost` (copied by the server at posting — devices never hold buying prices **(v1.1)**: the batch cost for drugs, otherwise the latest ProductCost; empty = unknown)
- `batch_picks` (drugs: which batch, how much; earliest expiry first if nobody picks)
- [R2] `handed_over_at` per line

**PaymentAllocation** [R1] → Sale — `payment` → `sale`, `amount`. A sale's `paid` = the sum of its allocations. A payment can be allocated before confirmation (a deposit, e.g. on a job). (Moved here from `money` in v1.1.)

**Bill** [R2] → Shop — groups sales from different sides that one customer pays together. Holds the shared receipt and EFD number. Each sale keeps its own side, number, stock and debt.

**Return** [R1] → Sale
- Lines (sale line, quantity), `condition`: `resellable` | `damaged` (comes back in, then a `loss`), `reason`, `approved_by`
- `resolution`: `refund` (money out) | `exchange` (its value pays a new sale: payment method `returned_goods`) | `reduce_debt` | `deal` (an agreed amount; the difference is recorded)
- Posts `sale_return` movements, plus the money or balance rows needed.

**PrintLog** [R1] ✚ → Sale or Bill — `kind`: `slip` | `receipt`; `channel`: `printer` | `whatsapp`; `copy_no`, `by`, `at`. A reprint says **NAKALA / COPY**.

**Phone orders** [R2] are sales with channel `phone`. Typing the caller's number pulls up the contact: debt, last sale, formulas.

## 10. Money — module `money`

**Payment** [R1] → Side, PaymentAccount — money received from a customer or partner.
- `method`: `cash` | `mobile_money` | `bank` | `returned_goods` (no account)
- `amount` (what landed in the account), `cash_change_given` (cash out of the drawer when a mobile-money or bank payment was too big)
- `transaction_code` (required for mobile money and bank; stored in capitals, no spaces), `payer`, `payer_name`, `payer_phone`, `received_by`, `received_at`, `drawer_session` (for cash, or cash change)
- Void: the one-time void stamp — `voided_at`, `voided_by`, `void_reason`, `void_approval` (03 §5.6). A payment is valid until `voided_at` is filled, and void after it. There is no separate status column: the database lets a void change the stamp and nothing else, so a status could never be set. Voiding reverses everything the payment did **(v1.6)**.
- `duplicate_of` → Payment ✚ — an offline payment whose transaction code was already used is stored, linked to the first payment, and flagged **(v1.1)**
- Applied to sales (PaymentAllocation) and/or debts (repayment entries). Applied total = `amount` − `cash_change_given`.

`PaymentAllocation` lives in module `sales` (§9) since v1.1.

**DrawerSession** [R1] → Side, PaymentAccount (cash drawer) — one drawer's day. Approving it approves the side's day.
- `business_date`, `opened_by`, `opened_at`, `opening_cash`: the money found in the drawer when it was counted, at `opened_at`, in the morning before the first customer. A sale of the same day may still come before it: one just after midnight, or one made before an opening the server refused was typed again. Its cash is then already in the count **(v1.89)**. One per drawer and date (M9). A day nobody counted stays `open`, and the next day's drawer opens all the same **(v1.87)**
- Cash taken on a day nobody opened makes the day, with no opening, which a later opening fills: money already taken is never refused **(v1.87)**
- `status`: `open` → `counted` → `confirmed` → `approved` (the owner can reopen, with a reason)
- `counted_cash` (blind), `counted_by`, `cash_breakdown` (notes and coins, optional), `expected_cash` (worked out at count time), `difference`, `explanation`, `confirmed_by`, `approved_by`
- `report_snapshot` ✚ — the day's numbers, frozen at approval. "Send to boss" uses it.
- `mobile_money_check` (optional): the system's Lipa Namba total vs the phone's statement
- Opening the drawer works offline ✚; two openings of one drawer → a `drawer_conflict` flag **(v1.1)**: the first to reach the server counts **(v1.87)**
- The screen refuses an opening of 10,000,000 or more: a packet's code scanned into the box, or a zero too many **(v1.88)**; and one that starts with 0 with more digits after it, as a short code does, `01234565`; 0 alone is an empty drawer **(v1.89)**
- A wrong opening is put right by a manager alone, with a reason, both numbers kept (CASH-4) **(v1.87)**

**MoneyMovement** [R1] → PaymentAccount (+ DrawerSession for cash) — every other money in or out.
- `kind`: `expense` | `staff_advance` | `withdrawal` (owner takes cash, bank deposit) | `float_in` | `refund` | `supplier_payment` (R1: paying for a delivery; R2: also clears supplier credit) | `salary_payment` (R1b: money handed out from a drawer for a payslip, beside its `PayslipPayment`, §12, WAGE-6 **(v1.72)**) | `side_transfer` (R2: cash handed from one side's drawer to the other's)
- `amount` (positive; the kind sets the direction), `category` (expenses), `staff` (advances, salaries), `contact`, `description`, `photo`, `recorded_by`, `approval`
- Expense categories are a shop list.

**Expected cash** (spec §8.2) = opening cash + cash payments − cash change given + money in − money out, for the session, each only if it moved after `opened_at`: the opening already holds the cash from before it **(v1.89)**. A bag sold for 65,000 just after midnight, then 87,000 counted in the morning: the expected cash starts from 87,000. Adding the bag again would say 152,000, and the drawer would look 65,000 short.

**Inter-side due** [R2] (worked out, not stored) = money one side received for the other side's sales or debts, minus the `side_transfer`s already made.

## 11. Services, jobs, formulas, exchange [R2] — module `services`

**Formula** → Shop — a feed recipe: `name`, `owner` (a contact; empty = MPC's standard), `output_product` (optional), `status`.

**FormulaVersion** → Formula — `version_no`, lines (ingredient, share %; shares add up to 100). Editing a formula makes a new version; jobs keep the version they used. "Same as last time" = the customer's last job.

**Job** → Side — a machine order.
- `number`, `customer` (required), `services` (grinding, mixing, …), `formula_version`, `requested_qty`, `promised_at`, `operator`, `notes`
- `status`: `waiting` → `in_progress` → `ready` → `collected` | `cancelled`
- Inputs: `product`, `kg`, `source`: `customer` (their goods: kept apart, never in MPC stock) | `shop` (MPC stock: becomes lines on the job's sale)
- `output_kg` (weighed) → loss = input − output
- `sale` — the job's bill: service lines (kg × price per kg) + MPC ingredients. Payments any time — a deposit before, a debt after — with the same rules as any sale.
- `collected_by_name`, `collected_by_phone`

**Exchange** → Side — whole maize in, ground maize out, grinding paid.
- `customer` (optional); in: product + kg weighed; out: product + kg (= in × the exchange-rate setting); `sale` (the grinding charge)
- Posts `exchange_in` and `exchange_out`. The swap itself is not a sale, so sales reports stay true.

## 12. Attendance & pay [R1b] — module `staffpay`

**AttendanceEvent** → StaffMember — one clock-in or clock-out. Append-only.
- `kind`: `in` | `out`; `device`, its photo or `no_photo` **(v1.40)**, `client_time`, `trusted_time`, `time_check`: `server` | `device_ok` | `unverified` | `entered` **(v1.55)**
- **Its photo** **(v1.40)**: an Attachment of kind `clock_photo` pinned to the event (§13), taken by the laptop's camera at the tap, in or out. A tap is never refused for want of one: with no camera, a camera blocked or one that fails, it is saved with no photo, and `no_photo` says why: `no_camera`, `blocked`, `failed`, `old_app` for a laptop whose app had no camera yet, or `demo`, as a demo visitor's photo never leaves their laptop (Jack, ATT-3); or `entered`, for a tap entered in the office, which no camera saw **(v1.55)**.
- who entered it and why, when a manager enters it for someone: `created_by` and `entry_reason`, as built, not an `entered_by` of its own (below, **(v1.55)**); `void` (by, reason) — a one-time void stamp; nothing else on the event ever changes (T2) **(v1.2)**
- **A tap entered in the office** **(v1.55)**: a manager adds a tap a worker forgot (ATT-13), Juma's Toka at 18:45, *Alisahau kubonyeza Toka*. No laptop made it, so it has no `device`, number, laptop time or clock evidence; `created_by` is who entered it, as on every row, so there is no `entered_by` column; `entry_reason` says why. Its time is the minute typed on the shop's clock, trusted (`entered`): an Ingia added at 07:50 takes the late fine. A rule holds each event either a laptop's, with every fact a laptop gives and no entry reason, or the office's, with none of them, who entered it and why. On any of the job's days up to today but a Sunday, while attendance was switched on **(v1.56)**, never a minute still to come; for a worker suspended or gone too, where it counts as the manager's word, unlike a laptop's tap let through while suspended, which sends its day to review (X2) (Jack: A, ATT-13's review) **(v1.56)**.
- **Crossing out a tap** **(v1.55)**: a tap made by mistake is voided with who, when and why, and stays, struck through, counting for nothing (A2); it is never brought back, and a mistake is mended by adding a tap. Who may, for both fixes: `attendance.manage` on the whole shop, never on one's own taps (as a day, ATT-6). A fix never changes a decided day's decision, which the book never writes over: the day says a tap changed after it, for whoever looks to decide it again (Jack: A, ATT-13). The laptop never hears of a fix: the book lives on the server.
- **Offline time** ✚: an offline event keeps its device time plus evidence — its `device_seq`, the last server time the device saw, and the device's clock error found at the next sync. If time and sequence disagree (a later record with an earlier time), or the clock was wrong at sync, the event is `unverified` and flagged for a manager.
- `disagrees_with` **(v1.47)**: the record its time disagrees with, the laptop's record numbered just before it, whose time is later; kept only on an `unverified` tap, and only for that sign. Its flag names that record's maker, not the record, so the tap keeps the record's id, any record the laptop made, and a tap of it is in doubt (Jack, ATT-11).
- `staff`: whose attendance it is, the worker who tapped, by their PIN, or the worker a manager entered it for (ATT-13 **(v1.55)**) **(v1.23)**
- **The time trusted** **(v1.23)**: sent within 2 minutes of the tap, both by the laptop's clock, it was made online, and takes the server's time of the tap: when the push arrived, less the wait the laptop reports, however wrong the laptop's clock. Sent later, it keeps the laptop's time, unless one sign says the clock moved: its record before has a later time; its time is before the last server time the laptop had seen; as it sent, the laptop's clock was more than 2 minutes off the server's; or its time is more than 2 minutes after the laptop's own clock as it sent. Then no time is trusted: the event is `unverified`, with an `unverified_time` flag naming the worker, and a manager decides. When the sign is a record before with a later time, the flag names that record's maker too: the server sees that a clock moved between the two, not for whose tap (Jack, ATT-1's review). Each event keeps its evidence: the last server time seen and the clock error. **A clock-in carried in a rescue file** from a dying laptop and sent by another (03 §6.7) is never trusted, not even as "sent at once": its time came from a file anyone could edit. It is `unverified`, with an `unverified_time` flag naming the worker alone, and a manager confirms it (Jack, SYNC-12's review) **(v1.25)**.
- Clocking in needs no key: anyone working at the shop may clock in on any of its laptops, so a Vyakula worker can on the Dawa laptop when Vyakula's is off (Jack, ATT-1). One suspended, or gone, is still flagged (X2) **(v1.23)**.

**AttendanceDay** → StaffMember, date — worked out from the events and the rules in force that day.
- `first_in`, `first_out` **(v1.42)**, `status`: `on_time` | `late` | `half` | `absent` | `off` (Sunday, a closed day **(v1.33)**) | `needs_review`
- `fine`, `rules_used` (copied)
- **A decision** **(v1.53)**, a manager's or the owner's, beside what the book worked out, which stays visible (A2) and which the book never writes over: `decided_status` (`on_time` | `late` | `half` | `absent`), `absence_type` on an absent decision only (`office_duty`, paid as a full day | `permission`, unpaid | `no_show`, unpaid), `decided_fine`, `decided_by`, `decided_at`, `decision_reason`; whole or none. Any working day that is over may be decided, a day to decide or any other (Juma, on time, sent home sick at 10:00, is a half day), and decided again, with a new reason; the edit history keeps the decision before. Never one's own day: the manager's days are the owner's to decide (Jack, ATT-6). A decided day counts as its decision and waits no more; on the month's line, office duty counts as a full day, permission and a no-show as absent, and the calendar marks each by its kind (O, R, H). On the demo, the reason is one of three ready ones (Jack, ATT-6). Only a day the book answers may be decided: a row it no longer reads, its job's first day moved later past it, counts for nothing, so takes no decision **(v1.54)**.
- **A decided day's fine** **(v1.53)**: a day sent to review carries none, so a day decided late or half reads it again, from its first trusted Ingia and the rules it used (T4), never today's: after `on_time_until` the first fine, from `second_fine_from` on the second, later arrivals too (*Claude's default*); *late* is not offered with no trusted Ingia, or one on time. A half day keeps a late morning arrival's fine, as the rule's morning half does; an afternoon arrival, or none known, has none. A full day and an absence take none. The fine is kept with the decision. **(v1.54)** A day whose time is in doubt (a tap whose time the server can't trust, or one a later tap's time disagrees with) takes no fine, as no arrival is known: *late* is not offered, and a half day takes none (Jack, ATT-6's review).
- `review_reason` **(v1.51)**: why a day needs review, one reason, the first that holds: the book's own, as each asks whether the day is paid at all (a tap outside the job's days, a tap on a closed day, a tap made while suspended or gone, a later tap that disagrees), then the rule's, in the order it reads a day (a time not trusted, no Ingia, came late, no Toka, left early). Empty on every other day, and on a day to decide kept before ATT-5 until it is worked out again. The month page shows it beside the day: *Juma · Alhamisi 12/11 · hakuna Toka* (ATT-5).
- `meal_share` **(v1.29)**: the worker's part of the day's meal money (§15, 14), worked out with the day, so the pay up to any day is a sum of days already worked out. It follows the day's status: a day that needs review has none until a manager decides it.
- Locked once a payslip paid it: the day names its `payslip`, and the database refuses any change of it; the book answers it as it was kept, and splits the date's meals among the others with it counted **(v1.70)**.
- **Which days** **(v1.44)**: one per job and date, worked out again from its taps and its date's rules each time it is asked for, until a payslip pays it **(v1.70)**; kept only once the day is over (today is not), while `attendance.enabled` is on, and from the job's first day to its last. A person hired again the same day they left has two jobs, so two days, each read from its own taps. A day that no longer counts, its job's first day moved later, keeps its row and is no longer read (ATT-10), unless the job tapped on it: then it needs review (ATT-11) **(v1.48)**. Every job has its days, the owner's too, absent every working day as he never clocks in: the month page and the pay show only workers with a daily pay rate (Jack, ATT-10's review) **(v1.45)**.
- **A tap in doubt** **(v1.46)**: a day needs review, whatever the rule says, when one of its taps was made while its worker was suspended or gone (the push's `suspended_staff_activity` flag, X2), when a later tap's time disagrees with it (a record before with a later time, as the time trusted says: either clock can be the wrong one), unless its time is the server's, which can't be **(v1.47)**, or when it falls before the job's first day or after its last, as a first day moved later leaves it (Jack, ATT-11). Its minutes and its rules are kept for whoever decides it, and it takes no fine. A day outside the job with no tap is still not read.

**The day's rules** **(v1.32)** — the owner's (OWN-7, 16 Nov 2026), each a dated setting of the whole shop (§4). Each time is a minute on the shop's clock, as the counter shows it: a clock-in at 07:35:40 shows 07:35. "By" and "from" take their own minute; "before" and "after" don't.
- **Arriving:** by `on_time_until` (07:35), on time. After it and before `second_fine_from` (08:00), late, with `late_fine`, the first fine. From `second_fine_from` and before `review_from` (08:30), late, with `second_fine`. From `review_from` and before `afternoon_from` (12:00), needs review. From `afternoon_from` to `midday` (13:00), the afternoon's half day, staying until `closing` (18:40). After `midday`, needs review.
- **Leaving,** after a morning arrival: before `midday`, needs review. From `midday` to `morning_leave_until` (13:30), the morning's half day, less the fine of a late arrival (the owner, 19 Nov 2026) **(v1.42)**. After it and before `closing`, needs review. From `closing`, the full day, or the late one. No clock-out: needs review (§20, item 6).
- The seven times keep this order, each after the one before it, on every day (`setting.out_of_order`, ATT-2), so no minute lands in two windows.
- **Toka ends the day** **(v1.42)**: the day runs from the first Ingia to the first Toka after it, and a tap after that Toka counts for nothing: nobody taps out for lunch (Jack, 19 Nov 2026). A Toka tapped by mistake, before midday, sends the day to review.
- A day that needs review is the owner's *dharura*: a manager or the owner decides it (a decision, above **(v1.53)**).
- The fines start at 0: a shop has no fine until its owner types one. This public repo names no real amount (rule 10).
- `attendance.enabled`: days count only from the day it is on (ADR-0033). Until then the counter shows no *Mahudhurio*.
- Sunday is always `off`, and not paid: Sunday work is a deal between the owner and the worker, outside the system.

**Closure** **(v1.33)** → Shop — days the whole shop is closed: a public holiday, or days the owner closes it, such as for a family funeral (Jack, ATT-8). Replaces v1.32's `Holiday`, which held one date.
- `first_day`, `last_day` (the same for one day), `name`, `status`: `active` | `cancelled`. Who added it is the row's `created_by` (§1).
- Each day of an active closure is `off`, and not paid, like Sunday, whatever the reason. Two active closures never share a day.
- A closed day on which a worker clocked in all the same needs review: the shop may close at 10:00 for a funeral, after the morning's arrivals, so the owner or a manager decides whether it is paid (Jack, ATT-10) **(v1.43)**.
- Added from the shop's today on. Cancelled up to its first day, or its last day moved earlier or later, each with who, when and why, never deleted (rule 7). No change touches a day before today, so a day already worked out never changes.
- Eid and Easter move, so the owner types each year's dates.

**PayRate** → StaffMember — `daily_rate`, `shares_meals` (yes; the cook's no) **(v1.29)**, `effective_from`, `note` **(v1.49)**. Dated, so a worker who becomes the cook mid-month pays a share up to that day and none after.
- **(v1.49)** The rate is money, above 0, in whole shillings, and at most ten million, a slip of the zeros past it **(v1.67)**. Who set it is the row's `created_by` (§1). Append-only, as every dated rule is (T2): a wrong rate is mended by a new row for the same day.
- In force on a date: the latest row with `effective_from` on or before it; on one date, the row written last wins, as for a setting (§4). A job with no row on or before a date has no rate that day. A rate reads no job's first or last day: it goes on after a last day, as a tap after it goes to review and the owner may decide that day is paid (ATT-11, ATT-6), which needs its rate. So the attendance month page (ATT-5) lists a worker with a rate on some day of the month, and the pay (WAGE-2) pays, only the days the book of days answers **(v1.50)**.
- From any day of the job, gone by or still to come, never before its first day, nor after the last of one that ended, who may still be given the rate of a day they worked until their pay is approved **(v1.71)**: a worker hired on 10 Nov whose rate is typed on the 19th is paid from the 10th. A day in an approved month, or of a job approved alone, takes no new rate: a rate starts after the last such day (WAGE-3) **(v1.70)**.
- Never on a shared device: a worker's pay stays on the server (03 §6.1).

**MealMoney** **(v1.29)** → Shop — the money spent on the workers' meals on one day: the cook makes them at the shop, and the workers pay for their own (spec §8.1).
- `date`, `amount` (positive), `note`; who typed it is the row's `created_by` (§1). The whole shop's, not a side's: the workers of both sides eat together.
- Typed each day by whoever holds `meals.record`, a key the owner gives to whoever he chooses (Jack, 15 Nov 2026). A day may have several: the day's meal money is the sum of its rows not voided.
- Append-only, as money is (T2): a wrong amount is voided (who, when, why) and typed again; nothing else on it ever changes. Locked once its month is approved: none typed, none crossed out **(v1.70)**.
- **(v1.63)** Typed on an office page, with the internet, on a phone or on the shop's laptop after a PIN; never offline. For today or an earlier working day: never a day to come, a Sunday or a day attendance was off. The amount is above 0, in whole shillings, and at most ten million, a slip of the zeros past it **(v1.64)**; a row always says who typed it **(v1.64)**. Anyone with the key crosses out a wrong one *(default)*. Never on a laptop's own copy (03 §6.1).

**PayRun** → Shop — one month. Its draft is no row: the month's pay is worked out each time it is asked for, from the book's days, the rates, the meals and the advances **(v1.69)**, and never kept, as a kept draft is old as soon as a day is decided (Jack, WAGE-2) **(v1.66)**. The row is made at the approval, which freezes payslips, attendance days, advances and meal money **(v1.29)**. It holds the shop, its `month` and who approved it (its `created_by`), and no status: a run is approved by being a row, and paid once each of its payslips is (WAGE-9) **(v1.70)**.
- **Approving** **(v1.70)**: `pay.approve` on the whole shop, with the two keys of pay (§5), as whoever approves must read what they approve. Once the month is over, by the shop's own today; once the month before holds no pay still open, or a debt would be lost; with no day of it waiting for a decision (Jack: A) and no paid day with no rate; and only the totals the person saw: if one moved since, the new ones are shown first. Active laptops that have sent nothing since the month ended are named, and stop nothing (Jack: A). Never undone (A3).
- **What it freezes** **(v1.70)**: every day, clock event, decision, rate, advance and meal money of the month, for every job, and of every month before it, as months are approved in order and nobody is paid for one again **(v1.71)**; a clock event a laptop sends late is still kept, and moves no day already paid; it raises a `late_record` flag naming its worker (§13), and its day says it came after and isn't counted (WAGE-10) **(v1.73)**. A mistake is a correction in a later month (A3, `PayCorrection`) **(v1.73)**.
- **The day still running** **(v1.66)**: the pay counts the days that are over; today is added, apart and never kept, once the worker taps Toka, judged by the same rule (one with a tap of no trusted time waits at once, whatever else is tapped **(v1.67)**), and less today's share of the meals: today's money ÷ those who have tapped today and share them (Jack: A). So one who leaves tonight is paid for today; the book's own split, once the day is over, may differ by a little.

**Payslip** → PayRun, StaffMember — day counts, the rate(s) used (a mid-month rate change splits the days), lines (days × rate, fines, meal shares **(v1.29)**, advances, other additions or deductions with a reason), `net`, and how it was paid. The worker sees their own. One per job and month, with its `total`; its run is empty for one approved alone **(v1.70)**. Once approved, it prints on an A4 page, *Hati ya malipo*, each line as kept; the month's sheet prints every payment with its signature and a space to sign by pen, for NSSF and the owner's file; and the month goes into an Excel file, a row per payslip (WAGE-5) **(v1.75)**.
- **PayslipLine** **(v1.70)**: the lines, in order, each with its amount, plus or minus, so they add up to the total: full days and half days, each `days` × `each`; fines and meals, with how many days; each advance, with its date; a debt carried from an earlier month, with that month; and each correction, with its reason copied (T4), last, in the order typed **(v1.73)**. Append-only, as the payslip and the run are (T2).
- **A total below 0** **(v1.70)**: the payslip pays 0 (Jack: A), and the next payslip of the same job starts with the debt, a line of its own. The debt is the job's: one hired again starts clean, and a leaver's stays on their last payslip. A month's whole counts each total below 0 as 0, so it is what the month pays, with those approved alone in it; what is still to hand over is WAGE-9's *Bado kulipa* **(v1.71)**.
- **Leaving mid-month** **(v1.29)**: a worker who leaves gets their payslip up to `left_on`, approved and paid on its own, before the month's run: the owner reads it and pays, with nothing to count by hand (Jack, 15 Nov 2026). The month's run then holds it as it was approved. Alone only once they have left and tapped Toka, or never tapped that day; today is kept with their other days, its share of the meals as they were paid it, though the date may be split again among more; their own days, rates and advances are locked from then on, the shop's meal money isn't **(v1.70)**.

**PayslipPayment** **(v1.72)** → Payslip — a payslip handed out (WAGE-9). Asha's November, 152,000 in cash on 2 Dec: she signs on the screen, and her payslip says *Amelipwa taslimu na Baba · 2/12/2026 08:10*.
- `payslip`, `staff` (its job), `amount` (what the payslip pays, copied: its total, as one below 0 pays nothing), `method`: `cash` | `mobile_money` | `bank`, `reference` (the transaction number: for M-Pesa and a bank, and only for them), `no_signature` (`demo`, or empty), and the void stamp. Who paid it and when are the row's `created_by` and `created_at` (§1): the moment of the tap, never a date typed.
- The whole amount, at once (Jack: A): paying in parts is a card of its own, if the owner needs it. Only of a payslip that pays something: one of 0 has nothing to hand over, and counts as paid. One payment counted per payslip, so nobody is paid twice; a transaction number counted once per shop and method, as a sale's is (01 §7.5).
- **Its signature**: in cash, the worker draws it on the screen, with a finger, or a mouse on a laptop, and the payment is saved only with it (Jack: A), as they sign on paper today: an Attachment of kind `signature` pinned to the payment (§13), kept for ever, the proof for NSSF and the month's sheet (WAGE-5). On the demo none is kept, as every visitor is the same manager and a signature kept would show to the next: the payment says `no_signature: demo`.
- Who may: `pay.run` with the two keys of pay (§5), on the whole shop, as whoever hands it out must read what they hand out; not `pay.approve`, as approving and handing out are two jobs, and the signature is the proof. Never on one's own pay, by the person, not the job. On an office page, online; never on a laptop's copy (03 §6.1).
- Append-only (T2): a wrong one is voided, with who, when and why, by the same keys, never one's own; it and its signature stay, struck through, and the payslip is paid again by a new one.

**Advance** **(v1.68)** → StaffMember — money given to a worker before payday, whether called mid-month money or asked of the owner (Jack, WAGE-1). Juma asks for 20,000 on 10 Nov: it comes off Juma's November pay.
- `staff` (the job), `date`, `amount` (positive), `note`; who typed it is the row's `created_by` (§1). Typed on the day it is given, so the pay so far is right every day.
- Typed by whoever holds `money.advance`, the owner and the managers (Jack: A), on an office page, with the internet; never offline, and never on a laptop's own copy (03 §6.1). Nobody types or crosses out their own, by the person, not the job (Jack: A).
- Of today or an earlier day, Sundays too, within the job's first and last day; only for a worker with a daily pay rate, as the owner taking money is a `withdrawal` (§10). Whole shillings, at most ten million, a slip of the zeros past it.
- Comes off the month of its own day, in full; today's too. One bigger than the pay leaves a total below 0: the money was given, so the system says so.
- Append-only, as money is (T2): a wrong one is voided (who, when, why) and typed again; nothing else on it ever changes. Locked, like its days, once its month is approved, or the job alone (WAGE-3) **(v1.70)**.
- Once the drawer exists (CASH-2), money given from it is a `MoneyMovement` `staff_advance`, which takes the place of the one typed by hand, never both (WAGE-6).

**PayCorrection** **(v1.73)** → StaffMember — a mistake found after a month's pay was approved, put right in a later month's pay (A3, WAGE-10). Baba finds on 3 December that Juma's November was 9,000 short, and adds + 9,000 to Juma's December, *Novemba: siku ya 12/11 haikuhesabiwa*: December pays it, and November still says what it paid.
- `staff` (the job), `month` (its first day: the month whose pay takes it), `amount` (+ adds, − takes off, never 0), `reason`, and the void stamp; who typed it and when are the row's `created_by` and `created_at` (§1). Whole shillings, at most ten million either way, a slip of the zeros past it.
- In the month of the page it is typed on: any month whose pay is still open, never one to come, which the job ran in, with a daily rate on some day of it. So a mistake of October found on 2 December, before November is approved, may go in November, paid the sooner. Once its month is approved, a payslip line of its own, with its reason (above); before, the month's draft counts it (§15, 8), and a total below 0 and its debt with it.
- Typed and crossed out by whoever approves pay, `pay.approve` with the two keys of pay (§5), on the whole shop, as a correction changes what is owed, with no cash to show for it (Jack: A); never on one's own pay, by the person, not the job. On an office page, online; never on a laptop's copy (03 §6.1).
- None for one who left whose pay is approved, as no later pay of theirs will be made: the owner pays them by hand (Jack: A, §20 item 15).
- Append-only (T2): a wrong one is voided, with who, when and why, by the same keys, never one's own, while its month is open; it stays, struck through, and counts for nothing. On the demo the reason is a ready one, as every visitor is the same manager.

## 13. Control — module `control`

**Flag** [R1] ✚ — one review queue for every difference and every offline rule break.
- `kind`: `cash_difference` · `count_difference` · `delivery_difference` · `transfer_difference` · `negative_stock` · `duplicate_code` · `late_record` · `unverified_time` · `missing_clock_out` · `suspended_staff_activity` · `device_gap` · `balance_mismatch` · `open_bag_difference` · `production_loss` · `total_mismatch` · `permission_break` · `drawer_conflict` **(v1.1)** · `invalid_document` **(v1.21)** · `not_for_sale` · `below_floor` **(v1.84)** · …
- `subject`, `expected`, `actual`, `difference`, `people`, `side`
- `status`: `open` → `explained` → `resolved` | `dismissed` (by, note)
- A manager who finds the reason may resolve or dismiss a flag straight from `open`, with their own note. `resolved` and `dismissed` are final **(v1.8)**.
- Each step is a note, with who and when. Every explanation is kept: each person a flag names may write their own, and none replaces another. Closing a flag needs a note too. Notes are never edited **(v1.8)**.
- A person a flag names may explain it, but never resolve or dismiss it: Asha can't write "no problem" on her own drawer's shortage. Someone else decides, with `flag.review` on the flag's side (X1) **(v1.8)**.
- Named is by the person, not the job: someone hired again has two jobs (PPL-11), and closes no flag that names either **(v1.62)**.
- In the office a flag shows only to whoever may close it: `flag.review` on its side, or on the whole shop for a flag of no side. Until CTRL-7, a worker it names says why to Meneja, who types it (Jack, CTRL-4: A) **(v1.62)**.
- Deciding a worker's day closes no flag about its taps: the pay is settled, but someone must still say why the clock was wrong (Jack, CTRL-4: A) **(v1.62)**.
- A `late_record` **(v1.73)**: a tap a laptop sent after its day's pay was approved (§12), kept and counted nowhere: the Vyakula laptop, offline over a weekend, sends Asha's Ingia of 30/11 on 2/12, after November's approval. It names the worker, on no side, as attendance is the whole shop's; one per tap, with `unverified_time` too when its time can't be trusted. It closes with a note like any other; a pay paid short is mended by a correction (`PayCorrection`, WAGE-10).
- One flag closes itself: a `device_gap`, once every number it was missing has arrived (the record was only late). The system resolves it, with a note of its own saying so, and names no person; the note stays in its history like any other. Every other kind waits for a person (Jack, SYNC-5) **(v1.22)**.
- Low stock and expiring batches are **alerts** (lists), not flags: nobody has to explain them.

**AuditEvent** [R1] — who did what: `actor`, `device`, `action`, `subject`, `before`, `after`, `reason`, `approval`, `at`. Append-only.
- `actor` and `at` are the row's `created_by` and `created_at` (§1): empty `actor` when the system acts. A reason is always given (T3). `device` is the one the visit came from: empty for a visit with none, such as a password or a nightly job **(v1.18)**. `approval` joins with the Approval table **(v1.9)**.

**EditEvent** [R1] — one change to an office record (a staff member, a side, a payment account, a stock location; later products, contacts, roles and devices), written by the database itself, so no change can skip it: who (`created_by`), from which device (`device`, as an AuditEvent's) **(v1.18)**, when (`created_at`), the record (`subject`), and the fields that changed, `before` and `after`. No reason: an action that needs one also writes an AuditEvent. A PIN hash is never copied. Append-only **(v1.9)**.

**Attachment** [R1] — a photo or file on any record: supplier paper, expense receipt, clock-in photo. Photos taken offline upload later, Wi-Fi first.
- **(v1.34)** Its `kind` (a clock-in photo, a worker's photo, a payment's signature **(v1.72)**, a product's photo **(v1.82)**; a later kind comes with its record's card) names the table of the record it is pinned to (`subject`: a type code + UUID) and the key that opens it, on the whole shop. A product's photo is the exception **(v1.82)**: a product is sold on sides, so only its product's own route opens it, for whoever sees a side it is sold on, as the product itself (CAT-8). Its label, as the record brought it: `content_type` (JPEG or WebP), `size` (1 byte to 1 MB) and `sha256`; with `device` and `created_by`, the person who added it; empty only for a product's photo the system added, as the demo's seed does, as every other kind is a person's proof **(v1.82)**. Its file only moves forward: waiting → kept (`received_at`) → removed (`file_removed_at`, `file_removed_by`, `file_removed_reason`, always with a reason); a photo that never came may be removed too. The row is never deleted (rule 7): a removed photo's row says there was one, and who removed it. A signature is never removed: it is the proof that a worker was paid (§12) **(v1.72)**.

**ImportJob** [R1] — products and selling units, opening stock, contacts, open debts. `status`: `uploaded` → `checked` → `applied`; errors per row; created records point back at the import.

**Notification** [R2] — a message to a side or a person, e.g. "Bill B-0091: prepare 1 × Ivermectin 100 ml"; `seen_by`, `done_by`.

**[R3]** Customer login (`Contact.user`); online sales (channel `online`, status `requested` until staff accept; prescription-only lines need staff confirmation); a message log with consent.

## 14. Lifecycles

### Sale

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> awaiting_payment: writer sends to cashier (Foods)
    draft --> confirmed: paid or credit approved (one-screen)
    awaiting_payment --> confirmed: cashier takes payment
    confirmed --> completed: goods handed over
    draft --> cancelled
    awaiting_payment --> cancelled
    confirmed --> cancelled: sale.cancel - works as a full return
    completed --> cancelled: sale.cancel - works as a full return
```

- **One-screen (Drugs):** draft → confirmed → completed in one tap; it stops at confirmed if "collect later".
- **Writer → cashier → loader (Foods):** the writer sends the sale to the cashier; payment confirms it and prints the slip; handover completes it.
- A draft can stay on the device; the server first sees a sale when it is sent to the cashier or confirmed.
- **Confirming needs:** paid + credit = total; credit > 0 → a debt holder with a phone, `credit.give`, and an approval above their limit; every below-floor line approved.
- A confirmed sale is never edited. Changes are returns, or cancel and rewrite.

### Others
- **Delivery:** `pending_details` → `completed` | `cancelled` (only while pending; a completed delivery is fixed with reversal rows).
- **StockCount:** `open` → `submitted` → `approved` | `cancelled`.
- **DrawerSession:** `open` → `counted` → `confirmed` → `approved`; the owner can reopen with a reason.
- **Transfer** [R2]: `sent` → `received` | `cancelled` (before received).
- **Job** [R2]: `waiting` → `in_progress` → `ready` → `collected`; `cancelled` before ready (the customer's goods go back).
- **PayRun** [R1b]: a draft worked out when it is asked for, no row → approved, a row made once; paid once every payslip of it is, worked out and never kept **(v1.70)**. A payslip is paid by its one counted `PayslipPayment`, and waits again once that is voided **(v1.72)**.
- **Flag:** `open` → `explained` → `resolved` | `dismissed`; it may also close straight from `open` **(v1.8)**. A `device_gap` resolves itself when its missing records arrive (§13) **(v1.22)**.
- **StaffMember:** `active` ⇄ `suspended` → `left`. **Product, Contact:** `active` ⇄ `archived`. **PaymentAccount:** `active` ⇄ `archived` **(v1.5)**. **Device:** `active` ⇄ `blocked` **(v1.11)**. **PairingRequest:** `waiting` → `confirmed` | `expired` **(v1.11)**.

## 15. Calculations

1. **Stock on hand** (location, product, batch) = the sum of movements. Shown in selling units, biggest first.
2. **Waiting to be collected** [R2] = confirmed lines not yet handed over. **Available** = on hand − waiting.
3. **Line total** = quantity × unit price, rounded. **List amount** = quantity × list price, rounded the same way. **Discount** = list amount − line total, so list − discount = total, in whole shillings **(v1.83)**.
4. **Paid** = the sum of allocations. **Credit** at confirmation = total − paid.
5. **Balance** = the sum of entries. **Open debt** = amount − allocations. **Age** = days since `occurred_at`.
6. **Expected cash** = opening + cash payments − cash change given + money in − money out, each only from after the opening (§10) **(v1.89)**.
7. **Mobile money expected** (account, day) = the sum of payments into it.
8. **Pay** (spec §8.1) = (on-time + late + office-duty days) × rate + half days × rate ÷ 2 − each day's fine **(v1.42)** − meal shares **(v1.29)** − advances − a debt carried from an earlier month **(v1.70)** ± corrections, each as typed (`PayCorrection`, WAGE-10) **(v1.73)**. Each day alone, at the rate in force that day, then added up: half a day's pay is rounded once, with the shared function, to the shop's rounding step that day; a fine takes no more than its day pays, so a day stops at 0 (Jack: A); a day that waits for a decision, or has no rate, is not paid and is counted; an off day pays nothing, whatever was decided on it. The total may be below 0 **(v1.66)**: then 0 is paid, and the rest is the next month's debt (Jack: A) **(v1.70)**.
9. **Line profit** = line total − base qty × unit cost (unknown if the cost is unknown). A period's profit also shows "unknown on N lines worth TZS X".
10. **Open-bag difference** = loose kg sold between two openings − bag kg.
11. **Loss %** (production, jobs) = (input kg − output kg) ÷ input kg.
12. **Expiry:** days left = expiry − today; alert when ≤ `expiry.alert_days`. By the shop's today and the side's own number of days; an expired batch stays in the alert, on top, until nothing is left of it (Jack, STK-11). A batch with nothing left, or with no date, is in none **(v1.86)**.
13. **Shopping list:** on hand ≤ reorder level, or an open restock request.
14. **Meal share** **(v1.29)** (worker, day) = the day's meal money ÷ the workers who came that day (on time, late or half, by the decision where there is one; not office duty, as they eat away (Jack: A, WAGE-7) **(v1.63)**) and share meals, by a rate in force that day **(v1.63)**, rounded with the shared function (ADR-0024) to the shop's rounding step that day **(v1.63)**. Nobody else pays for that day, so a worker who came 10 days pays 10 days' shares. The rounded shares may add up to a few shillings off the day's money. A day still waiting for a decision has no share, and deciding it splits its whole date again; a date's money with nobody to share it is paid by nobody **(v1.63)**. A person is counted once, however many of their jobs they came under that date: one who left and was hired again the same day has two days and ate once (Jack: A), so their share is on the job they had first, and the other's is 0. An off day never shares, whatever was decided on it **(v1.65)**.

## 16. Rules (invariants)

These become database constraints and automated tests.

**Tenancy and history**
- **T1** Every record (except `User`, `Unit`, the `Shop` itself **(v1.3)** and a `PairingRequest` **(v1.11)**) has a shop, and only points at records of the same shop.
- **T2** Stock movements, balance entries, allocations, attendance events, audit events, edit events **(v1.9)** the answers the push keeps **(v1.21)**, the offline periods devices report **(v1.22)**, meal money **(v1.29)**, advances **(v1.68)**, pay corrections **(v1.73)**, pay runs, payslips and their lines **(v1.70)**, payslip payments **(v1.72)** are never edited or deleted; fixes are new rows that point at what they fix. Payments, money movements, meal money **(v1.29)**, advances **(v1.68)**, pay corrections **(v1.73)**, payslip payments **(v1.72)** and attendance events can only be **voided** (who, when, why) — a one-time stamp: a voided payment or money movement reverses everything it did, and a voided attendance event no longer counts towards its day **(v1.2)**. Dated-rule rows — prices, product costs, settings, pay rates — are insert-only too, and the database enforces all of this with triggers **(v1.1)**.
- **T3** Nothing is deleted: cancel, void, suspend, archive — always with who, when and why.
- **T4** Copied values (price, floor, factor, cost, rate, rules, formula version) never change once the record is confirmed.

**Products and stock**
- **P1** A selling unit's factor is above zero and frozen from the moment it is saved (CAT-2) **(v1.80, v1.81)**; a new size is a new selling unit.
- **P2** floor ≤ jumla ≤ retail *(default)*. Only `price.change` adds price rows, and rows are never edited.
- **S1** Stock = the sum of movements, and `StockBalance` always equals it.
- **S2** Movements use the product's base unit; selling units convert by their factor.
- **S3** A batch-tracked product's movements always name a batch (earliest expiry first if none is picked). Selling from an expired batch needs an extra tap.
- **S4** Every loss, adjustment and reversal has a reason and a name.
- **S5** Opening stock comes only from an approved opening count.

**Selling and money**
- **M1** Money is an exact decimal, never a float.
- **M2** Mobile money and bank payments need a transaction code. A code already used on a valid payment to the same account is refused online, and flagged when it arrives from offline.
- **M3** Every payment is fully applied: to sales, to debts, or as credit for a named contact.
- **M4** Credit is never a payment method.
- **M5** Going below the floor needs an approval; every discount keeps a name.
- **M6** Slips print only for confirmed sales; reprints say COPY and are logged.
- **M7** The count is blind: the expected cash is hidden until the count is submitted.
- **M8** A drawer can't be approved while a device that used it still has unsent records; records arriving after approval raise a `late_record` flag.
- **M9** One session per drawer and date; one not counted yet never stops the next day's **(v1.87)**.
- **M10** Expenses, advances and withdrawals need a category or reason and a name; advances name the worker.

**Balances**
- **B1** An allocation never exceeds what is open on either end.
- **B2** Adjustments and write-offs need an approval and a reason.
- **B3** A debt always shows the date, contact, phone, items, amount, side and who gave it.

**Attendance and pay**
- **A1** A day uses the rules in force on that date.
- **A2** Manual fixes never hide the original clock events.
- **A3** An approved pay run is frozen; later fixes are corrections in a month still open, typed only by whoever approves pay, never on one's own (WAGE-10) **(v1.73)**. The database refuses a change of a day a payslip paid **(v1.70)**.
- **A4** Workers see only their own attendance, payslips and cash-ups: on *Siku na malipo yangu*, after any login, online, the job they are logged in as, with nothing kept on a shared laptop (WAGE-4) **(v1.74)**.
- **A5** Nobody marks their own pay paid, or crosses it out; pay handed out in cash holds the worker's signature **(v1.72)**.

**Access and devices**
- **X1** Permissions are checked per side.
- **X2** PIN login works only on active registered devices. A suspended person can't log in once the device has synced; anything they did offline after suspension is flagged. The same for a person who has left: from when it was recorded, or from the day after their last day if that is earlier. "After" is by the record's own time on the device (Jack, SYNC-5) **(v1.22)**.
- **X3** Every write records the person and the device, when the visit has one: a password or a nightly job has none (§13) **(v1.19)**.

## 17. Offline and sync

- **Works offline (R1):** clock in and out, one-screen sales, payments, debt repayments, quick-add customer (name + phone), drawer money movements, PIN approvals, and opening the drawer **(v1.1)**; weighing a delivery as it arrives, with no buying price **(v1.10)**. Everything else needs the internet *(default)*.
- **Kept on the device:** products, selling units, current and future-dated prices, batches and stock, contacts with balances (as of the last sync), staff names and status, permissions, and the settings in force plus future-dated ones **(v1.1)**. No PIN hashes: each device makes its own offline PIN check the first time a person logs in online on it **(v1.1)**. Buying prices never go to devices.
- **Safe to resend:** each document travels with its UUID; sending it twice changes nothing.
- **Accept, then flag:** the server accepts offline documents and flags what it could only check online — negative stock, a duplicate code, over the credit limit, a suspended worker, an archived product. A price changed meanwhile doesn't matter: the sale keeps the device's price.
- **Missing records:** a gap in a device's `device_seq` → a `device_gap` flag, which closes itself if the missing records arrive later (§13) **(v1.22)**.
- **Foods hand-off** ✚: decided in 03 (AD16) — through the server when there is a network; cashier-only on one screen when there isn't; a local hub only if R1's outage numbers justify it **(v1.1)**.
- **Long power cuts:** when every device is dead, sales go in a numbered paper receipt book and are entered later as late sales, with a manager's approval (03 §6.11) **(v1.1)**.

## 18. Worked examples (these become tests)

Numbers marked *e.g.* are made up.

**E1 — Stock in kg, sold by bag and by kg.** "Pumba ya mahindi", base kg; Mfuko 50 kg (factor 50) and Kilo (factor 1).
Opening count 20 bags +1,000 · sell 3 bags −150 · sell 12.5 kg −12.5 · delivery 10 bags +500 · spilled −2 → **1,335.5 kg = 26 bags + 35.5 kg**.

**E2 — Bargaining.** Bag: retail 65,000, jumla 62,000, floor 60,000 *(e.g.)*. A retail sale at 61,000 → allowed; the 4,000 discount is kept with the writer's name. At 59,000 → needs a manager's PIN; the approval is stored on the line.

**E3 — Lipa Namba overpay.** Sale 43,000. The customer sends 50,000 by Lipa Namba and gets 7,000 cash change → Lipa Namba +50,000, drawer −7,000, and the sale is paid 43,000.

**E4 — Cash-up.** Opening 50,000 + cash payments 450,000 (including 30,000 of debt repayments) − cash change for Lipa Namba overpays 5,000 − expenses 12,000 − advance 20,000 − withdrawal 300,000 = **expected 163,000**. Counted 160,000 → difference −3,000 → a Flag if beyond the tolerance.

**E5 — Debt, oldest first.** A Foods customer. 3 Oct: sale 120,000, paid 50,000 → debt 70,000. 10 Oct: sale 40,000 on credit → debt 40,000. 15 Oct: pays 80,000 by Lipa Namba → clears the 70,000, and 10,000 of the 40,000. On 20 Oct she owes **30,000, 10 days old**.

**E6 — Mixed bill** [R2]. Feed 90,000 (a Foods sale) + dewormer 15,000 (a Drugs sale) on one bill, paid 105,000 cash at the Foods cashier → both sales paid; the Foods drawer expects +105,000; the day shows "Foods holds 15,000 for Drugs" until a `side_transfer`.

**E7 — Exchange** [R2]. 100 kg whole maize in; ground maize out at the exchange rate *(e.g. 0.95 → 95 kg)*; grinding 100 kg × price per kg on the exchange's sale. Stock: whole maize +100, ground maize −95.

**E8 — Production** [R2]. 500 kg whole maize → 485 kg ground: a 3% loss → no flag if the tolerance is 5% *(e.g.)*.

**E9 — Open bag** [R2]. A 50 kg bag opened at 08:00, the next at 16:30; loose kg sold in between: 48.5 → −1.5 kg → a Flag if the tolerance is 1 kg *(e.g.)*, naming who sold loose kg in that window.

**E10 — Payslip** [R1b]. Spec §8.1: 194,500, with a first fine of 500 for the example **(v1.32)**.

**E11 — Meal shares** [R1b] **(v1.29)**. Monday's meal money is 8,000. 8 workers came, one of them only half a day, and so did the cook: 1,000 each, and none for the cook. In a month where every day's share is 2,000, Asha came 10 days and pays 20,000; Juma came 20 and pays 40,000. Juma leaves on the 15th: his payslip up to the 15th is ready that day.

## 19. By release

| Module | R1 | R1b | R2 | R3 / Later |
|---|---|---|---|---|
| shops | Shop, Side, StockLocation, PaymentAccount, Setting | | practice shop | Branch |
| people | User, StaffMember, Role, RoleAssignment, PermissionGrant, Approval, Device, PairingRequest **(v1.11)**, DeviceOutage | | | remote approval |
| catalog | Unit, Product, Tag, ProductSide, SellingUnit, Price, ProductCost | | services | jumla by quantity, price per side |
| inventory | StockMovement, StockBalance, Batch, Delivery, StockCount, RestockRequest | | Transfer, ProductionRun, BagOpening | store rooms, supplier returns, purchase orders |
| contacts | Contact, BalanceEntry, Allocation, ContactBalance | | partners, supplier credit | customer login, reminders |
| sales | Sale, SaleLine, PaymentAllocation, Return, PrintLog | | Bill, phone orders, handover per line | online orders, proforma |
| money | Payment, DrawerSession, MoneyMovement | salary payments | side transfers, supplier credit payments | statement matching |
| services | | | Formula, FormulaVersion, Job, Exchange | machines |
| staffpay | | AttendanceEvent, AttendanceDay, PayRate, MealMoney **(v1.29)**, Advance **(v1.68)**, PayRun, Payslip, PayslipLine **(v1.70)**, PayslipPayment **(v1.72)**, PayCorrection **(v1.73)** | | |
| control | Flag, AuditEvent, EditEvent **(v1.9)**, Attachment, ImportJob | | Notification | message log |

## 20. Parking lot

Small items, each with a default or a setting. Settled while building; most need the owner's answer.

1. Money rounding step: 1 shilling *(default)*, or 50 / 100.
2. Tolerances (cash, counts, deliveries, open bag, production): values to agree with the owner.
3. Credit rules: a default limit for new customers, who approves, what happens on non-payment (spec §14).
4. Machine charge per kg: kg brought in *(default)*, or kg out.
5. Exchange rate (kg out per kg in): one rate, or one per product.
6. Attendance: when late becomes a half day, leaving early, a missing clock-out *(default: needs review)*, Sundays and holidays (spec §14). Settled by the owner, 16 Nov 2026: §12, the day's rules; a missing clock-out needs review **(v1.32)**.
7. Advances: in full, off the month of their own day, or in parts. In full, as built (WAGE-8) **(v1.69)**.
8. Inter-side money: cash handed over at day close, or only shown in the report.
9. Loaders confirming handover on a device (R2), or not.
10. Return time limit *(default: none)*.
11. Expiry alert: 90 days *(default)*.
12. Tax category on products (spec §14: VAT).
13. Rules for merging duplicate customers.
14. Meal money from the drawer **(v1.29)**: once the drawer exists (CASH-2), the cash given to the cook could be an expense of the drawer's that fills the day's meal money, so it is typed once, as WAGE-6 does for advances *(default: typed on its own until then)*.
15. A correction for one who left, whose pay is approved **(v1.73)**: a small payslip of its own, approved and paid alone, with *Lipa* and *Sahihi*, if the owner needs it. Until then none is taken, and the owner pays by hand (Jack: A, WAGE-10).

## 21. Language

One word per idea, the same in code, docs and UI. The Swahili is a draft — Jack to correct.

| Code | UI (Swahili) | Meaning |
|---|---|---|
| Shop | Duka | One business using the system |
| Side | Upande | A section of a shop with its own stock, drawer and staff |
| Product | Bidhaa | Something the shop sells |
| SellingUnit | Kipimo | A way of selling a product (bag, kg) |
| Sale | Mauzo / Oda | One purchase on one side |
| Bill | Bili | Sales from several sides paid together (R2) |
| Payment | Malipo | Money received |
| Debt | Deni | The unpaid part of a sale |
| Contact | Mteja · Msambazaji · Mshirika | Customer · supplier · partner |
| Stock | Mzigo · Kilichobaki | What is left on a side's shelf, in the shop's own words: *mifuko 26 + kilo 35.5*, *chupa 20*. Nothing left is *Hakuna*, never *Imeisha*, which beside a medicine could be read as an expired one **(v1.85)** |
| Batch | Bechi | One lot of a medicine, with the number and the expiry date on its box: *inaisha 18/01/2027*, and once that day is past *muda umeisha tangu 18/01/2027* **(v1.85)** |
| Expiring soon | Zinazokaribia kuisha muda | The batches near their date or past it, the nearest on top: *inaisha 21/01/2027 · siku 25 zimebaki* **(v1.86)** |
| Delivery | Mzigo umefika | Goods arriving from a supplier |
| Loss | Upotevu | Stock spilled, damaged or expired |
| StockCount | Kuhesabu mzigo | Counting the real stock |
| DrawerSession | Hesabu ya droo | One drawer's day |
| The cash drawer | Droo | Where a side's cash is kept; *Droo* at the counter is its page **(v1.88)** |
| Opening the drawer | Fungua droo | The money counted in it each morning, before the first sale: *Pesa zilizomo* **(v1.88)** |
| Expense | Matumizi | Money paid out for the shop |
| Advance | Advansi | Money a worker takes before payday |
| MealMoney | Hela ya chakula | The day's money for the workers' meals, which they pay for out of their pay **(v1.29)** |
| Attendance | Mahudhurio | Clocking in and out |
| `clock` `in` · `out` | Ingia kazini · Toka kazini | One tap at a shop laptop as a worker arrives or leaves; *Toka* alone is logging out, *Ingia* logging in **(v1.24)** |
| PayRun | Mishahara | One month's pay for everyone |
| Payslip | Hati ya malipo | One worker's month, as approved, line by line; printed on A4 (WAGE-5) **(v1.75)** |
| Approving a month | Idhinisha | Its numbers are final; not the same as paying (*Lipa*) **(v1.70)** |
| PayslipPayment | Lipa · Amelipwa · Hajalipwa | A payslip handed out to its worker; *Bado kulipa*, what is still to hand out **(v1.72)** |
| `signature` | Sahihi | A worker's signature, drawn on the screen as they are paid in cash **(v1.72)** |
| PayCorrection | Marekebisho | A mistake found after a month's approval, put right in a later month's pay: *Ongeza malipo* or *Punguza malipo*, with its reason **(v1.73)** |
| A worker's own page | Siku na malipo yangu | One's own days and pay, read only, from the PIN's welcome or the office home (A4) **(v1.74)** |
| Job | Kazi ya mashine | A grinding or mixing order |
| Flag | Tofauti | A difference someone must explain |
| Document | Kumbukumbu | A record a device saves at the counter and sends to the server: a sale, a clock-in; English screens say *record* **(v1.21)** |

Times of day are written as the shop's clocks show them: `07:55`, `18:02`, 24 hours, in the shop's own zone, never in Swahili time (`saa 1:55 asubuhi`), so a screen reads as the shop's rules do ("late after 08:00") (Jack, SYNC-11) **(v1.24)**. Swahili screens add the part of the day, so `07:55` is never read as Swahili time, where *saa saba* is 13:00: *asubuhi* from 05:00, *mchana* from 12:00, *jioni* from 16:00, *usiku* from 19:00 ("saa 07:55 asubuhi", "saa 18:02 jioni"); English shows the time alone (Jack, SYNC-11's review) **(v1.24)**.

## Appendix A — Diagram

Renders on GitHub.

```mermaid
erDiagram
    SHOP ||--|{ SIDE : has
    SHOP ||--o{ DEVICE : registers
    SIDE ||--|{ STOCK_LOCATION : keeps
    SIDE ||--o{ DRAWER_SESSION : "opens daily"
    PAYMENT_ACCOUNT ||--o{ DRAWER_SESSION : "cash drawer"
    PRODUCT ||--|{ SELLING_UNIT : "sold as"
    SELLING_UNIT ||--|{ PRICE : "dated prices"
    PRODUCT ||--o{ BATCH : "lots (drugs)"
    STOCK_LOCATION ||--o{ STOCK_MOVEMENT : ledger
    PRODUCT ||--o{ STOCK_MOVEMENT : moves
    SIDE ||--o{ SALE : owns
    SALE ||--|{ SALE_LINE : has
    SELLING_UNIT ||--o{ SALE_LINE : "sold in"
    CONTACT |o--o{ SALE : buys
    PAYMENT ||--o{ PAYMENT_ALLOCATION : "applied by"
    SALE ||--o{ PAYMENT_ALLOCATION : "paid by"
    PAYMENT_ACCOUNT ||--o{ PAYMENT : receives
    DRAWER_SESSION ||--o{ MONEY_MOVEMENT : records
    CONTACT ||--o{ BALANCE_ENTRY : ledger
    BALANCE_ENTRY ||--o{ ALLOCATION : clears
    SHOP ||--o{ STAFF_MEMBER : employs
    USER ||--o{ STAFF_MEMBER : "works as"
    STAFF_MEMBER ||--o{ ROLE_ASSIGNMENT : holds
    STAFF_MEMBER ||--o{ ATTENDANCE_EVENT : clocks
    PAY_RUN |o--|{ PAYSLIP : has
    PAYSLIP ||--|{ PAYSLIP_LINE : lists
    STAFF_MEMBER ||--o{ PAYSLIP : gets
```
