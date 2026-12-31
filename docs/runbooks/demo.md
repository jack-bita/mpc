# Runbook — the demo

**What:** the public demo at <https://mabatinipumba-demo.onrender.com>: the same code as the real shop, with fake data only (ADR-0029). Every merge to `main` updates it with no manual step (OPS-2).
**When:** the first setup once, after OPS-2 merges; the database every 30 days; and whenever a deploy turns red.
**Files:** `render.yaml` (the demo on Render), `backend/start-demo.sh` (how the demo starts), `backend/apps/demo/services.py` (the demo seed: the demo's shop and people, DATA-1), `.github/workflows/deploy-demo.yml` (the deploy, and the nightly reset), `scripts/smoke_demo.sh` (the check after it). Each file's header explains it.

Two words used below:
- **Blueprint:** Render's name for a `render.yaml` file in a repo. Render reads it and creates, or changes, the services and databases it describes.
- **Digest:** the fingerprint of an image's content, `sha256:…`. A tag such as `:main` can later point at another image; a digest always names the same one.

## What lives where

| What | Source of truth | Put in place by |
|---|---|---|
| The web service and the database on Render | `render.yaml` | Render, when the Blueprint is created and each time the file changes on `main` |
| The backend image | `backend/Dockerfile` | `deploy-demo.yml`, job `publish`, to `ghcr.io/jack-bita/mpc-backend` |
| The secret key, the PIN pepper, the database's details | Render | Render, by itself (`generateValue`, `fromDatabase` in `render.yaml`) |
| `DJANGO_ALLOWED_HOSTS` | Render: the service's *Environment* page | Jack, once, when the Blueprint is created |
| `DEMO_SEED=yes`, the demo seed's sign (DATA-1) | `render.yaml` | Render, when it syncs the Blueprint |
| The demo's shop and people | `backend/apps/demo/services.py` | The demo's start, which runs the seed |
| The deploy hook and the demo's address | GitHub: the `demo` environment | Jack, by hand, once (*First setup*, below) |

No secret is in the repo. The deploy hook is the only one GitHub holds. Never regenerate `PIN_PEPPER` on Render: every PIN on the demo would stop working, and each person would need a new one.

**A new variable in `render.yaml`** (PPL-2 added `PIN_PEPPER`) reaches the service when Render syncs the Blueprint after the merge, usually before the new image is built. After such a merge, check that the service's **Environment** page lists it, and that the *Deploy demo* run is green.

## How a deploy happens

1. A pull request is squash-merged into `main`. *Deploy demo* starts in the repo's **Actions** tab.
2. **`publish`** builds the image and checks it (`make check-image`, the same as CI), with the merge's commit as its version. It pushes the image to GitHub Container Registry as `:main` and `:<commit>`, then reads its digest. A nightly run's version is the commit, `-nightly-` and the run's number, and its image is pushed under that name, so the night's check waits for the restarted demo, and a merge's image keeps its own name.
3. **`deploy`** calls Render's deploy hook with that digest. Render pulls exactly that image and starts it with `backend/start-demo.sh`, which runs `migrate` and `createcachetable` (the pairing limits' cache tables, AUTH-5) first, then the demo seed (`seed_demo`, below), then gunicorn. Render keeps the old version running until the new one is up.
4. **`deploy`** then runs `scripts/smoke_demo.sh`. It asks `/api/health/` every 10 seconds until the answer carries the merge's commit (up to 15 minutes). Then it checks that `/` shows *Karibu* over HTTPS, and that `http://` is redirected to `https://`.
5. Green: the demo runs the merge. Red: see *Troubleshooting*.

One deploy runs at a time. A merge that arrives meanwhile waits for it. If a third merge arrives too, it takes the waiting one's place, and the skipped run shows as cancelled. Nothing is lost: the demo only needs the newest `main`.

## The demo's people, and the nightly reset

The demo seed (`manage.py seed_demo`, DATA-1) makes one made-up shop, *Duka la Mfano*, with the sides Dawa and Vyakula. Its logins are public on purpose: visitors need them, and they open fake data only.

