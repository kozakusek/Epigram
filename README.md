# Epigram

Hides messages from people you choose in Telegram groups: in one group or everywhere.
It only changes what you see on your own devices. Nobody else notices, and nothing is deleted.

Epigram is unofficial and is not made or endorsed by Telegram. It opens the official
[Telegram Web](https://web.telegram.org) and adds one script to it. You sign in on Telegram's own page.

| Folder | What it is |
| --- | --- |
| `userscript/` | The feature itself, one script shared by everything below. Also runs in Violentmonkey |
| `desktop/` | Windows app (Electron) |
| `android-web/` | Android app (WebView), Android 10 or newer |
| `tests/` | Browser tests for the script |
| `art/` | The icon (`icon.svg`) and `make-icons.py`, which renders the app icons from it |

## Use

Click the crossed-out eye on the right edge > Pick a person from the chat, then choose
In this group or Everywhere.

To move the list to another device, use Export on one and Import on the other. There are three ways:

- **QR code:** Export > Show QR code, then on the other device Import > Scan a QR code.
- **File:** Export > Save as file (`epigram-list.json`), then Import > Open a file.
- **Text:** Export copies the list; paste it into Import > Add to list.

Import adds to the list you already have. Very long lists do not fit in a QR code; use the file.

Known limits: the Android app has no notifications, secret chats are not available, and hidden people
still show in notifications, unread badges and the last message in the chat list.
In version A of Telegram Web, quotes of hidden people are recognised by name, so quotes of someone with the
same name are blanked too (their own messages stay).

## Run and test

```sh
cd desktop && npm ci && npm start      # the Windows app from source

pip install playwright                 # tests, also need Google Chrome
python tests/test_userscript.py
```

`android-web/build.sh` needs Debian or Ubuntu (WSL works). GitHub Actions builds it too.

## Release

1. Once: add the secrets `KEYSTORE_BASE64` and `KEYSTORE_PASSWORD` under
   Settings > Secrets and variables > Actions.
2. Raise the version in `desktop/package.json` and `android-web/AndroidManifest.xml`
   (`versionCode` must go up every time, or Android refuses the update).
3. Push a tag such as `v1.0.0`.
4. Test the files in the draft release, then publish it.

Keep the signing key out of the repository and keep a copy offline. Android only installs updates signed
with the same key.

## License

GPL-2.0-or-later. The userscript includes [jsQR](https://github.com/cozmo/jsQR) to read QR codes,
under the Apache License 2.0 (`userscript/LICENSE-jsQR.txt`). Apache 2.0 works with GPL version 3
but not version 2, so the script and the apps that include it are distributed under GPL-3.0-or-later.
