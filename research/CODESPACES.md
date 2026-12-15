# QuantDesk in GitHub Codespaces

Run the backend in a browser with no Windows or WSL installation. This workspace is for your own research. It stops serving requests when the Codespace stops.

## Open the correct branch

1. Sign in to GitHub and check [Codespaces usage and budgets](https://github.com/settings/billing). Check both compute and storage allowances. If you have paid usage enabled, set a spending limit that blocks overages before creating a workspace. Stop if GitHub asks you to pay.
2. Open [the research branch](https://github.com/1360847629/QuantDesk_CPP23/tree/research/quantdesk-lab). Check that the branch selector says **research/quantdesk-lab**.
3. Select **Code → Codespaces → … → New with options**. Choose this branch, the QuantDesk dev container and the smallest available two-core machine. Review the settings and select **Create codespace**. If you already have one for this branch, reopen it at [Your codespaces](https://github.com/codespaces).
4. Wait for the container to build. If the browser blocks the new tab, open the bottom **Ports** panel. Find **8010**, confirm visibility is **Private**, and click its globe icon. If missing, choose **Forward a Port** and enter **8010**. Keep the generated HTTPS address private.
5. In Bonds, leave coupon and yield at 5 and years at 10. Calculate should return a price near 100. Select **Backtest terminal** to run the synthetic demo. The **Analytics lab** link returns to the lab.

Use the forwarded address in your browser. Paths on that same host include `/terminal/`, `/docs` and `/api/health`. Your PC's localhost is a different machine. Leave gRPC on container loopback at port 50051. There is no public deployment or broker access.

## Start, verify and recover

Creation runs `bash start.sh --build-only` to install the Python environment, compile C++ and generate gRPC bindings. Each start runs `bash .devcontainer/launch.sh`. It starts the server in the background if needed and checks both dashboards, two synthetic backtests and bond pricing through REST and gRPC. The checks do not need live quotes.

From the repository root in the Codespaces terminal, run these commands to diagnose a blank tab or failed startup.

```bash
git branch --show-current
tail -50 ~/quantdesk.log
curl -fsS http://127.0.0.1:8010/api/health
research/.venv/bin/python .devcontainer/smoke.py
```

- If health returns 200 and the checks pass, reopen the private forwarded address from **Ports**. A browser sign-in prompt requires the GitHub account that owns the workspace.
- If the server stopped, run `bash .devcontainer/launch.sh`. If creation failed, check the creation log and run `bash start.sh --build-only` before retrying.
- If an existing Codespace predates this configuration or native dependencies changed, save your changes and run **Codespaces: Rebuild Container** from the command palette. Keep work under the repository folder. A rebuild can discard files elsewhere.
- If only Treasury or BTC fails, try Bonds. Public feed availability is independent of startup checks.

## Finish a session

Save work and choose **Stop codespace** in the command palette or from [Your codespaces](https://github.com/codespaces). Closing the tab can leave compute running. Stopped workspaces still use storage. After saving any changes outside the workspace, delete unused Codespaces to release storage.

[GitHub billing guide](https://docs.github.com/en/codespaces/troubleshooting/troubleshooting-included-usage) · [Ports and visibility](https://docs.github.com/en/codespaces/developing-in-a-codespace/forwarding-ports-in-your-codespace) · [Models and API](README.md)