| Who | Logs in with | Where |
|---|---|---|
| Meneja, the manager, on every side, who may also change the shop's rules (SHOP-5), type the workers' meal money (WAGE-7) and approve the month's pay (WAGE-3) | `meneja@example.com` and the password `jaribu-demo` | his tile on a laptop tapped in with *Jaribu demo*, which opens `/login/` with both filled (OPS-13); or `/login/`, on a phone or a second browser |
| Asha, a seller on Dawa | PIN `2580` | a laptop's PIN screen: one tapped in with *Jaribu demo* shows it on her tile (OPS-3), or one the manager registered |
| Baraka, a seller on Vyakula | PIN `1470` | the same, on his tile |

None of them can open the admin: nobody the seed makes is `is_staff`. And nobody can change a password or a PIN on the demo (`demo.logins_fixed`), as every visitor shares them: a visitor who changed Meneja's password would otherwise lock out everyone after them until the next day. Meneja holds `settings.manage`, the owner's key to the shop's rules, so a visitor can try *Badilisha* on *Mipangilio ya duka*: a visitor's new value starts tomorrow or later, so the nightly reset makes the shop again before it comes, and keeps no note (`demo.rules_from_tomorrow`, `demo.no_note`): one visitor's change never shows to the next. The sides stay as the seed made them (`demo.sides_fixed`): nobody can switch, rename or add one there, as Meneja's key to the rules is also the key every change to a side asks for.

