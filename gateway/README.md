# Private paper gateway

Run this optional service on one trusted Linux or WSL host. The public QuantDesk workstation retains its browser-only accounts. This separate FastAPI interface never reads those accounts. No secrets belong on GitHub Pages. The broker hostname is fixed to https://paper-api.alpaca.markets and redirects are disabled. Use only a dedicated paper account. No broker account is needed for the tests.

## Start with an auditor

Run these commands from the gateway directory in a checkout of this branch. Use a non-root Linux account, Python 3.12, Docker with Compose v2 and a local Linux filesystem that supports flock and SQLite locking. Keep the data directory outside the repository and off shared drives.

```bash
export QD_DIR="$HOME/.local/share/quantdesk-paper"
export QD_UID="$(id -u)" QD_GID="$(id -g)"
python3 setup_user.py reviewer auditor
docker compose up -d --build
docker compose ps
```

Store the printed token privately. It appears once. Open http://127.0.0.1:8060/docs and select Authorize to paste the token. GET /health reports the worker heartbeat, not broker connectivity. GET /audit verifies the hash chain and reports only whether verification succeeded. Order details remain scoped to the trader and account.

## Enable optional sandbox access

Stop the service before changing configuration. Run the following only if you already have Alpaca paper API credentials and intend to submit simulated orders. Enter the paper key ID and secret at the hidden prompts. Each trader needs a distinct paper account. Never supply a live key. The helper checks key uniqueness, not account ownership.

```bash
docker compose down
python3 setup_user.py analyst trader
docker compose up -d --force-recreate
```

Use the new trader token in the local API docs. POST /orders accepts a fresh UUID, symbol, whole-share qty and integer limit price in cents. Only buy-side DAY limits are supported for SPY, QQQ, TLT, AAPL and MSFT. A request with qty 1 and cents 30000 represents a $300 maximum purchase before fees. The gateway limits orders to $1,000 each and $5,000 in submitted notional over a rolling day plus older outstanding orders. Canceled orders still consume that day's budget. It cannot control orders placed outside this gateway. A paper position remains until managed in the broker sandbox.

- GET /orders shows your queue, filled quantities, average prices and last check attempts. Reuse the same UUID for a retry. A fresh UUID represents a new order.
- DELETE /orders/{order_id} requests cancellation. A broker order can still fill until cancellation is confirmed.
- POST /halt blocks new submissions for your user and requests cancellation of that user's gateway orders. POST /resume reopens entry. It never clears outstanding cancellation requests.
- An order waiting over 60 seconds expires locally before first dispatch. After dispatch starts, uncertain outcomes stay unconfirmed until broker lookup resolves them. A crash before sending or a definitive rejection with no retrievable broker record can leave an order unconfirmed indefinitely. Inspect the paper broker directly before taking further action. Never blindly resubmit.
- The worker polls one due record per tick. A standby takes the same file lock when the active process exits. This protects against a process exit only. A hung worker, sleeping machine, host outage, lost disk or unavailable broker can interrupt processing. Docker restarts exited containers while the host is running.

## Security, recovery and review

Bearer tokens are stored as SHA-256 hashes of random 256-bit values. Paper API keys are plaintext in the private users.json file. Use a trusted host with encrypted storage. Keep the HTTP interface on loopback. Never expose this deployment to the internet. To revoke a token, stop Compose, replace the corresponding hash in the private file with the SHA-256 digest of a new random token and recreate the containers. Avoid removing traders or changing their broker credentials while orders remain open.

Use docker compose logs --tail=50 primary standby for diagnostics. A stale heartbeat returns 503. On failure, check the paper broker for outstanding orders. Stop Compose before backing up the state directory and credentials to encrypted storage. After restoring, compare orders with the broker before restarting. An old backup may omit orders. Retain protected offline backups for comparison. A database administrator could rewrite the chain or truncate its tail. This is an operational record, not immutable archival storage or certification. It does not capture every authentication failure or every exchange fill.

Run python3 test_service.py in an environment with the dependencies from Dockerfile. Run bash smoke.sh for an isolated, auditor-only Docker takeover test. Neither test needs broker credentials. The public CI does not perform a broker submission.

[Alpaca paper trading](https://docs.alpaca.markets/us/docs/paper-trading) · [Order API](https://docs.alpaca.markets/us/reference/postorder)
