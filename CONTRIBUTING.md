# Contributing

Bug reports, ideas and pull requests are welcome. For a larger change, please
open an issue first so we can agree on the approach.

For security problems, follow [SECURITY.md](SECURITY.md) instead.

## Repository layout

Each app has its own folder:

| Path | What it is |
|---|---|
| `config.yaml` | The app's manifest: version, options and permissions |
| `Dockerfile`, `rootfs/` | The image and its startup scripts |
| `app/` | The app's own code and tests, where it has any |
| `README.md` | The short description shown in the app store |
| `DOCS.md` | The full documentation shown in the **Documentation** tab |
| `CHANGELOG.md` | What changed in each version |
| `translations/en.yaml` | Names and descriptions of the options |

## Making a change

1. Fork the repository and create a branch from `main`.
2. Make the change, and update `DOCS.md` if it affects how the app is used.
3. If users should receive it, raise `version` in `config.yaml` and add a
   matching entry to `CHANGELOG.md`. Home Assistant only offers an update when
   the version changes. Changes to documentation alone don't need one.
4. If you add an option, add it to `translations/en.yaml` and `DOCS.md` too.
5. Open a pull request that says what changed and how you tested it.

## Running the tests

Apps with Python code keep their tests next to it:

```sh
cd <app>/app
pip install -r requirements-dev.txt
pytest
```

Some apps need system packages as well, such as `ffmpeg` for YouTube Music Sync.
The [test workflow](.github/workflows/test.yml) lists them.

Every pull request builds the images and runs the tests of the apps it touches.

The documentation is checked as well: links, images, headings, code examples,
and that every option is described. To run that check yourself, from the
repository's root:

```sh
pip install pyyaml
python3 .github/scripts/check_docs.py
```

## Licence

By contributing you agree that your work is released under the repository's
[MIT License](LICENSE), or under the app's own licence where its folder has one.