**Jaribu demo** (OPS-3). One tap on the Karibu screen makes the visitor's browser a laptop of the shop, with no code and no manager: named by its code ("Demo K7P2-MXQ9"), confirmed by Meneja, on Dawa. The PIN screen then shows each seller's PIN on their tile. The button shows only while the database holds the demo shop alone, and the server refuses the tap otherwise (`demo.closed`). After the daily reset, yesterday's browser finds itself unregistered and taps again; its old copy of the shop is deleted then. Taps count with the pairing start's limit: 10 an hour per network. A browser whose demo device Meneja blocked (any visitor can, with Meneja's password) is refused at its next request, tap included (`device.blocked`), and the app can't clear the key's cookie, which page scripts can't read: it works again after the next reset, or at once once its owner clears the site's data in the browser's settings.

**The days before today** (DATA-8, DATA-2). The demo starts with every day from the 1st of last month to yesterday already worked, so it always holds one whole month gone by: on 28 November, the whole of October and November to the 27th. Attendance, its two fines, and each person's first day and pay start on that 1st, and *Laptop ya Dawa* has sent Asha's, Baraka's and Meneja's Ingia and Toka through the push, as a laptop back online does. Most days are on time. The newest, counted back from yesterday: Asha is late twice (500 and 1,500), has a half day, and two days to decide, her latest working day, an Ingia with no Toka, and her third latest, out before closing; Baraka is late once and absent once, and has one day to decide, his second latest, in after 08:30; Meneja is late once. And last month's own, counted from its 1st, so its payslips show every kind of line: Meneja late on its 2nd working day (500); Asha late on its 3rd (500) and a half day on its 6th; Baraka absent on its 4th and late at 08:05 on its 7th (1,500). None of last month's own waits for a decision. So Meneja's *Mahudhurio ya mwezi* shows a line per worker and *Zinahitaji uamuzi (3)*. *Laptop ya Dawa* is listed among the shop's devices, confirmed by Meneja; no browser holds its key. The days move with today, and the minutes are the same at every reset.

**Goods and past sales** (DATA-9). The shop has sold on every working day from the 1st of last month to yesterday, in cash and at the list price: some four sales a day on Dawa and five on Vyakula, one more on each on a Saturday. So Meneja's *Mauzo* opens on today at 0, which waits for the visitors' own sales, and ‹ goes back a day; *Mwezi* and *Mwaka*, in the sheet under the day's name, show the months: on 24 December 2026, November 8,806,475 and December 6,032,750. The shop is closed on Sundays, so on a Monday the first ‹ shows no sale. Whoever was at work made each sale, by the same days as *Mahudhurio ya mwezi*: Asha on Dawa, Baraka on Vyakula, and Meneja on the side of one who is late, absent or gone home. Dawa's sales came from *Laptop ya Dawa*, whose receipts start D1, and Vyakula's from a second laptop, *Laptop ya Vyakula*, whose receipts start F2; both are among the shop's devices.

The shelves were full on the first day, and new goods come each Monday, so every product with a kipimo has goods, and *Uza* shows how many. A visitor who sells more than the shelf holds takes it below 0, as at a real shop, until the next reset. Five medicines that expire have their goods in lots, their dates counted from the day the demo is made: one of Ivermectin's ends in 25 days, and the kideri vaccine's in 80. None of the five has a past sale, as the counter can't sell one yet (SALE-8). The amounts are the same at every reset, and a day keeps its sales from one morning to the next.

**The drawers** (CASH-1). Each of those days started with its two cash drawers opened, with some change in them, 10,000 to 40,000, by whoever came first of the two who may count that side's: so every past sale's cash is in a drawer's day. Today's two are closed until a visitor opens them: *Jaribu demo* makes a laptop of Dawa, so the first to tap *Uza* there reads *Droo ya Dawa bado haijafunguliwa leo*, taps *Fungua droo*, types what is in the drawer, and sells; or taps *Droo* on the PIN's welcome. A drawer is opened once a day, so every visitor after them finds it open, with that amount, until the next reset. Vyakula's waits for a laptop somebody registers on that side.

**Three flags to try** (CTRL-4). *Laptop ya Dawa*'s pushes raise three: one tap sent last, after the later records, so its missing number is flagged and then closed by the system; and after its last record, one the server doesn't know, one number too far, so a missing number and a refused record of Asha's both wait. So Meneja's *Tofauti* shows *Zinasubiri (2)* and one closed. A visitor's note is one of three ready ones (`demo.ready_reasons`). None is about a tap's time or its worker, so *Zinahitaji uamuzi* stays as it is; a flag a visitor closes stays closed until the next reset.

**Meal money** (WAGE-7). Meneja holds `meals.record`, the owner's key to the workers' meal money, so *Hela ya chakula* on the office home shows those same days: a made-up 3,000 on each working day but one, the fifth back from today, which says *Haijaandikwa* for a visitor to type. Each day's 3,000 is split among whoever came: 1,000 each when all three did. A visitor types today or a day gone by, with no *Maelezo* (`demo.no_note`), and crosses out any row with the one ready reason, *Kiasi kimekosewa* (`demo.ready_reasons`): what they typed, and what they crossed out, stays until the next reset. Asha and Baraka lack the key, so a laptop's PIN screen shows them no *Hela ya chakula*.

**Advances** (WAGE-8). Meneja holds `money.advance`, as every manager does, so *Advansi* on the office home shows three made-up ones of those same days: Baraka's 30,000 of the latest working day, Asha's 20,000 of the eighth back, and Asha's 15,000 of last month's 5th working day, each in the month of its own day and off that month's pay. A visitor types one for Asha, Baraka or a worker they added with a daily pay, never for Meneja, with no *Maelezo* (`demo.no_note`), and crosses out any of them with the one ready reason, *Kiasi kimekosewa* (`demo.ready_reasons`), until the next reset. Asha and Baraka lack the key.

**The month's pay** (WAGE-2). Meneja holds the two keys of pay, so *Mishahara* on the office home shows the same days' pay: a total for Asha, Baraka and himself, and the total of all; a name opens that worker's lines, and a worker's own page shows them too, in *Malipo ya mwezi*. Nothing of an open month's is kept: it follows whatever a visitor decides, types or crosses out, and a visitor who taps *Ingia* and *Toka* on a laptop adds *Leo*, which mostly waits for a decision, as the two taps come minutes apart. Last month, whole, is one ‹ away (*Mwezi uliopita*): on 28 November 2026, October, Asha 222,000, Baraka 232,500 and Meneja 377,000, the meal money handed out each day already taken off.

**Approving the pay** (WAGE-3). Meneja holds `pay.approve`, the owner's own key, so a visitor can try *Idhinisha* both ways. *One who left*, on any day: on *Wafanyakazi* add a worker with a first day a day or more back and a daily pay, then mark them left (*Ameondoka*); their name on *Mishahara* opens their pay, which offers *Idhinisha malipo ya …*. *A whole month*, on any day (DATA-2): *Mishahara* of last month, one ‹ away, offers *Idhinisha* and the month's name. On a month's first three working days the newest days to decide fall in it too, so its sheet says *Amua siku hii kwanza* and links each; once they are decided, it approves. Nobody can mark Meneja paid, as nobody marks their own pay paid, so on the month's sheet he stays *Hajalipwa*. The seed approves nothing itself. What a visitor approves stays closed until the next reset, for every visitor: no decision, tap, rate, meal money or advance of it can be added or crossed out.

**The month's pay on paper** (WAGE-5). Once a visitor approves *one who left*, their pay page offers *Chapisha hati ya malipo*: their payslip on an A4 page, each line as kept, with *Chapisha* to print it or save it as a PDF; the demo keeps no signature, so its box says so. *Mishahara* of a whole month approved, last month on any day as above, offers *Chapisha orodha* (the month's sheet, each payment with a space to sign by pen), *Chapisha hati za malipo* (every payslip, one page each) and *Pakua Excel* (`mishahara-<month>.xlsx`). Nothing is kept by any of them, so they need no reset of their own.

