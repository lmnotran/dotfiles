# OpenChamber service

[OpenChamber](https://github.com/openchamber/openchamber) is the web UI for OpenCode.
Each machine runs it as the systemd user service `openchamber.service`, which OpenChamber writes itself with `openchamber startup enable`.
Systemd starts it at boot and restarts it when it exits.

## Set up a machine

Install OpenChamber. It brings its own OpenCode server.

```sh
bun add -g @openchamber/web
```

Then start the service. Run these over SSH, not in an OpenChamber terminal, since `startup enable` restarts OpenChamber and closes its terminals:

```sh
OPENCHAMBER_UI_PASSWORD='<password>' openchamber startup enable --no-env-snapshot --port 3000
sudo loginctl enable-linger "$USER"
openchamber startup status
```

Without `--no-env-snapshot`, `startup enable` saves your shell's variables in `~/.config/openchamber/startup.env`, and every agent session inherits them.
On bao, that saved a Claude Code session's variables and an ssh-agent socket that a reboot deletes.
Agent sessions don't need the snapshot to get your `PATH`. OpenChamber reads it from your login shell when it starts OpenCode.

- `OPENCHAMBER_UI_PASSWORD` protects the web UI. `oc-pin` logs in with it.
- Lingering keeps the service running when you aren't logged in, and starts it at boot.
- bao uses `--port 3100`, since another service already has 3000 there.

Also, set `"shell": "/bin/bash"` in `~/.config/opencode/opencode.json`. See [Why the bash tool uses bash](#why-the-bash-tool-uses-bash).

## Control it

| Command | What it does |
|---|---|
| `openchamber startup status` | Shows whether the unit is installed and running, and whether lingering is on |
| `systemctl --user restart openchamber.service` | Restarts it. Ends running agent sessions and OpenChamber terminals |
| `journalctl --user -u openchamber.service -f` | Follows its logs |
| `openchamber update` | Installs the newest version and restarts the service. Ends running sessions |
| `openchamber startup disable` | Stops it and removes the unit |

`openchamber startup enable` restarts the service too, so it also ends running sessions.

## Open it from your phone

The service only listens on `127.0.0.1`. To reach it from other devices on your tailnet, publish it with `tailscale serve`:

```sh
tailscale serve --bg --https=8443 http://127.0.0.1:3000
```

Tailscale saves this setting, so it outlives OpenChamber restarts. The address is `https://<machine>.<tailnet>.ts.net:8443`.
If Tailscale says "Access denied", run `sudo tailscale set --operator=$USER` once.

`openchamber tunnel` can do this too, but it keeps the phone's sign-in in memory.
Every OpenChamber restart signs the phone out until you make a new connect link.

## Listen only on the Tailscale address

allston-st doesn't listen on `127.0.0.1` at all. Instead it listens only on its Tailscale IPv4 address, so only tailnet devices can reach port 3000. Set that up over SSH with:

```sh
./script/openchamber-tailscale
```

It asks for the UI password unless `OPENCHAMBER_UI_PASSWORD` is set, and asks before restarting a running service. Then it runs:

```sh
openchamber startup enable --no-env-snapshot --port 3000 --host <tailscale-ip>
tailscale serve --bg --https=443 http://<tailscale-ip>:3000
```

It checks that port 3000 is bound only to the Tailscale address, and stops the service if it isn't.
Serve has to point at the Tailscale address too. A `127.0.0.1:3000` backend gets a 502, since nothing listens there.
If Serve already points there, the script leaves it alone. Changing Serve needs root unless you ran `sudo tailscale set --operator=$USER`. In a terminal, the script falls back to `sudo`. Otherwise it prints the command to run.
Re-run the script if the Tailscale address changes.

## Memory cap on bao

bao has 4 GB, and OpenChamber was its biggest memory user. chezmoi gives it a drop-in there, `~/.config/systemd/user/openchamber.service.d/memory.conf`, with `MemoryHigh=1200M` and `MemoryMax=2G`.
Agent commands run in the same cgroup, so a test run or browser counts too.
After `chezmoi apply`, run `systemctl --user daemon-reload`. That sets the cap on the running service without restarting it.
`systemctl --user show openchamber.service -p MemoryCurrent -p MemoryHigh -p MemoryMax` shows where it stands.
An OOM kill shows in `journalctl --user -u openchamber.service -g oom`. To undo the cap, delete the file and run `systemctl --user daemon-reload`.

## Gotchas

- The unit points at node's real path, which for Homebrew includes the version. After a node upgrade, run `startup enable` again. Otherwise the service won't start once Homebrew removes the old version.
- `openchamber stop` only stops it for 5 seconds before systemd starts it again. Use `systemctl --user stop openchamber.service`.
- If `git push` or `gh` fails after a reboot, log in to the desktop to unlock the keyring. Then restart the service.

## Why the bash tool uses bash

OpenCode's bash tool runs `$SHELL`, which is zsh here. Agents often write bash
commands that behave differently in zsh:

| Bash command | What zsh does |
|--------------|---------------|
| `git show "$SHA:path"` | Treats `:` as a variable modifier. |
| A glob with no matches | Aborts the command. |
| A loop variable named `path` | Overwrites `PATH`. |

The `shell` key in `opencode.json` switches only the bash tool. Leave `SHELL` as zsh, because OpenChamber reads your login environment by running `$SHELL -lic`. OpenChamber's terminal tabs still default to zsh.

## Move off the old service

Until December 2026, this repo installed its own `openchamber.service`, a `chamberctl` script, and `~/.config/openchamber/service.env` for the UI password.
chezmoi no longer manages them, so they stay on machines that have them, like allston-st.

To switch one, run these over SSH, not in an OpenChamber terminal:

```sh
set -a; . ~/.config/openchamber/service.env; set +a
openchamber startup enable --no-env-snapshot --port 3000
rm ~/.local/bin/chamberctl ~/.config/openchamber/service.env
openchamber startup status
```

The first line loads the UI password. `startup enable` writes over the old unit, which has the same name, and restarts OpenChamber. That ends running agent sessions.
