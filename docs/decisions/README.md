# Decision log

This page lists the decisions in Bombadil's design briefs, one row each, grouped into thirteen areas, one file each, and numbered from D-001. Each row gives what was decided, the reason the brief gives, whether the person confirmed it, the section of the brief that holds the full text and how far it is built. A decision that a later brief replaced stays in the log, marked as superseded and pointing to the row that replaced it, so the history can be followed. The briefs in [`design/`](../design/README.md) hold the reasoning in full, the [roadmap](../roadmap.md) says where each piece stands today, and the [glossary](../glossary.md) defines the terms used here.

## The areas

| Area | Decisions | IDs |
| --- | --- | --- |
| [Foundation and stack](foundation-and-stack.md) | 90 | D-001 to D-090 |
| [Experience and interaction](experience-and-interaction.md) | 217 | D-091 to D-275, D-1832 to D-1833, D-1818 to D-1820, D-1895 to D-1907, D-1910, D-1940 to D-1945, D-1980 to D-1984, D-2011, D-2013 |
| [Agent, providers and sessions](agent-providers-and-sessions.md) | 243 | D-276 to D-501, D-1814 to D-1817, D-1890 to D-1899, D-1985 to D-1987 |
| [Shell, desk and widgets](shell-desk-and-widgets.md) | 216 | D-502 to D-691, D-1900 to D-1902, D-1930 to D-1936, D-1946 to D-1947, D-1950 to D-1953, D-1990 to D-1999 |
| [Apps and the kit](apps-and-the-kit.md) | 69 | D-692 to D-760 |
| [Pictures, cards and explanations](pictures-cards-and-explanations.md) | 54 | D-761 to D-814 |
| [Memory and the brain](memory-and-the-brain.md) | 94 | D-815 to D-907, D-1761 |
| [Voice and words](voice-and-words.md) | 134 | D-908 to D-1032, D-1970 to D-1978 |
| [Identity and design system](identity-and-design-system.md) | 86 | D-1033 to D-1111, D-1762 to D-1768 |
| [Installed OS and updates](installed-os-and-updates.md) | 202 | D-1112 to D-1283, D-1769, D-1770, D-1780 to D-1800, D-1804 to D-1805, D-1810 to D-1813, D-1880 |
| [Everyday work](everyday-work.md) | 167 | D-1284 to D-1418, D-1827, D-1834, D-1840 to D-1852, D-1860 to D-1863, D-1870 to D-1875, D-1948 to D-1949, D-1960 to D-1962, D-2009, D-2012 |
| [Limits and recovery](limits-and-recovery.md) | 196 | D-1419 to D-1596, D-1801 to D-1803, D-1806 to D-1809, D-1828 to D-1831, D-1821 to D-1826, D-2010 |
| [Self-improvement](self-improvement.md) | 182 | D-1597 to D-1760, D-1771 to D-1779, D-2000 to D-2008 |

A decision belongs to the area of the brief that owns it. IDs run across the whole log, so an area that gained rows later lists more than one range. The file for an ID is the one in this table, or the one the link from the row that mentions it points to.

## How to read it

Every table has the same seven columns.

| Column | Holds |
| --- | --- |
| ID | `D-001` and up. An ID never changes once committed, and it is never reused. |
| Date | The day the decision was made in its brief or, for a confirmed decision, the day the person confirmed it; "undated" where the brief gives no date. Rows run by date within an area, undated rows last. |
| Decision | The decision in the brief's own words. A row that replaced an earlier one starts with "Replaces D-nnn:". |
| Why | The reason the brief gives. A note that reads "Extended by", "Narrowed by" or "Changed in part by" names a later row that adds to, narrows or changes part of this one without replacing it. |
| Status | One of the five below. |
| Source | The section of the brief that holds the decision. Where several briefs state the same decision it has one row that lists every section. |
| Built | How far the decision is built, with a link to the architecture page or file that holds it. |

| Status | Means |
| --- | --- |
| Confirmed | The person answered the question and said yes. |
| Default | The brief picked it with a reason and a way out; the person has not ruled on it. |
| Open | The brief leaves the question for the person to answer. |
| Cut | Considered and left out; the Why says why. |
| Superseded by D-nnn | A later decision replaced this one. The row stays. |

The words in the Built column are the roadmap's, and each links to it.

