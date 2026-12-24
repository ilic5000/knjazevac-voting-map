# Voting map

A static map of which addresses vote at which polling station. To build it for another municipality, or to change the data, read `SKILL.md` first and follow it.

- Edit `source/`, then run `python3 tools/build.py`. Never edit `map-data.js` by hand.
- After any change run `python3 tools/check.py`.
- Never guess a polling station, and never commit anyone's home-visits list.
- Commit or push only when asked.
