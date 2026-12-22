# whoop5

Reference decoder for the WHOOP 5.0 / MG Bluetooth LE protocol: framing, reassembly, record decoding and nightly metrics.
Standard library only, Python 3.9 or later. It parses and builds bytes and never connects to a device.

```python
from whoop5 import Reassembler, decode_frame

reassembler = Reassembler()
for frame in reassembler.feed(notification_bytes):
    print(decode_frame(frame))
```

Protocol, evidence and the Swift and Kotlin versions: https://github.com/LeonardSEO/wearable5.0

Independent interoperability research, not affiliated with WHOOP, Inc. Not a medical device.
