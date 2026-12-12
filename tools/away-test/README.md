# Away-from-home test (the karaoke PC without the ticker)

`device.py` pretends to be some other device sitting at the ticker's address on somebody else's Wi-Fi.
It needs an address that isn't this machine's own, for example a second address on the loopback
(`pip install pyroute2`, then add 10.99.0.2 and 10.99.0.3 to `lo`).

What was run for PC version 99 (Dec 12):

1. `python device.py 10.99.0.3 80 mode.txt`, then `barkaoke.is_ticker("10.99.0.3")` for each mode in the file.
2. The real `barkaoke.py` with `barkaoke.json`: `{"port": 5655, "open_tv": false, "front_port": 8090,
   "standin_port": 8091, "standin_dir": "<folder with ticker.py, the two pages, icons, fonts>",
   "ticker_hosts": ["10.99.0.3"]}`. After a minute: `/api/standin`, `http://127.0.0.1:8090/play`, `/api/qr`.
3. The same with the player from before the change (it sends guests to the device).
4. The device stopped and `python ticker.py --sim --port 80` in its place: the front door sends to the ticker;
   stop it and the PC takes over; start it and the PC hands back.
