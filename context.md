## 2026-12-29T01:25:31.605443+00:00

First version: speaker nodes with Say message (message list and volume).

Sources consulted: https://github.com/home-assistant-libs/pychromecast, https://github.com/pndurette/gTTS, pychromecast/examples/media_example.py at master · home-assistant-libs/pychromecast · GitHub (MIT), pychromecast/examples/media_enqueue.py at master · home-assistant-libs/pychromecast · GitHub (MIT), Google Cast - Home Assistant, PyChromecast · PyPI, pychromecast/examples/media_example2.py at master · home-assistant-libs/pychromecast · GitHub (MIT), Chromecast-Python-Control/15_BroadcastLocal.py at main · NexusRanger/Chromecast-Python-Control · GitHub (MIT), GitHub - Dextheking1/pychromecast: Library for Python 3 to communicate with the Google Chromecast. · GitHub, GitHub - luukdobber/pychromecast: Library for Python 3 to communicate with the Google Chromecast. · GitHub (MIT), pypi.org, https://raw.githubusercontent.com/home-assistant-libs/pychromecast/master/LICENSE, https://raw.githubusercontent.com/pndurette/gTTS/main/LICENSE, https://raw.githubusercontent.com/pndurette/gTTS/main/README.md

## 2026-12-29T01:26:32.347808+00:00

Fix: speaker search uses direct mDNS replies; moved setup steps into speaker_node.py; added pretend-speaker test.

## 2026-12-29T01:31:24.297839+00:00

Renamed to Google Speakers; one test message played on the garage speaker.

## 2026-12-29T01:38:38.734831+00:00

Find all speakers automatically; default announcement volume; restore volume; resume plain web-link playback.

## 2026-12-29T01:39:00.772324+00:00

Find all speakers automatically; default announcement volume; restore volume; resume plain web-link playback.

## 2026-12-29T01:47:47.296492+00:00

0.3.0: unlimited numbered message list (typed params) instead of 5 boxes.

## 2026-12-29T01:55:02.048927+00:00

If a speaker is not ready (before any sound), reconnect and try once more.

## 2026-12-29T01:59:18.051247+00:00

README: removed duplicate title before first GitHub upload.

## 2026-12-29T02:01:01.944152+00:00

Used made-up speaker names in tests and comments before first GitHub upload.

## 2026-12-29T02:20:57.070022+00:00

Added Google speaker groups, with per-speaker volume restore.

## 2026-12-31T01:23:43.002646+00:00

0.4.1: group backup message, missing speaker warning, search on home network only, quieter audio download logging.

## 2027-01-01T01:10:57.604423+00:00

Reliability: Ready only when a speaker answers; close connections before the search; repeated connection errors logged once an hour; wait 5 s before the retry.

## 2027-01-01T01:11:07.930966+00:00

Reliability: Ready only when a speaker answers; close connections before the search; repeated connection errors logged once an hour; wait 5 s before the retry.

## 2027-01-01T01:17:50.590530+00:00

Check speakers every 10 minutes (longPoll 600) instead of the hourly setting in the file.

