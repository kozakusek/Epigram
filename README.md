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
In this group or Everywhere. If the eye is in the way, turn off "Eye button at the edge of the chat" in the
panel; Telegram's menu (☰) > Hidden people opens it then.

To move the list to another device, use Export on one and Import on the other. There are three ways:

- **QR code:** Export > Show QR code, then on the other device Import > Scan a QR code.
- **File:** Export > Save as file (`epigram-list.json`), then Import > Open a file.
- **Text:** Export copies the list; paste it into Import > Add to list.

Import adds to the list you already have. Very long lists do not fit in a QR code; use the file.

The apps ask GitHub once a day whether a newer version is published, and then show a dot on the eye and a
message once. Turn off "Tell me when a new version is out" in the panel to stop the check. Apart from that,
Epigram talks to nobody but Telegram. In a browser, the script manager handles updates instead.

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
   (`versionCode` must go up every time, or Android refuses the update), and `@version` in the userscript.
3. Push a tag with the same version, such as `v1.0.0`. The workflow refuses a tag that differs from the apps,
   because the apps compare their version with the newest release.
4. Test the files in the draft release, then publish it. Its text comes from `.github/release-notes.md`.
   Once published, the apps show the new version, and script managers update the userscript.

Keep the signing key out of the repository and keep a copy offline. Android only installs updates signed
with the same key.

## License

GPL-3.0-or-later (`LICENSE`). The userscript includes [jsQR](https://github.com/cozmo/jsQR) to read
QR codes, under the Apache License 2.0 (`userscript/LICENSE-jsQR.txt`).
