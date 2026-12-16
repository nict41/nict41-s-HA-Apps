# Teams Presence

Your Microsoft Teams status (Available, Busy, In a call, Do not disturb, Away…), out of office and incoming calls as Home Assistant entities, with no Azure app registration.

The app runs Teams web in its own browser. You sign in once from its web page; it then reads your status and any incoming-call pop-up from the page every couple of seconds and publishes them over MQTT.

See [DOCS.md](DOCS.md) for setup and a full explanation of how each thing is detected.