**A worker's own days and pay** (WAGE-4). Everyone logged in finds *Siku na malipo yangu*: Asha and Baraka on a laptop's PIN welcome, under *Mahudhurio*, with the internet only, and Meneja on the office home too. It shows that person's own days of the seed and nobody else's: on *Siku* the calendar Meneja sees of them, each day in a sheet with its taps, and on *Malipo* their pay so far, *Bado hayajaidhinishwa, yanaweza kubadilika.*; a month a visitor approved shows its payslip, who approved it and how it was paid. Nothing on it changes anything, so it needs no reset of its own.

**When it is made again.** The seed runs on every start of the demo, after the migrations:
- on a new database (the first setup, or every 30 days) it makes the shop;
- on the first start of a new day, in Arusha's time, it wipes the database and makes the shop again, so whatever visitors changed is gone;
- on a wake-up from the free plan's sleep the same day, it keeps the shop as visitors left it.

A deploy during the day keeps the day's shop too, so a merge that changes the seed shows the next morning, unless the day's shop lacks something the new seed makes (a rule, a closure, a person's key or rate, the weeks of taps, their meal money or advances, the flags, the goods, the past sales or the drawers' openings): then the deploy makes it again at once (#275, DATA-8, CTRL-4, WAGE-7, WAGE-8, DATA-9, CASH-1). Every night at 00:30 in Arusha (21:30 UTC), *Deploy demo* runs by itself (`schedule` in `deploy-demo.yml`), and its start is the one that finds yesterday's shop. There is no button to reset it during the day: the free plan has no shell, and the night does it.

Making the shop takes about 80 seconds on Jack's laptop when nothing else keeps it busy, most of it the past sales, each sent through the push. On Render the whole start took one to two minutes before them (21, 22 and 24 December 2026), and takes 5 minutes 18 seconds with them, timed on DATA-9's own deploy (24 December 2026), which made the demo again in the daytime; the smoke test waits up to 15. While a shop is being made, a visitor's page waits: the old rows go and the new ones come in one transaction, which holds the tables until it ends. The browser tests' own demo has 5 minutes to start (`compose.e2e.yml`), and needs about two on a quiet laptop, so run `make check` when nothing else heavy runs there.

**Check, the morning after DATA-1 merges** (*not yet tried*): the evening before, log in as Meneja and rename the demo's laptop, or register one. The next morning: Actions → *Deploy demo* shows a green run started by `schedule`; `/api/health/` shows a version ending in `-nightly-` and a number; the change is gone; and Meneja still logs in. A night whose new start fails turns that run red, as a merge's does.

**GitHub pauses a public repo's schedules after 60 days with no commit.** It sends an email. Actions → *Deploy demo* → **Enable workflow** starts the nightly runs again.

## First setup (once, after OPS-2 merges)

1. **The first run is red, on purpose.** After the merge, *Deploy demo* runs: `publish` is green and the image is on GitHub; `deploy` stops at *Check that the demo is set up*, because the steps below aren't done yet.
2. **Check that the image is public**, so Render can pull it without a password: <https://github.com/users/jack-bita/packages/container/mpc-backend/settings> → **Danger Zone** shows its visibility. On the first setup (24 Oct 2026) it was public already: GitHub linked the package to this public repo when the workflow pushed it. If it says private: **Change visibility** → **Public**. The image holds only code that is public already; `backend/Dockerfile.dockerignore` keeps `.env` and `private/` out of it.
3. **A Render account**, free: <https://render.com> → **Sign up**, with GitHub or by email. Use a workspace with no other free database: Render allows one per workspace. When Render asks for access to GitHub (at sign-up, or in step 4 after an email sign-up), choose **Only select repositories** → `mpc`.
4. **The Blueprint.** Render → **New** → **Blueprint** → the `mpc` repo, branch `main`. Render reads `render.yaml` and lists `mabatinipumba-demo` (a web service) and `mabatinipumba-demo-db` (a database). It asks for one value: `DJANGO_ALLOWED_HOSTS` = `mabatinipumba-demo.onrender.com`. Apply. Render creates the database, then the service, pulls the image, runs the migrations and starts it.
   - On the first setup (24 Oct 2026) the free plan took both as written: the image-backed service and PostgreSQL 18. If Render ever refuses a line of `render.yaml`, write down its exact message, and fix the file in a small pull request before going on.
5. **Check the address** on the service's page. If Render added letters to the name (the name was taken), put that host in the service's **Environment** → `DJANGO_ALLOWED_HOSTS`, and use that address in step 7 too. Then also change the address in the README and in this runbook, in a small pull request.
6. **Copy the deploy hook:** the service → **Settings** → **Deploy Hook** → copy. It is a secret: whoever has it can start deploys. Paste it only into GitHub, in the next step.
7. **The `demo` environment on GitHub:** the repo → **Settings** → **Environments** → `demo`. The first run already created it, empty and with no rules, because GitHub creates any environment a job names. Open it and set:
   - **Deployment branches and tags:** *Selected branches and tags* → add the rule `main`. Only workflows on `main` can then read its secret.
   - **Environment secrets** → `RENDER_DEPLOY_HOOK_URL` = the hook.
   - **Environment variables** → `DEMO_URL` = `https://mabatinipumba-demo.onrender.com` (no `/` at the end).
8. **Run the deploy again:** Actions → the **newest** red *Deploy demo* run → **Re-run failed jobs**. `deploy` turns green. Only the newest: an older run would deploy its older image, and its smoke test would still pass, so the demo would quietly go back in time.

**Check:** open <https://mabatinipumba-demo.onrender.com/api/health/>; the `version` is the merge's commit. The repo page shows a deployment to `demo` with the address. The next merge to `main` updates the demo with nobody touching anything.

**Check once, after the first green deploy** (the open points of OPS-2's *Watch out*). Both passed on the first setup, 24 Oct 2026; run them again after a change to the caching or to Render's settings:

```bash
curl -s -o /dev/null -D - -H 'Accept-Encoding: br, gzip' https://mabatinipumba-demo.onrender.com/ | grep -iE 'content-encoding|cache-control'
curl -sI "https://mabatinipumba-demo.onrender.com$(curl -s https://mabatinipumba-demo.onrender.com/ | grep -o '/_next/static/[^"]*' | head -n 1)" | grep -i cache-control
```

- The first shows `content-encoding: br`: Render's proxy compresses the answers, so Django doesn't. It also shows `cache-control: max-age=0, public`: the page is checked again on every visit.
- The second shows `cache-control: max-age=315360000, public, immutable`: a file named after its content is kept for good.

## Every 30 days: the free database

Render's free PostgreSQL expires 30 days after it is created, and Render deletes it 14 days later. From the day it expires it is locked: the demo can't read it, and its pages fail. Render sends an email before that day, and the database's page shows the date (*Your database will expire on …*). The data is fake, so nothing needs saving. Do this a few days **before** the date, not after it: then the demo is down only for the few minutes the steps take.

1. Render → `mabatinipumba-demo-db`: note the date at the top of its page.
2. Render → **Blueprints**: check that the demo's Blueprint is there, connected to `mpc`. It is the recipe that makes the database again in step 4, so check it before deleting anything.
3. `mabatinipumba-demo-db` → **Settings** → **Delete Database**, and type what Render asks for to confirm. The page warns: *To prevent this resource from being recreated after deletion, first remove it from Blueprint mabatinipumba-demo or disconnect the Blueprint entirely.* Being recreated is what we want here: delete it, and leave the Blueprint as it is.
4. Render → **Blueprints** → the demo's Blueprint → **Manual Sync**. Render creates the database again from `render.yaml`, and the service's `DB_*` values follow it. Wait until the database says **Available** (about a minute). Its page now shows a date 30 days later.
5. The service, `mabatinipumba-demo` → **Manual Deploy** → **Deploy latest reference**, and wait until it says **Live**. The start runs every migration on the empty database, makes its cache tables, and the demo seed makes the demo's shop. Don't skip it because the demo still looks fine: until this deploy the old run is still up, and `/api/health/` answers `ok` all along, as it never reads the database.
6. Check <https://mabatinipumba-demo.onrender.com/api/devices/v1/demo/open/>: it answers `{"open":true}` once the demo's shop is in the new database.

*Tried on 17 Nov 2026*, six days before the first database expired: the steps worked as written here, and the new database expires on 17 Dec 2026.

## What the free plan means

- **It sleeps** after 15 minutes with no visitor. The next visit wakes it, which takes about a minute. The smoke test waits for that. A wake-up keeps the day's demo shop as visitors left it.
- **No shell, no one-off jobs.** Nobody can run `createsuperuser` or any other command there: the demo's people come from the seed at the start, and none of them can open the admin. So the admin's login page, which has no rate limit yet, has nothing to guess.
- **No files survive a restart.** The app keeps nothing on disk; everything is in the database.
- **One instance, 512 MB.** The image's two gunicorn workers fit.

## Troubleshooting

- **`deploy` fails at *Check that the demo is set up*:** the `demo` environment, its secret or its variable is missing (*First setup*, step 7).
- **`deploy` fails at *Ask Render to deploy this image* with a 400 or 404:** the image in `imgURL` must have the same name as the one in `render.yaml` (`ghcr.io/jack-bita/mpc-backend`). Or the hook was regenerated and the secret still holds the old one.
- **The smoke test waits, then fails:** open the service's **Logs** on Render.
  - *Failed to pull image* or *unauthorized*: the package isn't public (*First setup*, step 2).
  - A migration error: the new version never started, and the old one still runs. Fix the migration in a new pull request.
  - `DisallowedHost` / `Invalid HTTP_HOST header`: `DJANGO_ALLOWED_HOSTS` doesn't hold the demo's host (step 5). A line about `localhost:10000` is Render's own port check and does no harm.
  - Database connection errors: the free database expired (*Every 30 days*).
- **The new version stops at start with `The environment variable PIN_PEPPER is not set`** (or another variable `render.yaml` names): the deploy reached Render before the Blueprint sync added it. The old version keeps running. Render → **Blueprints** → the demo's Blueprint → **Manual Sync**; check the service's **Environment** page lists the variable; then re-run the newest *Deploy demo* run.
- **The demo doesn't wake up** (a visit waits, then fails) and no run is red: a wake-up runs the seed too, with no smoke test after it, and the first wake-up of a day is the one that wipes and makes the shop again. Render → the service → **Events** and **Logs** say why: a seed's `Refused: …` line, or a database error. Fix the cause, then **Manual Deploy** → **Deploy latest reference**.
- **The new version stops at start with `The environment variable FILES_ROOT is not set`:** the deploy reached Render before the Blueprint sync added `FILES_IN_DATABASE` (the first deploy after CTRL-3). The same fix as for `PIN_PEPPER`, above, checking that the **Environment** page lists `FILES_IN_DATABASE`. Never set `FILES_ROOT` on the demo instead: its disk is wiped at every restart, and every photo kept there would vanish (`config/settings/prod.py`).
- **The new version stops at start with `Refused: DEMO_SEED=yes is not set`:** the deploy reached Render before the Blueprint sync added the seed's sign (the first deploy after DATA-1, or after the sign changed). The old version keeps running. The same fix as for `PIN_PEPPER`, above: **Manual Sync**, check the **Environment** page lists `DEMO_SEED`, then re-run the newest *Deploy demo* run.
- **The start stops with `Refused: the database holds a shop that isn't a demo`:** the demo's database holds a live or practice shop, which nothing on the demo can make. The seed refuses to wipe it, and the old version keeps running. Don't force anything: find out how it got there first.
- **The start stops with `The push refused or flagged …'s records` or `The push flagged the demo's records`:** the seed made a tap or a sale the server refuses, or would show on *Tofauti* as wrong: a bug in the seed, or a rule a merge changed. The reset is undone whole, so the shop made before stays, and the old version keeps running. The line names the code or the flag; fix the seed in a new pull request.
- **The demo shows an older commit than `main`:** an older run was re-run after a newer one. Re-run the newest *Deploy demo* run, or merge again.
- **The hook leaked:** the service → **Settings** → **Deploy Hook** → regenerate, then put the new one into the `demo` environment's secret. The old one stops working at once.
