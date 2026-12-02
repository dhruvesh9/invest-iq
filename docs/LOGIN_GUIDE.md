# Invest IQ demo logins

Open `/login` on your deployment, or `http://127.0.0.1:8000/login` locally.
These are fictional demo accounts, created automatically when the app starts.

## Investor accounts

The initial password for every investor below is **`demo@123`**.

| Name | Email | Example scenario |
| --- | --- | --- |
| Jayesh Patel | `jayesh.patel@example.com` | Multiple SIPs in one fund |
| Abhinav Singh | `abhinav.singh@example.com` | Similar fund descriptions; a failed instalment |
| Lovely Kaur | `lovely.kaur@example.com` | Paused SIP |
| Pathika Rao | `pathika.rao@example.com` | Upcoming debit |
| Sachin Yadav | `sachin.yadav@example.com` | Missing payment history |
| Shrija Reddy | `shrija.reddy@example.com` | Cancelled SIP with an existing holding |
| Aarav Joshi | `aarav.joshi@example.com` | First SIP and one holding |
| Meera Nair | `meera.nair@example.com` | Smaller SIP amounts and a missed instalment |
| Rohan Kapoor | `rohan.kapoor@example.com` | Debt fund; fund-specific news may be empty |
| Ananya Bose | `ananya.bose@example.com` | No holdings or SIPs |

Earlier `demo1@example.com` through `demo10@example.com` addresses remain usable
as login aliases. The app displays the named addresses above. Public mentors
should use `/demo`, which creates a separate password-free workspace.

These are shared demo credentials. A password changed in the app replaces the
initial password for that account. Restarting the app does not reset it.

## Administrator

- Email: `admin@example.com`
- Password: the value of `ADMIN_DEMO_PASSWORD` in the deployed environment.
- Local value: `mvp/.env`.
- Vercel value: Project Settings → Environment Variables → Production.
- A private local Markdown copy is saved at `mvp/.local/LOGIN_CREDENTIALS.md`.

The admin password is environment-managed. Set it before starting the app; there
is no built-in default. After changing it in Vercel, redeploy to apply the new
value. The private admin password and API/database keys are excluded from Git.

After admin login, open `/admin`. It links to saved profiles, chat review and
cleanup, user AI limits and locks, persisted news, and evaluation results.

## Local sign-in

For plain HTTP on localhost, use `COOKIE_SECURE=false` in `mvp/.env` and restart
the app. On the HTTPS Vercel deployment, keep `COOKIE_SECURE=true`.
