# Testing NaijaPrice on your laptop (before pushing)

You test on a **copy** of your live database: a Neon branch called `local-test`.
Your live site keeps using the real database (the `production` branch), so nothing
you do here affects real users.

---

## Step 1 — Point your laptop at the test copy (one time)

1. Go to **console.neon.tech** and open the **NaijaPrice** project.
2. Click **Branches**, then **local-test**.
3. Click **Connect** (or "Connection string") and copy the string.
   It looks like `postgresql://neondb_owner:...@ep-....neon.tech/neondb?sslmode=require`.
4. In VS Code, create a new file **`NP Backend-V2\.env.local`** containing one line:

   ```
   DATABASE_URL=paste_the_local-test_connection_string_here
   ```

   Save it. This file overrides `DATABASE_URL` from your `.env`, but only on your laptop.
   It is git-ignored, so it never goes to GitHub or Render.

## Step 2 — Double-click the scripts in the `NaijaPrice-V2` folder

| Script | What it does | Window |
|---|---|---|
| `local-1-setup.bat` | Installs packages, upgrades the **test** database, loads the new data | Closes when done (run once, and again after data changes) |
| `local-2-backend.bat` | Starts the API at http://localhost:8000 | **Keep open** |
| `local-3-frontend.bat` | Starts the website at http://localhost:5173 (opens your browser) | **Keep open** |
| `local-4-installable-app.bat` | Optional: production build at http://localhost:4173 to test install + offline | Keep open (stop step 3 first) |

In step 1's output, check the line **`Target database: ep-... / neondb`**. It must be the
**local-test** host from your `.env.local`, not your live one.

> If Windows shows "Windows protected your PC", click **More info** then **Run anyway**
> (it's a plain text script; right-click it and choose Edit to read it first).

## Step 3 — What to check

**Dashboard**
- [ ] The line "Forecasts use official NBS food prices up to May 2026" appears
- [ ] Each card shows "Official, May 2026 · ≈ ₦… est. October 2026"
- [ ] Search "rice" shows only rice items; category chips (Legumes, Meat…) filter the list
- [ ] Choose **Kaduna** in the city menu

**An item page** (click Beans Brown)
- [ ] Header says "per kg" (not "per Per kg")
- [ ] Chart: amber official line, grey World Bank line (click **All history**), dashed line to today's estimate, green crowd dot
- [ ] "Estimated price today ≈ ₦1,454 … +8.1% since May 2026"
- [ ] Market list shows **Demo data** badges and "N people"
- [ ] Set a watch target (e.g. 1400), go back to the Dashboard and see **Your watchlist**
- [ ] The forecast explanation reads naturally (written by Claude, if `ANTHROPIC_API_KEY` is set)

**Submit Price**
- [ ] Submit a silly price (e.g. 99999 for beans): it's "saved for review … usually around ₦…"
- [ ] Submit the correct price: "Updated: this replaces your earlier price"

**Market Explorer**
- [ ] "Cheapest market near me": choose an item, then click **Use my location** and allow it
- [ ] Map view: popups say "Simulated demo data"

**Budget Planner**
- [ ] Add items, refresh the page: your list is still there

**Model accuracy** (Dashboard, then "See the numbers")
- [ ] Leads with "Called the direction right: 56.4% vs 48.9%"

**Installable app** (`local-4-installable-app.bat`)
- [ ] Chrome shows an install icon in the address bar
- [ ] Open an item page, then in Chrome DevTools (F12) go to **Network** and tick **Offline**; reload:
      the page still shows, with the "You're offline" banner

## Step 4 — When you're happy

1. **Commit and push** to GitHub. Render redeploys and its start command runs the
   database migrations on the live database automatically.
2. Load the new data into the **live** database once. Rename `.env.local` to
   `.env.local.off` (so your laptop uses the live `.env` again), then run:
   ```
   cd "NP Backend-V2"
   venv\Scripts\activate
   python -m seed.seeder
   ```
   Check that its `Target database:` line is your live host. Then rename the file back
   if you want to keep testing locally.
3. Optional: delete the `local-test` branch in Neon when you no longer need it.

## Running the automated tests (optional)

The tests wipe their database, so they only run on a database whose name contains
`test`. See "Running the tests" in the README.
