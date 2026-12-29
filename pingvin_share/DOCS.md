# Pingvin Share

![Pingvin Share logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/pingvin_share/logo.png)

Share files through a link, like WeTransfer, from your own Home Assistant machine. The app
runs [Pingvin Share X](https://github.com/smp46/pingvin-share-x), the maintained successor
to the original Pingvin Share, which was archived in June 2025.

It needs no other apps: the database and the files are kept in the app's own storage.

## Contents

- [Setup](#setup)
- [Sharing it on the internet](#sharing-it-on-the-internet)
- [Options](#options)
- [Settings inside Pingvin Share](#settings-inside-pingvin-share)
- [Virus scanning](#virus-scanning)
- [Using a config.yaml](#using-a-configyaml)
- [Troubleshooting](#troubleshooting)
- [Updating](#updating)
- [Backups and removal](#backups-and-removal)
- [Installation](#installation)

## Setup

1. Start the app, then open `http://<Home Assistant IP address>:8095`.
2. Click **Sign up** and create your account. **The first account becomes the
   administrator**, so do this before anyone else can reach the page.
3. Open **Administration → Configuration → General** and set **App URL** to the address
   you use, for example `http://192.168.1.20:8095`. Links to shares are made from it.
4. Under **Security & Access**, turn off registration unless you want other people to
   create accounts.

You can change the port under **Configuration → Network** in the app.

## Sharing it on the internet

To send links to people outside your home, publish the app through a reverse proxy or a
tunnel. One port carries everything, so there are no extra paths to forward.

1. Complete [Setup](#setup) first, including turning off registration.
2. Point the proxy or tunnel at `http://<Home Assistant IP address>:8095`. For the
   Cloudflared app, that is the service of a public hostname such as `share.example.com`.
3. In Pingvin Share, set **App URL** to the public address, such as
   `https://share.example.com`.
4. Under **Security & Access**, turn on secure cookies. You can then only sign in over
   `https://`, not at the local address.
5. Leave the app's `trust_proxy` option on, so rate limits and visitor limits see each
   visitor's address and not the proxy's.

> [!TIP]
> Proxies often limit the size of one request. If uploads fail through yours, lower the
> chunk size under **Share**.

## Options

| Option | Default | Description |
|---|---|---|
| `trust_proxy` | `true` | Trust the visitor address that a proxy or tunnel passes on. Turn it off if people connect to the app directly, as they could otherwise fake their address. |
| `clamav_host` | _(blank)_ | Address of a ClamAV server, to scan shares for viruses. Blank turns scanning off. |
| `clamav_port` | `3310` | Port of the ClamAV server. |
| `config_yaml` | _(blank)_ | A complete Pingvin Share configuration. See [Using a config.yaml](#using-a-configyaml). |

Restart the app after changing an option.

## Settings inside Pingvin Share

Everything else is set in Pingvin Share itself, under **Administration → Configuration**:

| Section | What you can set |
|---|---|
| **General** | Name, App URL, home page and default language |
| **Appearance** | Colours, corner radius, light or dark theme and custom CSS |
| **Security & Access** | Registration, shares without an account, secure cookies, session length and password rules |
| **Share** | Longest and default expiry, largest size, chunk size, and how long expired files are kept |
| **Cache** | How long and how much to cache |
| **Email**, **SMTP** | Mail server and message templates |
| **Social Login** | GitHub, Google, Microsoft, Discord and OpenID Connect |
| **LDAP** | Sign-in through a directory server |
| **S3** | Keep files in S3-compatible storage instead of on this machine |
| **Legal** | Imprint and privacy policy |

The [Pingvin Share X documentation](https://smp46.github.io/pingvin-share-x/) covers them
in detail.

With S3, browsers upload to and download from the bucket directly, so the bucket needs CORS
rules that allow your Pingvin Share address.

## Virus scanning

The app can send shares to a [ClamAV](https://www.clamav.net/) server and remove infected
files. Run ClamAV somewhere on your network, then set `clamav_host`. It isn't included here
and needs
[several GB of memory](https://docs.clamav.net/manual/Installing/Docker.html#memory-ram-requirements).

## Using a config.yaml

You can keep the whole configuration in a file instead of using the settings pages. While
a file is in use, those pages are read-only.

1. Copy
   [`config.example.yaml`](https://github.com/smp46/pingvin-share-x/blob/v2.3.0/config.example.yaml)
   and change what you need. You can leave out keys you don't want to set.
2. Save it as `/share/pingvin_share/config.yaml`, or paste it into the `config_yaml`
   option with the **Configuration** tab set to **Edit in YAML**. If you do both, the file
   is used.
3. Restart the app.

To go back to the settings pages, remove the file or clear the option, and restart.

## Troubleshooting

**Links to shares start with `localhost:3000`.** Set **App URL**. See [Setup](#setup).

**You're signed out straight away, or can't sign in at the local address.** Secure cookies
are on, and they only work over `https://`. Use the public address.

**Large uploads fail through a tunnel or proxy.** Lower the chunk size under **Share**, and
check the proxy's limits. Also check the largest share size there.

**The settings can't be edited.** A `config.yaml` is in use. See [Using a
config.yaml](#using-a-configyaml).

**The log says `Failed to parse config.yaml`.** The file has a mistake, so the app ignores
it and uses the settings pages instead. YAML needs consistent indentation with spaces.

## Updating

Update from Home Assistant like any other app. Make a backup first: a new version may
change the database, and an older version can't read it afterwards.

## Backups and removal

The database, uploaded files and your logo are all in the app's `/data` folder. They are
included in the app's backups, so large shares make large backups. Files in S3 storage are
not included.

Uninstalling the app deletes all of it. A `/share/pingvin_share/config.yaml` stays.

## Installation

See the [repository README](https://github.com/nict41/nict41-s-HA-Apps)
to add this repository to Home Assistant, then install **Pingvin Share**
from the app store.
