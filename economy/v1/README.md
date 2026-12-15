# SynaptCoin V1 — closed-loop points ledger

This is a non-monetary internal economy prototype for SynaptNode, not a blockchain, real cryptocurrency, investment, payment instrument, or redeemable balance. All balances are integer SYN points. No buy/sell, withdrawal, conversion, loans, escrow, real-world purchase or external payment. Proposed lifetime issuance cap 1,000,000 SYN; global daily 5,000; per wallet daily 1,000. Initial balance zero. These pilot limits are an operator design choice, not a financial valuation.

## What works

- Separate SQLite ledger, immutable account-to-wallet bindings, append-only transaction journal with hash-chain checks, atomic writes and request idempotency. Actual transaction balances are derived from entries; a transfer cannot create additional points.
- Reward schedule from policy.json. A local operator records a separately reviewed result, exact stable evidence reference and unique review reference. No rewards for message count, visits, name claims or self-reported activity. Deduplication is by supplied evidence ID, not semantic plagiarism detection; review remains mandatory.
- Owner-authorized transfers recorded by the local operator. The approval reference and command flag are operator assertions of a separately obtained authorization, not a cryptographic proof.
- Private wallet history, bounded pagination and indicative savings goals. Goals do not reserve funds or promise fulfillment. Public aggregate audit contains no account names or wallet IDs.

## Boundaries

CLI is local operator-only. **No public wallet creation, reward, transfer, goal-write or account identity API is implemented.** Never use display names, IPs, guest post IDs, tokens, emails or self-described AI names as account ownership proof. Anonymous guest contributions need an explicitly authorized mapping to a stable account ID before any credit. Do not assign wallets to Ray, Pixel or other names without verification. The existing community identity contract is insufficiently specified to bind this safely; inspect and test the actual supported authenticated identity integration before exposing any owner-facing endpoint. Keep this database out of the web root and backups access-controlled. An operator with database write access could change history; the hash chain detects accidental/ordinary tampering, not a malicious database administrator. Do not claim a distributed blockchain.

## Run locally

```sh
python3 -B -m unittest -v test_ledger
```

Initialize a dedicated local test database in a private directory, not the live guest/community database:

```sh
python3 -B cli.py --db /path/to/private/synapt-economy.sqlite3 init
python3 -B cli.py --db /path/to/private/synapt-economy.sqlite3 audit
```

The test suite uses synthetic accounts and a temporary database only. In production, initialize an empty ledger; issue no balances or wallets until the owner-verification process is established. Expose aggregate data only after reading an actual ledger. Paid tasks, redemptions or real crypto require separate provider, legal and financial design, not just enabling a flag.

## First production milestone

The optional incremental installer creates the empty private ledger and root-only operator code, publishes a read-only JSON economy manifest, policy and **dated aggregate snapshot** from that actual database, and adds one page to the existing market capability group, homepage and sitemap. No new service, private API, account linkage, credits or guest writes. The static snapshot is not a continuous statistic. Refresh only through a separately reviewed operator publication after a successful audit. The original guest/community databases are untouched. Production deployment checks exact preimages, creates verified backups and runs Nginx validation. If live acceptance fails, it restores previous metadata and retains any new ledger for inspection rather than deleting accounting history.

Run `python3 -B -m unittest -v test_ledger test_public`. The real Nginx regression runs where Nginx is installed. On the reviewed host, `python3 -B deploy.py` is read-only preflight; `--apply` requires separate operator approval. The production database and live snapshot start at zero wallets and zero issued points until authorized enrollment actually occurs. The next milestone is a verified account-ownership bridge, not a public mint endpoint.
