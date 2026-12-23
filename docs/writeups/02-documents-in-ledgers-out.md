# Documents in, ledgers out

*First draft, 23 December 2026. How one sale, made on a shop laptop with no internet, becomes lines in the shop's stock and money books that nobody can quietly change.*

![On the demo, Asha sells a sprayer with no internet: one tap saves the sale on the laptop, and the screen says one record is waiting. When the internet is back, it says every record has been sent, with no tap.](../media/offline-sale.gif)

## The problem

MPC is a family agro-vet shop in Usa River, near Arusha in Tanzania. Its drugs side uses a commercial program; the rest is in paper books, and on the busier foods side a cash sale leaves no record at all. At closing, the money on paper doesn't match the cash, and nothing explains the difference.

A system that only stores the latest numbers doesn't fix that. If the stock says 26 and the shelf holds 24, "26" can't tell you what happened. If anyone can correct a sale by typing over it, the difference disappears from the screen, not from the drawer.

So the owner needs two things: numbers that are exact, and a history that explains them. And the counter has to keep selling when the internet is down.

## The idea

The design is one sentence ([ADR-0008](../adr/0008-documents-in-ledgers-out.md); an ADR is a short record of one decision): **people make documents; only the server writes ledgers.**

- A **document** is everything that happened in one action. A sale is one document: what was sold, at what price, and the cash that paid for it.
- A **ledger** is a book of lines that are only ever added. Stock is one: +1,000 kg opening, −150 kg sold, −12.5 kg sold loose. The number on the shelf is the sum of the lines.

A laptop never sends "the stock is now 25". It sends "I sold one". Two laptops that were both offline would overwrite each other's "25", but two sales of one simply add up.

## One sale, all the way through

This is the sale in the GIF. The internet is off. Asha sells a sprayer for 45,000 shillings, the customer gives 50,000, and she hands back 5,000. (The shop, the people and the prices are made up.)

### On the laptop: one document

