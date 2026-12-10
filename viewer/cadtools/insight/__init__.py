"""Design insight core: the model understood as a whole, not only as solids and numbers (docs/senior/).

graph      facts the PC computes: solids, contacts, gaps, gravity side, anchor (0 tokens)
intent     <model>.intent.md: what the design is for, where is up, what holds it
record     build-time records: safe_cut (every boolean cut with its carrier), part origin (script file:line)
inspector  findings grouped by cause: islands without an anchor, split parts, holes without a carrier ...

Nothing here knows a trade: no part names, no regexes of a domain, no domain limits. Domain knowledge enters only
through the intent file and the meaning layer (understand / expectations).
"""
