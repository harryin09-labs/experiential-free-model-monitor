# Experiential Labs Free Model Monitor

**HSL | AI catalog intelligence | Preview**

Keyless GET-only monitor for the [official free directory](https://docs.experientiallabs.ai/reference/list-catalog-models). External serving routes are excluded. Public advertised availability does not establish account eligibility or guaranteed zero-cost inference. No inference is performed.

## Setup
Create repository secrets `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. Enable Actions write permissions. Run the workflow manually. Daily primary 09:05 IST, backup 09:35 IST. GitHub may delay scheduling. Successful delivery receipts suppress repeat daily notifications; a crash or failed git push after delivery can cause duplicates. Sunday reports are daily checkpoints, not seven-day aggregates.

## Verify
`python -m unittest discover -s tests -v`

`python scripts/monitor.py --dry-run`

## Limitations
Live API response schema has not been verified. Parser supports documented serving labels and provisional list shapes; it fails closed on unexpected schemas. Tests use synthetic fixtures. No account-level eligibility checks, full promotion classification, CSV export or weekly aggregation yet. Telegram and GitHub deployment remain unverified. No secrets belong in the repository.
