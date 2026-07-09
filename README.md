# WSF Ferry Availability Watch

This is a GitHub Actions monitor for a Washington State Ferries vehicle reservation opening.

Configured trip:

- Route: Port Townsend -> Coupeville
- Date: 2026-07-19
- Vehicle: under 22 ft, up to 7 ft 2 in
- Target sailings: 11:45 AM, 12:30 PM, 1:15 PM, 2:00 PM
- Alert email: megandmueller@gmail.com

## What it does

Every 5 minutes, GitHub Actions runs `ferry_watch.py`. If one of the target sailings appears available, it sends an email alert.

It does **not** auto-book, hold, or bypass the WSDOT reservation system.

## One-time setup

1. Create a new private GitHub repository.
2. Upload these files to the repository.
3. In GitHub, go to **Settings -> Secrets and variables -> Actions -> New repository secret**.
4. Add these secrets:

| Secret | Value |
|---|---|
| `WSF_CHECK_URL` | The WSF reservation result/search URL or JSON endpoint to check. Start with the reservation page after manually searching your trip. |
| `SMTP_HOST` | For Gmail, use `smtp.gmail.com`. |
| `SMTP_PORT` | For Gmail, use `587`. |
| `SMTP_USER` | The email account sending the alert. |
| `SMTP_PASSWORD` | The SMTP/app password for that sending account. |
| `FROM_EMAIL` | Optional. Usually same as `SMTP_USER`. |

## Gmail notes

For Gmail, use an App Password rather than your normal password. In your Google Account, enable 2-Step Verification, then create an App Password for Mail.

## Test it

Go to **Actions -> Ferry availability watch -> Run workflow**.

If the workflow runs successfully and no availability is found, you will see `No matching availability found.` in the logs.

## Important limitation

The WSF reservation website uses a JavaScript and waiting-room flow. This package avoids bypassing that system. The best `WSF_CHECK_URL` is a URL or endpoint that returns the reservation results you see after doing the search manually. If WSDOT changes the page wording or structure, the parser may need a quick update.
