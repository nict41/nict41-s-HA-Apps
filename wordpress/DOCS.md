# WordPress

![WordPress logo](https://raw.githubusercontent.com/nict41/nict41-s-HA-Apps/main/wordpress/logo.png)

Runs a WordPress site on Home Assistant, using the official
[WordPress image](https://github.com/docker-library/wordpress) with PHP 8.3. A database
server is built in, so you need no other apps.

## Contents

- [Setup](#setup)
- [Options](#options)
- [Opening the site from the internet](#opening-the-site-from-the-internet)
- [Application passwords](#application-passwords)
- [Backups and restoring](#backups-and-restoring)
- [Using an external database](#using-an-external-database)
- [Updates](#updates)
- [Troubleshooting](#troubleshooting)
- [Installation](#installation)

## Setup

1. Start the app. No options are needed: it creates its database and password by itself.
2. Open `http://<home-assistant-host>:8080`.
3. Straight away, choose a language and follow WordPress's own setup to create your admin
   user. Until you do, anyone who can open that address can set up the site instead.

To use another port, change it in the app's **Network** settings.

## Options

| Option | Default | Description |
|---|---|---|
| `db_host` | _(blank)_ | Blank uses the built-in database (recommended). Set a host name to use [an external one](#using-an-external-database). |
| `db_port` | `3306` | Port of the external database. Ignored with the built-in one. |
| `db_name` | `wordpress` | Name of the database. |
| `db_user` | `wordpress` | Database user. |
| `db_password` | _(blank)_ | Password for that user. Required with an external database. Blank with the built-in one means the app makes its own, kept in `/data/.db_password`. |
| `table_prefix` | `wp_` | Start of every WordPress table's name. |
| `locale` | _(blank)_ | Has no effect in this version. Choose the language in WordPress's setup, or later under **Settings → General → Site Language**. |
| `debug` | `false` | Turn on WordPress's debug mode (`WP_DEBUG`). |
| `config_extra` | _(blank)_ | PHP added to `wp-config.php`, for example `define('WP_MEMORY_LIMIT', '256M');`. A mistake here can stop the site from loading. |

Restart the app after changing an option.

> [!WARNING]
> Don't change `db_name` or `table_prefix` once the site exists. WordPress would look for
> its content under the new name, find nothing and offer to set up a new site. Changing
> the option back brings the old one back.

## Opening the site from the internet

The app serves plain HTTP on its own port, and isn't available through the Home Assistant
sidebar because WordPress puts its full address in every link.

For HTTPS, use a reverse proxy or tunnel, such as Nginx Proxy Manager or Cloudflare
Tunnel. WordPress also has to be told that visitors arrive over HTTPS. Put this in
`config_extra`:

```php
if (isset($_SERVER['HTTP_X_FORWARDED_PROTO']) && $_SERVER['HTTP_X_FORWARDED_PROTO'] === 'https') {
    $_SERVER['HTTPS'] = 'on';
}
```

Then set both addresses under **Settings → General** in WordPress to the public one.

## Application passwords

Jetpack and other tools that use the WordPress API sign in with application passwords.
WordPress hides that feature on sites without HTTPS.

- **With HTTPS:** follow the section above, and open the site at its public address.
- **Only on your own network:** set `config_extra` to
  `define('WP_ENVIRONMENT_TYPE', 'local');` and restart the app.

## Backups and restoring

The app's backups in Home Assistant hold the whole site: WordPress, your uploads and the
database.

The files of a running database can't always be restored from a copy, so the app also
writes a compressed dump of the built-in database at every start and once a day. It keeps
the newest seven in `/data/backups`, inside the same backup.

- **Restoring:** restore the app's backup in Home Assistant. Nothing else is needed.
- **If the database files are missing:** the app loads the newest dump by itself, and says
  so in the log.
- **Loading a dump of your own:** name it `wordpress-restore.sql` or
  `wordpress-restore.sql.gz`, put it in Home Assistant's `share` folder and restart the
  app. It goes into the built-in database, replacing any tables with the same names. The
  file is then renamed so it isn't loaded twice.

> [!CAUTION]
> Uninstalling the app deletes the whole site, including the dumps. Make a Home
> Assistant backup first, and check that it finished.

## Using an external database

1. In your MySQL or MariaDB server, create a database and a user that can use it. In the
   MariaDB app, add both to its configuration.
2. Set `db_host` to the server's host name. For the official MariaDB app that is
   `core-mariadb`.
3. Set `db_password`, and `db_name` and `db_user` if you chose other names.
4. Restart the app.

The dumps described above cover only the built-in database, so back up the external one
separately.

**Moving to the built-in database:** export the external one as SQL, save it as
`wordpress-restore.sql` in the `share` folder, clear `db_host` and restart the app.

## Updates

WordPress, its themes and its plugins are part of your site, so update them from
WordPress's own **Dashboard → Updates**. Updating the app brings a newer PHP, web server
and database server, and leaves your site as it is.

## Troubleshooting

**"Error establishing a database connection".** With an external database, check the
`db_` options and that the server is running. The app waits up to a minute for it at
start, and the log says if it gave up.

**The built-in database doesn't start.** The log shows its own error message. On a small
device, the usual cause is too little memory: it needs roughly 150–250 MB.

**WordPress shows its setup page instead of the site.** `db_name`, `table_prefix` or
`db_host` has changed. Put the old value back and restart.

**The site's links go to an old address.** WordPress stores its address in the database.
Correct it under **Settings → General**. If you can't reach that page, set the address
with two lines in `config_extra`, using your own:

```php
define('WP_HOME', 'http://192.168.1.10:8080');
define('WP_SITEURL', 'http://192.168.1.10:8080');
```

**The site broke after a change to `config_extra`.** Clear the option and restart the app.

## Installation

See the [repository README](https://github.com/nict41/nict41-s-HA-Apps) to add this
repository to Home Assistant, then install **WordPress** from the app store.
