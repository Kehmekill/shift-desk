# Floor Call

Rota, hours and end-of-night report app for venue managers.

Open it: https://asamercier.github.io/shift-desk/ (moving to https://floorcall.ie once the domain is live)

## Where your data is kept

- **Not signed in:** everything you type is saved only in your own browser, on your own device. No venue data is sent to us. (Browser storage is not encrypted, so use a password-protected device.)
- **Signed in to team sync (Settings → Team sign-in):** the manager's copy of the venue (rota, team details, time off and sick days, clock-ins, stock, reports, any pay rates you enter) is also stored in Floor Call's database on Supabase, in the EU (Ireland) region, so other managers can see it. Staff with a login only get the rotas you publish (first names, roles and shift times) and their own requests.
- Signing out offers to remove the venue's data from the device as well.

Read the [privacy notice](privacy.html), [terms](terms.html) and [data processing agreement](dpa.html) (drafts, not yet reviewed by a solicitor).

## Database

`supabase/schema.sql` sets up a fresh Supabase project. Changes for an existing project are in `supabase/migrations/` (run them in the SQL editor, oldest first).
