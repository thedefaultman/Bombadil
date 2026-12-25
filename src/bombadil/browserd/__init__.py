"""bombadil-browserd, the browser service: the one program that speaks to the panel's Chromium.

It has two halves (docs/CONNECT.md, "The browser service"). The reading half reads a page, points at a button
and takes a value off it for the Slack setup (`service.py`, `overlay.py`). The browser hands do what a person
would with a mouse and a keyboard, where the person can watch and take it back (`hands.py`, `handtab.py`,
`handpage.py`, `look.py`), and leave every press that reaches other people to them (`leaving.py`). `cdp.py` is
the DevTools connection both use, `client.py` how agentd asks, and `tools.py` what the agent is given of it.
"""

# What stands in a turn's log for the answer of a browser tool that left something to the person: the pointer
# waits on a button, or they have the browser. Nothing failed there (`tools.kept_error` writes it, agentd logs
# it, and Details reads it: watch.py).
LEFT_FOR_YOU = "[left for you]"
