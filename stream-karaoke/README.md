# Sing Along - streaming karaoke

Phones pick songs, the TV plays them from YouTube karaoke videos. Nothing to install or download.

- TV / stick / laptop: open `index.html?tv` (or tap "This is the TV screen") and press Start.
- Phones: scan the QR on the TV (or type the 4-letter code).
- Host: Host tab on a phone, PIN 1234 (change it there). Add a free YouTube Data API v3 key once so search works.

Single file; PeerJS and a QR library are inlined. Phones and TV talk through the free PeerJS broker (WebRTC).
