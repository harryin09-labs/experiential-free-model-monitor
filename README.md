# Experiential Labs Free Model Monitor

**HSL | Promotional model intelligence | Preview**

Monitors listed promotions in the public Experiential Labs model catalog, not the aggregated third-party free directory. Free badges and discounts are reported separately. Public promotions do not guarantee account eligibility or unrestricted free inference. No inference calls are made.

## Setup
Create repository secrets `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. Enable Actions write permissions if required. Run the workflow manually. Daily primary 09:05 IST, backup 09:35 IST. GitHub may delay scheduling. Successful delivery receipts suppress repeat daily notifications; a crash or failed git push after delivery can cause duplicates.

## Data
New promotion snapshots and receipts are isolated under `data/promotions/`. The legacy aggregated snapshot is preserved for audit, not used for promotional comparisons.

## Verification
`python -m unittest discover -s tests -v`

`python scripts/monitor.py --dry-run`

## Limitations
Full-catalog promotion schema and new Telegram report require live acceptance testing. Unknown schemas fail closed. Tests use synthetic fixtures. Full weekly aggregation is not implemented. No secrets belong in the repository.
