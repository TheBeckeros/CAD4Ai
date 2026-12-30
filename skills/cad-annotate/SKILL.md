---
name: cad-annotate
description: Use when a message contains "3D annotation from CAD4Ai", "Reply on pin" or "Answer on the model", when the user refers to a place they marked or selected on a 3D model, or when it is unclear which place on the model they mean and you want to point at it or ask.
---

# Meaning the same place on the model

`cad4ai` = `python "<plugin>/viewer/cad4ai.py"`. All coordinates are **model coordinates in mm, Z up** (the exploded view is not in them).

## What the user points at reaches you in three ways

| It looks like | What it is |
|---|---|
| "In the CAD4Ai viewer the user is pointing at this ..." beside a normal message | their selection, what they circled, dimensions and section right now. "This", "here", "it" mean it, unless the words clearly say otherwise. Left and right in their words are those of THEIR screen: the last line says which axis that is |
| "3D annotation from CAD4Ai", in the message or beside it ("The user wrote this comment in the CAD4Ai viewer") | a comment with a pin on the model: the request, then the lists below. It is part of what they ask now, also when their message only says "do it" |
| "Reply on pin N", "Answer on the model: B = ..." | their answer to what you wrote on a pin or asked on the model |

Each place comes as words ("hole Ø6.6, 8 long of PLATE"), a point, the source line that adds the part and the parameters that may
drive it. Usually that is enough: change it straight away (`change M HOLE_D=9`). Check the parameter's line when several are named.

**One or all:** "one of 4 equal ones (the user did not say whether all are meant)": a hole pattern or a fit is normally changed as a
whole; do that and say so in one sentence. Ask only when both make sense and the wrong one costs work.

## You point too

```
cad4ai point M "PLATE: this gets 2 mm thicker" "PIN_*: these move with it"        shown on the model, no answer needed
cad4ai point M "A=RIB_1: this rib" "B=10,20,5: or a new one here" --say "Which one do you mean?" --ask
```
With `--ask` the user clicks a letter and the answer comes as a chat message: end your turn after it. Point instead of describing a
place in words when the design has many parts, before a change that reaches further than they may expect, and to offer places to
choose from. A question about anything else than a place belongs into AskUserQuestion. The marks go with the next save of the model.

**Designs to choose from:** save them as `NAME@label.cad4ai` beside each other and end the turn with
`cad4ai point NAME.cad4ai --variants --say "Which direction?"`: they stand side by side, turn together, and one message brings the choice
and what the user likes or dislikes about each ("the foot of A on the body of C"). Make them differ in the idea, not in a radius.

## A note

| Line | Meaning |
|---|---|
| `Screenshot:` | what the user saw, with an orange line round what they circled, orange circles with the numbers of the selected features, blue dimensions. Look at it first when there is a drawing, or when the words and the lists do not fit together |
| `Script:` / `Parameters:` / script map | where the change goes |
| `Selected features` | exact features (type, size, clicked point) |
| `Dimensions` | "Dimension 2 should be 30": change the model so that this measures 30 |
| `Painted in the viewer` | faces in a colour; the request says what the colour means |
| `Drawn on the model by hand` | a loop with the share each part has of what is seen in it: the first is usually meant, the small ones (screws, what lies behind) only if the words say so. Or a line over the model |

1. A selected feature needs no search. For **a loop, a line and painted faces**, when the part alone does not settle it, find the exact face or edge:
   ```
   python "<this skill's folder>/scripts/locate.py" --step M --annotation <Annotation data>        (or --points "x,y,z;x,y,z")
   ```
   A loop round a corner is `VERTEX`, a loop inside a face a spot on that `FACE`, a line across an edge `EDGE`. "deviation (did the
   model change?)" means that the model is newer than the note: say so. Coordinates win over the picture for the geometry.
2. Change the parametric script (skill cad-tools): an existing parameter before new geometry, a new size as a named parameter,
   edges and faces selected by position, not by index. Add an `expect()` for a size they asked for. The hook reports the checks after
   the export; the viewer shows by itself which parts changed.
3. **Answer on the pin**, in one sentence in the user's language: what was done, with the number they will look for.
   ```
   cad4ai note M 7 done "All four holes are 9 mm, loose fit for M8"        (pin number or Note ID; ask = your question, doing = you are on it)
   ```
   A note you did not handle stays open; if something is unclear, `ask` on its pin or in the chat.
4. Reply briefly in the chat: what you took each place to be, what changed, what to tune.

`cad4ai notes M` lists the notes that still wait, also those from earlier chats: look when you take up a model again. Several notes in
one message: in their order, unless one depends on another.
