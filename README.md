# Google Speakers

Say typed messages from eisy programs on Google Home / Nest speakers.

## Use

1. Speakers on your network are found automatically. In the settings, add as many messages as you like, each with a number. Programs use the number, so keep each message on its own number.
2. In a program, choose a speaker, **Say message**, pick the message and optionally a volume.

## Volume and resume

- The volume used for a message is put back to what it was afterwards.
- Plain web-link audio (many radio streams and audio files) is usually restarted: live radio rejoins live, a file continues from about where it was, and only the current item of a playlist returns.
- Spotify, YouTube Music and similar apps do **not** resume.
- Speaker groups made in the Google Home app appear like speakers and play in sync. Each speaker in the group gets its own volume back.
- If a group fails, the message is said on each speaker the plugin has seen in that group before.
- TVs and video Chromecasts are not included.

## Good to know

- New version with limited testing on real speakers.
- Needs internet: the voice comes from Google Translate's speech service through gTTS, an unofficial method that can stop working. Message text is sent to Google.
- Speakers must be on the same network as the eisy and fetch the audio from it.
- Not for safety alerts you depend on.

## License Notice

This plugin's development referenced the following source(s), whose license is not on the standard permissive allowlist. Review their license terms before relying on or redistributing this plugin:

- [GitHub - Dextheking1/pychromecast: Library for Python 3 to communicate with the Google Chromecast. · GitHub](https://github.com/Dextheking1/pychromecast) -- license: unknown

See LICENSE.md for full third-party attribution.