| Built | Means |
| --- | --- |
| [Shipped](../roadmap.md) | On `main`, with a test or a documented check. |
| [Partly shipped](../roadmap.md) | Some of what the decision names is on `main`. |
| [In progress](../roadmap.md) | On a branch or in an open pull request, not on `main`. |
| [Designed](../roadmap.md) | Decided, with no code. |
| n/a | Nothing to build on its own: a cut idea, an open question or a rule that applies to everything. |

Built is the state of each decision on `main` at `7d37bc5` and on the unmerged branches on the remote, checked on 2026-11-12. The rows about the browser hands (D-1827 to D-1834, D-1814 to D-1826, and the older ones they replace, extend or build) were checked on 2026-12-25 against the branch that adds them. Seventeen of them had other numbers on that branch until `main` was merged into it, because `main` had meanwhile given those numbers to its own rows, which keep them. The Built column was refreshed three times, for the work that has shipped since the log was first written: the brain, the Machine card and the vitals, dragging cards on the desk, resting when the AI runs out of plan and the finder, the first piece of mail, the session services, coding sessions, the Away card, reduced motion, Bombadil's voice, Tips (the data, the app, the scenes and the card on the desk), messages and connections, Your desk (keep and the Widgets card), idle cost, and the installed OS (the encrypted layout, the guided install, refresh and remote control; its install card is still designed). A row whose decision asks for more than what shipped reads Partly shipped, and a row the refresh could not confirm kept its old word. On 2026-12-25 the rows of three pieces were set again, each from the code of the change that adds the piece, and no other row was read again: promises, watchers, routines and Autopilot (D-200 to D-202, D-383, D-391 to D-397, D-401, D-402, D-594 to D-597, D-1288 and D-1384); the first two pieces of the self-improvement loop (the self-improvement area, and the rows about the loop in five other areas); and the calendar and the day, with the sources of the welcome line (D-081, D-434, D-931, D-1336, D-1368 to D-1378, D-1380, D-1390 and D-1393). A brief can lag the code, and the log is not re-checked on every change: the [roadmap](../roadmap.md) is the live record, and where the two differ it is the one to believe. On 2026-12-25 the change that puts a failed start back and shows the recovery key added D-1801 to D-1807 and marked the rows it builds, checked by reading the code and running the tests; no VM run was complete then. The rows about several tasks at once (D-1895 to D-1907, and the notes they add to D-104, D-142, D-196 and D-220) were added on 2026-12-25 and checked the same way against the change that adds them, with no VM booted. On 2026-12-26 the reading panel added D-1940 to D-1945 and marked D-092, D-098 and D-118 as changed in part, checked by reading the code and running the tests. The same day the change that keeps a plugged-in laptop awake with its lid closed added D-1948, which replaces D-1318, and D-1949, checked by reading the code and running the tests; no lid of a real computer was closed. The same day the next steps as buttons and long work added D-1980 to D-1987 and marked D-219 and D-296 as changed in part, checked the same way. Also on 2026-12-26 push to talk added D-1970 to D-1978 and marked D-908 and D-909 as changed in part and built, checked the same way. It has not been tried with a real microphone. The quick settings rows (D-1990 to D-1999), the Built column of D-504 and D-1139 and the notes added to D-103, D-504, D-1127, D-1139, D-1797 and D-1948 were written on 2026-12-26 and checked against the change that adds them. The same day D-1992, D-1993, D-1994, D-1997 and the note on D-1948 were brought to the code that fixed that change.

## How to add a decision

1. Write the decision in the brief that owns it, under a heading that will not change, with its reason and what was not chosen. When it changes an earlier decision, say so under "Extends or changes the earlier briefs" in the new brief.
2. Add a row at the foot of the table for its area, with the next free ID: the highest number in this file plus one.
3. Fill in the date, the decision in the brief's words, the reason, the status and a link to the brief's section.
4. If it replaces an earlier decision, change that row's Status to "Superseded by D-nnn" and begin the new Decision with "Replaces D-nnn:". If it only adds to, narrows or changes part of an earlier one, add that to the earlier row's Why.
5. Set Built from the [roadmap](../roadmap.md), link the page or file that holds it, and run `python3 docs/tools/check_docs.py docs/decisions/<area>.md`.

An ID never changes once it is committed. A row is not deleted or renumbered when its decision is replaced; its Status changes and the row stays.
