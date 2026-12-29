# NetWatch

A WiFi network dashboard written entirely in Python and Streamlit.

## 1. What it can and cannot do

| Feature | Works with | Notes |
|---|---|---|
| Internet/router status, latency, packet loss | Any router | Measured from this computer |
| Upload/download traffic charts | Any router | **This computer only**, not the whole router |
| Device discovery | Any router | Only devices visible from this computer |
| Speed test | Any internet connection | Only when you press the button |
| Change WiFi name/password, enable/disable | **MikroTik RouterOS v7 only** | |
| Block/unblock devices | **MikroTik RouterOS v7 only** | Blocks internet access through the router |

TP-Link, Huawei, Tenda, OpenWrt and other routers have **no** control features yet.
NetWatch says so instead of pretending.

**Testing status:** NetWatch was developed and tested on Linux. The MikroTik code was
tested against a simulated router written from MikroTik's documented behaviour, not real
hardware. The Windows commands and the live Cloudflare speed test have not been run yet.

## 2. Project structure

```
NetWatch/
  app.py                  Start here: theme, database, login, navigation
  config.py               Constants and default settings
  database.py             All SQLite code
  auth.py                 Accounts, password hashing, sessions
  reset_admin.py          Use if you forget the password
  requirements.txt        Python packages
  run_netwatch.bat        Double-click starter for Windows
  .streamlit/config.toml  Dark theme; only allows access from this computer
  assets/logo.png
  modules/
    network_monitor.py    Ping, router check, traffic, background collector
    device_scanner.py     Ping sweep and ARP table
    router_manager.py     Router adapters (MikroTik)
    speed_test.py         Download/upload test
  views/                  One file per page
  ui/                     CSS, cards and charts
  data/netwatch.db        Created automatically on first launch
```

The page folder is called `views/` (not `pages/`) so Streamlit does not build its own
menu and show pages before you sign in.

### How the files connect

1. `app.py` creates the database, asks `auth.py` for a login, then starts one background
   **collector** (`network_monitor.py`).
2. The collector saves a measurement every 5 seconds through `database.py`.
3. The pages in `views/` read from `database.py` and draw with `ui/`.
4. Scan buttons call `device_scanner.py`; the speed test page calls `speed_test.py`;
   the WiFi and Security pages call `router_manager.py`.

Monitoring only happens while `streamlit run` is running.

## 3. Windows setup

1. Install **Python 3.10 or newer** from https://www.python.org/downloads/ and tick
   **"Add python.exe to PATH"**.
2. Unzip the download, for example to `C:\NetWatch`. All files are already in the right
   places; you do not need to copy code anywhere.
3. Either double-click **`run_netwatch.bat`**, or open the folder, type `cmd` in the
   address bar and run:

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

4. Your browser opens at http://localhost:8501. Stop NetWatch with `Ctrl+C`.

No administrator rights, Npcap or Scapy are needed.

## 4. First admin account

There is **no default password**. On first launch NetWatch shows "Create your
administrator account". Choose a username and a password of 8 or more characters.
Passwords are stored only as salted `scrypt` hashes. Five wrong attempts lock the account
for 5 minutes. Refreshing the browser tab signs you out.

Forgot it? Stop NetWatch and run `python reset_admin.py`.

## 5. Connecting a MikroTik router

1. In WinBox or the terminal, enable the HTTPS service (`www-ssl`). It needs a certificate;
   see MikroTik's REST API manual: https://manual.mikrotik.com/docs/developer-guides/rest-api
2. Create a user for NetWatch in a group with the `read, write, api, rest-api` policies.
3. Export a configuration backup before your first change.
4. In NetWatch open **WiFi**, choose MikroTik, and enter the address and login.

The router password is kept in memory only. With "Verify certificate" unticked the
connection is encrypted but the router's identity is not checked. Avoid plain HTTP.

Changing WiFi settings can disconnect you; reconnect with the new name/password.
Blocking adds firewall rules commented `netwatch-block:<MAC>`. A blocked device stays on
the WiFi and local network, existing connections may last a little while, and a device
that changes its MAC address gets around the block.

## 6. Adding another router brand

In `modules/router_manager.py`: create a class based on `RouterAdapter`, set `label` and
`capabilities` (`{"wifi"}`, `{"block"}` or both), implement the matching methods using the
maker's documented API, and add it to `ADAPTERS`. The pages work without other changes.

## 7. Settings and privacy

- Change sample interval, "slow" latency, history length and logout time on **Settings**.
- NetWatch listens on `localhost` only. To use it from another device you would change
  `address` in `.streamlit/config.toml`, but traffic is then unencrypted HTTP, so only do
  that behind HTTPS or on a network you fully trust. Create your account first.
- `data/netwatch.db` lists the devices on your network. Don't share it.
- Only scan networks you own or are allowed to manage.

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| `python` is not recognised | Reinstall Python with "Add to PATH", or use `py` |
| `streamlit` is not recognised | Use `python -m streamlit run app.py` |
| Port 8501 is busy | `streamlit run app.py --server.port 8502` |
| Very few devices found | Leave guest WiFi, turn off AP isolation, wake the devices, disconnect any VPN, scan again |
| No WiFi name shown | Windows 11: Settings > Privacy & security > Location, turn on. Cable connections have no name |
| "Offline" but browsing works | A firewall or VPN may block ping and ports 443/53 |
| Router shows unreachable | Check for a VPN; some routers ignore ping and have no open web port |
| Traffic shows 0 | It counts only this computer; start a download to see it move |
| Speed test fails or says 429 | Check firewall/proxy, or wait a few minutes |
| Router won't connect | Check the address, that `www-ssl` is enabled, and the user's policies |
| Windows Firewall prompt | NetWatch only needs local access; you don't have to allow public networks |
