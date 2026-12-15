# Run QuantDesk on Windows with WSL 2

Use **Windows PowerShell** for WSL management, **Ubuntu** for the build and **Edge or Chrome on Windows** for the dashboard. Every command block below names its shell. If you already built the project, jump to [daily startup](#daily-startup).

This guide targets Windows 11 and Ubuntu 24.04 LTS. The WSL installation command also supports Windows 10 version 2004, build 19041 or later. GitHub Actions tests the Linux build on Ubuntu. Windows networking and WSL installation need a local check.

## 1. Install or check Ubuntu

**PowerShell** — press the Windows key, search for PowerShell and select **Run as administrator**. If you already have WSL, check installed distributions first.

```powershell
wsl --list --verbose
```

If Ubuntu 24.04 shows VERSION 2, skip installation. A Stopped state is normal. On a fresh machine run the following in **administrator PowerShell**, then restart Windows if prompted.

```powershell
wsl --install -d Ubuntu-24.04
```

**PowerShell** — after restarting, open a regular window and run these commands. Use the exact distribution name shown on your PC if it differs.

```powershell
wsl --update
wsl --list --verbose
wsl -d Ubuntu-24.04
```

On first launch, choose a Linux username and password. The password stays invisible while typing. Press Enter to submit it. You'll use this password for sudo. A prompt like `name@computer:~$` means you're in Ubuntu. A prompt beginning with `PS C:` means you're in PowerShell.

If VERSION shows 1, back up your Linux work first. Close Ubuntu and run `wsl --set-version Ubuntu-24.04 2` in PowerShell. Wait for conversion to finish and reopen Ubuntu.

## 2. Install Linux build tools

**Ubuntu** — run these commands once. Python and Git installed in Windows are separate from these Linux packages.

```bash
cd ~
cat /etc/os-release
sudo apt update
sudo apt install -y build-essential libboost-dev nlohmann-json3-dev libssl-dev python3-dev python3-venv git curl ca-certificates
python3 --version
g++ --version
```

Look for Ubuntu 24.04, Python 3.11 or newer and GCC 13 or newer. Start in the Linux home directory so builds use Linux permissions and native file paths.

## 3. Get the backend branch

**Ubuntu** — for a fresh checkout, run the block below. The backend currently lives on the draft PR branch. The default branch may lack the launcher.

```bash
cd ~
git clone -c core.autocrlf=input --branch research/quantdesk-lab https://github.com/1360847629/QuantDesk_CPP23.git
cd ~/QuantDesk_CPP23
git branch --show-current
ls start.sh research/build.sh data/crypto.csv
```

Already cloned in Ubuntu? Skip the clone. In the existing repository run `git status --short`. If it prints changes, save your work before switching branches. For a clean checkout use these **Ubuntu** commands.

```bash
git fetch origin
git switch research/quantdesk-lab
git pull --ff-only
```

If you used a different folder, substitute it for `~/QuantDesk_CPP23` throughout. Keep any existing Windows checkout separate. To view the Linux folder in Windows Explorer, run `explorer.exe .` from Ubuntu.

## 4. Build and start

**Ubuntu** — from the repository root, run as your regular Linux user.

```bash
cd ~/QuantDesk_CPP23
bash start.sh
```

The first run needs internet access. It creates `research/.venv`, builds the C++ CLI, generates missing stock demo data, installs dependencies, compiles the pybind11 module and benchmark, generates gRPC code and starts the services. Wait for Uvicorn to report that it is running. Leave this window open.

| Open in your Windows browser | Expected result |
| --- | --- |
| [Backtest terminal](http://127.0.0.1:8010/terminal/) | A synthetic backtest runs automatically. Look for Analysis complete. |
| [Analytics lab](http://127.0.0.1:8010/) | Choose Bonds and enter 5, 5 and 10. Calculate should return a price near 100. |
| [API documentation](http://127.0.0.1:8010/docs) | Interactive FastAPI routes |
| [Health](http://127.0.0.1:8010/api/health) | HTTP 200 with analytics set to qd and backtest_ready set to true |

Use **Analytics lab** and **Backtest terminal** to switch views. Port 50051 serves gRPC clients only. Both services bind to loopback. No broker credentials, port forwarding or public deployment are needed.

## 5. Verify both sides of the connection

**Windows PowerShell** — open a second tab without closing Ubuntu. Check that Windows can reach the backend.

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8010/api/health
```

**Ubuntu** — in a second Ubuntu tab, check the Linux service and run a native calculation independently of the browser.

```bash
curl -fsS http://127.0.0.1:8010/api/health
curl -fsS http://127.0.0.1:8010/calculate \
  -H 'Content-Type: application/json' \
  -d '{"mode":"Bonds","values":["5","5","10"]}' | python3 -m json.tool
```

Look for Price near 100 and Modified duration near 7.79458. Health checks the engine and demo files. The bond request also exercises the Python/C++ binding. Neither check depends on live market data.

## Daily startup

Open Ubuntu from Start. For a previously built checkout with unchanged dependencies, run in **Ubuntu**.

```bash
cd ~/QuantDesk_CPP23
research/.venv/bin/python research/app.py
```

Open [the terminal](http://127.0.0.1:8010/terminal/). Press **Ctrl+C** in the server window to stop both services. After pulling changes to dependencies, C++, Python version or gRPC definitions, run `bash start.sh` again. This rebuilds the extension. The quick command skips installation and compilation.

## Troubleshooting

### WSL or Ubuntu will not start

- **Unknown distribution** — use `wsl --list --online` in PowerShell for installable names and `wsl -l -v` for installed names.
- **Installation stuck at 0.0%** — retry in administrator PowerShell with `wsl --install --web-download -d Ubuntu-24.04`.
- **0x80370102** — check Task Manager → Performance → CPU → Virtualization. Check that Virtual Machine Platform is enabled in Windows Features. Follow Microsoft's [WSL troubleshooting guide](https://learn.microsoft.com/en-us/windows/wsl/troubleshooting) for firmware requirements. On managed devices ask IT before changing firmware or Windows features.
- **sudo or apt is unrecognized** — enter Ubuntu with `wsl -d Ubuntu-24.04` from PowerShell, then retry the Linux command.

### The build stops

| Symptom | What to do in Ubuntu |
| --- | --- |
| No such file or directory for start.sh | Run `pwd`, `git branch --show-current` and `ls`. Go to the repository root on the branch in step 3. |
| Errors containing ^M,  or invalid shell options | Check `file start.sh research/build.sh`. For CRLF endings, run `sed -i 's/\r$//' start.sh research/build.sh` in the Linux checkout. |
| Missing make, Python.h, ensurepip or C++23 support | Repeat step 2 and verify the compiler and Python versions. |
| Externally managed environment or missing pybind11 | Use `bash start.sh` from the root. Avoid installing packages with sudo pip. |
| Missing qd or lab_pb2_grpc | Stop the server. Rebuild with `bash start.sh` and inspect the first failed command. Use the virtual environment interpreter for quick restarts. |
| Permission denied under /mnt/c | Use a fresh Linux home checkout as in step 3. Keep your original files. |

If Python changed or the virtual environment was copied from another machine, stop the server and open a fresh **Ubuntu** tab. From the repository root, preserve the old environment before rebuilding.

```bash
cd ~/QuantDesk_CPP23
mv research/.venv "$HOME/quantdesk-venv.backup-$(date +%s)"
bash start.sh
```

### Browser says connection refused

1. Confirm the Ubuntu window is still running. Use HTTP on port 8010. The standalone server uses a different port.
2. Run the two checks in step 5. If Linux fails too, inspect the server log. For an address-in-use error, run `ss -ltnp | grep -E ':(8010|50051) '` in Ubuntu. Stop your previous QuantDesk instance with Ctrl+C. Leave unrelated processes alone.
3. If Ubuntu succeeds but Windows fails, try [localhost](http://localhost:8010/terminal/) and run `Test-NetConnection localhost -Port 8010` in PowerShell. Check VPN or proxy rules with your administrator. Keep the service on loopback.
4. If necessary, save all work in every WSL distribution first. PowerShell command `wsl --shutdown` stops **all** WSL distributions and processes. Reopen Ubuntu and follow daily startup.

### The page opens but results fail

- **HTTP 503 on health** — check `ls -l build/engine data/demo.csv data/crypto.csv` from the root. Run the launcher again. The crypto CSV comes from Git. If absent, check the branch and working tree before restoring it.
- **HTTP 422** — check input count, units and mode against the sample in step 5. The dashboard takes percentages, so enter 5 for five percent.
- **HTTP 429** — wait for the current backtests to finish. Two jobs may run concurrently.
- **Treasury or BTC unavailable** — try the Bonds example first. If it works, check internet access and the feed timestamp. These two desks use external public services. A stale quote is not a live observation.

For help, share the failing step, first error, Windows build from winver, output of `wsl -l -v` and the short commit from `git rev-parse --short HEAD`. Remove personal paths, credentials and uploaded data.

## References

[Microsoft WSL installation](https://learn.microsoft.com/en-us/windows/wsl/install) · [WSL commands](https://learn.microsoft.com/en-us/windows/wsl/basic-commands) · [Windows and Linux networking](https://learn.microsoft.com/en-us/windows/wsl/networking) · [QuantDesk models and API](README.md)
\r' or invalid shell options | Check `file start.sh research/build.sh`. For CRLF endings, run `sed -i 's/\r$//' start.sh research/build.sh` in the Linux checkout. |
| Missing make, Python.h, ensurepip or C++23 support | Repeat step 2 and verify the compiler and Python versions. |
| Externally managed environment or missing pybind11 | Use `bash start.sh` from the root. Avoid installing packages with sudo pip. |
| Missing qd or lab_pb2_grpc | Stop the server. Rebuild with `bash start.sh` and inspect the first failed command. Use the virtual environment interpreter for quick restarts. |
| Permission denied under /mnt/c | Use a fresh Linux home checkout as in step 3. Keep your original files. |

If Python changed or the virtual environment was copied from another machine, stop the server and open a fresh **Ubuntu** tab. From the repository root, preserve the old environment before rebuilding.

```bash
cd ~/QuantDesk_CPP23
mv research/.venv "$HOME/quantdesk-venv.backup-$(date +%s)"
bash start.sh
```

### Browser says connection refused

1. Confirm the Ubuntu window is still running. Use HTTP on port 8010. The standalone server uses a different port.
2. Run the two checks in step 5. If Linux fails too, inspect the server log. For an address-in-use error, run `ss -ltnp | grep -E ':(8010|50051) '` in Ubuntu. Stop your previous QuantDesk instance with Ctrl+C. Leave unrelated processes alone.
3. If Ubuntu succeeds but Windows fails, try [localhost](http://localhost:8010/terminal/) and run `Test-NetConnection localhost -Port 8010` in PowerShell. Check VPN or proxy rules with your administrator. Keep the service on loopback.
4. If necessary, save all work in every WSL distribution first. PowerShell command `wsl --shutdown` stops **all** WSL distributions and processes. Reopen Ubuntu and follow daily startup.

### The page opens but results fail

- **HTTP 503 on health** — check `ls -l build/engine data/demo.csv data/crypto.csv` from the root. Run the launcher again. The crypto CSV comes from Git. If absent, check the branch and working tree before restoring it.
- **HTTP 422** — check input count, units and mode against the sample in step 5. The dashboard takes percentages, so enter 5 for five percent.
- **HTTP 429** — wait for the current backtests to finish. Two jobs may run concurrently.
- **Treasury or BTC unavailable** — try the Bonds example first. If it works, check internet access and the feed timestamp. These two desks use external public services. A stale quote is not a live observation.

For help, share the failing step, first error, Windows build from winver, output of `wsl -l -v` and the short commit from `git rev-parse --short HEAD`. Remove personal paths, credentials and uploaded data.

## References

[Microsoft WSL installation](https://learn.microsoft.com/en-us/windows/wsl/install) · [WSL commands](https://learn.microsoft.com/en-us/windows/wsl/basic-commands) · [Windows and Linux networking](https://learn.microsoft.com/en-us/windows/wsl/networking) · [QuantDesk models and API](README.md)
