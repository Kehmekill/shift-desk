# Voice Kit: how Floor Call's voice control works, and how to reuse it

Floor Call is the first app to use this kit. It's built so the same voice control can be added to other apps without starting again.

## The idea in one line

You say **a control word, then who, when and which shift**, for example "PUT Sarah on Friday evening". The app reads it back, asks "Yes or no?" before changing anything, and lets you say **UNDO**.

## The parts

| Part | What it does | Same in every app? |
|---|---|---|
| Listening | Turns speech into text on the device where the browser can (Chrome's on-device speech). Otherwise voice stays off unless the user allows online speech. | Yes |
| Engine | Picks the matching command, asks Yes or no for rota changes, handles Undo, "didn't catch that" and the help pop-up. | Yes |
| Matching helpers | Days (today, tomorrow, Friday, next Friday), names (Irish names like Niamh heard as "neve", near matches, two people with the same name), numbers said as words. | Yes, apart from the name list |
| Control words (`VC_WORDS`) | The cheat sheet shown in the help pop-up. | No, each app has its own |
| Commands (`VC_CMDS`) | One entry per control word. Each has `test(text)`, which asks "is this my word?", and `run(text)`, which does the job. | No, each app has its own |

In `index.html`, search for `// ---------- voice control ----------`. The Floor Call parts (`VC_WORDS`, `VC_CMDS` and the data helpers) come first. The generic engine is marked `// ---------- engine (generic) ----------`.

## Adding it to another app

1. Copy the voice control section, the `#vcBtn` and `#vcPanel` markup, and the `.vc*` styles.
2. Write that app's `VC_WORDS`: 8 to 12 short words, verb first, each easy to tell apart when spoken.
3. Write that app's `VC_CMDS`. Put anything that changes important data (in Floor Call, the rota) through `vcAsk(question, doIt)` so it's always confirmed, and call `mark()` (the undo snapshot) before changing anything. Quick notes (in Floor Call: INCIDENT, FOLLOW UP and NUMBERS) can save straight away, as long as they're read back and Undo takes them back.
4. Keep the rules:
   - the rota never changes without Yes (while a question is open, saying Undo, Stop or Never mind means No);
   - Undo always works;
   - replies are short;
   - on-device speech is preferred;
   - names and heard text are always shown as plain text, never as HTML.

## Using a bigger AI model later (optional)

Plain rules handle the control words for free. To also understand looser speech, set:

```js
VC.interpret = async (heard, words, context) => 'PUT Sarah on Friday evening'; // or null if unsure
```

The model only **rewrites** what was heard into a control phrase. The same rules then do the work, and changes still ask Yes or no. So a smarter model can't change the rota by itself.

If you add one:
- run it on your own server, not in the page, so no keys are exposed;
- don't send staff details to it without a data processing agreement (GDPR). Note that `context` holds today's date, staff names and shift names, and `heard` can hold names too;
- keep it optional, with a per-venue setting.

## Designed and checked by

- The control words were designed by Fable (Anthropic's strongest model), borrowing from:
  - aviation radio: verb first, read back before acting;
  - warehouse voice picking: a tiny word list, built for noise;
  - voice assistant design guidance: short replies.
- Tests are in the project's test scripts (`tests/voice.py`): 68 checks, including mishearings, confirm and undo, Irish names and HTML injection.