When she taps *Thibitisha* (confirm), the laptop builds this ([`confirm.ts`](../../frontend/src/app/%28counter%29/sale/confirm.ts); the receipt's number is added as it is saved), shown here with its ids left out:

```json
{
  "number": "D6-0002",
  "rounding_step": "1.00",
  "total": "45000.00",
  "lines": [
    {
      "quantity": "1.000",
      "list_price": "45000.00",
      "floor_price": null,
      "unit_price": "45000.00",
      "line_total": "45000.00",
      "batch": null
    }
  ],
  "cash": { "amount": "45000.00" }
}
```

Three details matter:

- **The ids are made on the laptop**, for the sale, each line and the payment, and so is the receipt's number ([ADR-0007](../adr/0007-ids-and-numbers-are-made-on-the-device.md)). There is no server to ask.
- **The prices are copied in.** The sale carries the price the customer heard, so a new price tomorrow never changes a sale made today.
- **Amounts are text, never floating-point numbers**, which can't hold every decimal exactly ([ADR-0024](../adr/0024-exact-numbers-everywhere.md)).

The laptop saves the document, its place in the queue and a note that one sprayer has left the shelf, all in one transaction ([`outbox.ts`](../../frontend/src/offline/outbox.ts)). How it then reaches the server is the subject of the [first write-up](01-offline-first-outbox-change-log.md).

### On the server: five kinds of row

One function, [`post_sale`](../../backend/apps/sales/services.py), turns the document into rows. *Dawa* is the shop's drugs side; each side has its own drawer and its own shelf.

```
 the document                    the server's rows
                             ┌─ Sale               D6-0002 · completed · 45,000
                             ├─ SaleLine           1 × sprayer at 45,000
 one sale, one document  ───▶├─ Payment            45,000 cash, into Dawa's drawer
                             ├─ PaymentAllocation  that payment → this sale, 45,000
                             └─ StockMovement      −1 sprayer, off Dawa's shelf
```

**PaymentAllocation** looks unnecessary here, since one payment pays for one sale. It is there because that won't stay true: a customer will pay part of a debt, or clear three old ones at once. Keeping "money arrived" apart from "what it paid for" means those cases need more rows, not a different design.

All of it is written in **one database transaction**: every row is kept, or none is. If the stock book refuses a line, the cash disappears with it, so there is never money in the drawer for a sale that doesn't exist. `test_refused_stock_line_leaves_nothing` makes the last step fail and checks that nothing is left ([`test_post_sale.py`](../../backend/apps/sales/tests/test_post_sale.py)).

## Nobody edits the books

Sale lines, payments, allocations and stock movements are **append-only**: you can add a row, never change or delete one. The rule is kept in two places ([ADR-0021](../adr/0021-posting-services-and-append-only-ledgers.md)):

1. In Python, the [`AppendOnly`](../../backend/apps/core/models.py) base class refuses to save a row a second time, or to delete one. This gives a clear error early, but a bulk update or hand-typed SQL goes around it.
2. In PostgreSQL, a *trigger*, a rule the database runs by itself before a change, refuses the same thing, whatever code asks ([`operations.py`](../../backend/apps/core/operations.py)):

```sql
CREATE TRIGGER append_only
    BEFORE UPDATE OR DELETE ON sales_saleline
    FOR EACH ROW EXECUTE FUNCTION core_append_only();
```

`test_sale_line_update_fails_in_database` goes straight past the Python check and expects the database to say no ([`test_sale_tables.py`](../../backend/apps/sales/tests/test_sale_tables.py)).

People still make mistakes, so each book has its own way to fix one:

- **Stock:** a new line, a *reversal*, with the opposite quantity, pointing at the wrong one. Both stay in the book ([`reverse_movement`](../../backend/apps/inventory/services.py)).
- **Payments:** a *void stamp*: who, when and why. It is the one change the trigger lets through, and only once (`test_void_stamp_fills_once_in_database`, [`test_payments.py`](../../backend/apps/money/tests/test_payments.py)).

Both are built and tested, but no screen offers them yet.

The lock has a limit. The database user that owns the tables could still switch the trigger off or empty a table, and today the app connects as that user. Before a second shop joins, the app gets a user of its own without that right.

The `Sale` row itself is not a ledger. It has a status, which will move when a sale can be cancelled. It can't be deleted, and every edit to it is recorded ([ADR-0036](../adr/0036-office-edits-are-recorded-by-our-own-trigger.md)).

## The number on the shelf

Adding up the whole stock book on every search would get slower each month, so a running total, `StockBalance`, sits beside it. It is a copy for speed; the book is the truth.

A copy can go wrong when two sales arrive together. If both read "100" and both write "99", one sale is lost. So the code never reads the total before changing it. PostgreSQL does the sum itself, on a row it has locked ([`services.py`](../../backend/apps/inventory/services.py)):

```python
StockBalance.objects.filter(**key).update(quantity=F("quantity") + line.quantity)
```

Three tests guard this. `test_total_added_in_the_database` reads the SQL itself, to prove that the total is added to and never read first. `test_two_posts_at_once_lose_nothing` runs two postings at the same moment ([`test_posting.py`](../../backend/apps/inventory/tests/test_posting.py)). `test_balance_always_equals_the_sum` uses Hypothesis, a tool that invents test cases: it makes up a hundred different weeks of stock on every run, and checks after each one that the total equals the sum of the lines ([`test_book_and_totals.py`](../../backend/apps/inventory/tests/test_book_and_totals.py)).

## The same sale, sent twice

The connection can drop after the server saves a sale and before the laptop hears about it. The laptop then sends it again, and there are two guards against counting it twice:

1. The push keeps its answer for every document it has accepted or refused. An id it has answered gets its first answer back, and nothing is posted (`test_pushed_twice_same_answer`, [`test_sale_document.py`](../../backend/apps/sync/tests/test_sale_document.py)).
2. The sale's id is also its primary key, and the sale is the first row written. A repeat that got past the first guard would stop there, before any cash or stock (`test_posted_twice_kept_once`).

## A sale that breaks a rule

A laptop that has been offline all morning has old information. Perhaps the owner stopped selling a product at nine, and Asha sold one at ten.

A usual API would answer "400, not for sale". But the customer has paid and gone home. Refusing the record doesn't undo the sale; it only makes the books wrong. So the server **keeps the sale and raises a flag** for a manager to look at ([`documents.py`](../../backend/apps/sales/documents.py)):

| What the server finds | What it does |
|---|---|
| The product was archived, or isn't sold on this side | keeps the sale, flags `not_for_sale` |
| A price below the lowest one allowed (the sale screen can't do this yet; the server checks anyway) | keeps the sale, flags `below_floor` |
| Its own total differs from the laptop's | keeps the laptop's total, the money that changed hands, and flags `total_mismatch` with both |
| The seller wasn't allowed to sell | keeps the sale, flags `permission_break` ([`push.py`](../../backend/apps/sync/push.py)) |
| Something that can't be kept at all, such as lines that don't add up to the document's own total | refuses it, and flags `invalid_document` |

The last row is a different kind of problem: the document can't be turned into rows. Nearly always that means a bug in the laptop's code. One case doesn't, and it is a known gap: the office starts tracking a medicine by batch while a laptop is offline, and the laptop sells it without naming one. Either way, the laptop sets the sale aside and shows it ([`needs-attention.tsx`](../../frontend/src/app/%28counter%29/needs-attention.tsx)), and a manager gets the flag, so it isn't lost.

The third row should never happen. The same sums run in Python and in TypeScript, and both are tested against one shared file of examples, [`sale.json`](../../shared/test-vectors/sale.json). The flag is there in case that isn't enough.

**Stock below zero** never stops a sale either. If the system says 0 sprayers and Asha is holding one, the system is wrong. So the screen warns her ([`stock-warning.ts`](../../frontend/src/app/%28counter%29/sale/stock-warning.ts)) and lets her sell, and the total goes to −1 ([ADR-0010](../adr/0010-the-stock-number-never-blocks-a-real-sale.md)). A shop that wants to block such sales can switch that on (`whyHeld`, [`confirm.ts`](../../frontend/src/app/%28counter%29/sale/confirm.ts)).

## What it costs

- **More tables, and more rows.** One sprayer is five rows, a running total to update, and the sync's own notes.
- **Fixing data is slower on purpose.** There is no quick `UPDATE` for a wrong line, even for me. Every repair is a new row or a void stamp, with a reason.
- **Migrations meet the trigger too.** Making an existing column required, or correcting old rows in a migration, runs an `UPDATE`, which a ledger with rows in it refuses. Such a change has to be planned ([`operations.py`](../../backend/apps/core/operations.py)).
- **Flags need a person.** "Accept, then flag" only works if a manager reads the flags.
- **The laptop has to pretend for a while.** Until the server answers, it shows its own guess of the stock, and it must drop that guess at exactly the right moment. The first write-up explains how.

## What isn't built yet

Today a sale is one-screen, in cash and paid in full, and it runs on a demo with made-up data, not yet in the shop. These come next, and each should add rows, not change the design:

- mobile money, bank payments and paying in parts;
- credit (*madeni*), with a third book for who owes what;
- bargaining down to a lowest price, with an approval below it;
- cancelling a sale, and returns;
- medicines sold by batch and expiry date, which the sale screen holds back for now (`whyHeld` again);
- a flag for stock still below zero when the day closes, and a nightly check that every running total still equals its book.

Every step of this is planned in the open, in the [build plan](../04-build-plan.md).
