# Reports

A report says which laws passed and which failed. A failed law shows why, the steps that led to it, and how to run it again. There are two formats: text for people and JSON for programs. Both show the same laws and values.

## Secrets and personal data

A report can hold secrets or personal data. The steps of a failed law show the input values of each action. The message comes from your law. The values and the message come from your law and your application, and the library does not know what is private. Do not put a password, a token, a key or a person's data in a law input or a check message. Treat a report file like a log: do not publish it, and do not keep it longer than you need.

## Text report

One block per law, in order of name.

```
FAILED balance_never_negative (check)
  balance is -1
  seed 48213, 17 runs
  steps:
    1. withdraw amount=101
    2. deposit amount=-3 (rejected)
  replay: LEXLEGIS_SEED=48213 lexlegis --law=balance_never_negative
PASSED wallet_ok (500 runs, seed 7)
```

- A failed law shows the reason (`check`, `error` or `vacuous`), the message, the seed, the number of runs, the steps and the replay line. The `steps:` line is missing if no step ran.
- A step shows the action name and each input as `name=value`. The value is JSON text.
- `(rejected)` means that the call raised a rejection.
- The replay line runs the same law again with the same seed.
- The text is safe to print. A control character, a bidirectional override or another invisible character in a name, a message or a value is written as `\xNN`, `\uNNNN` or `\UNNNNNNNN`. A line feed in a message is written as `\n`. A message of more than 2000 characters is cut, and `…` follows.

## JSON document

```json
{
  "spec": "0.1",
  "laws": [
    {
      "name": "balance_never_negative",
      "status": "failed",
      "reason": "check",
      "message": "balance is -1",
      "seed": 48213,
      "runs": 17,
      "steps": [
        {
          "action": "withdraw",
          "input": {
            "amount": 101
          },
          "rejected": false
        }
      ]
    }
  ]
}
```

- `laws` is in order of name. Each law has `name`, `status`, `seed` and `runs`.
- A passed law has no `reason`, `message` or `steps`. A failed law has all three. `steps` is empty for a vacuous law.
- `seed` is always a JSON integer, even above 2^53. Read it with a parser that keeps big integers.
- The text is UTF-8 and ends with one line feed. A control character is written as a `\uNNNN` escape. A bidirectional control (U+061C, U+200E, U+200F, U+202A to U+202E, U+2066 to U+2069) is written the same way. Other invisible characters are not escaped, so escape them if you print a value to a terminal. An integer of more than 4300 digits is written in full, but Python's `json.loads` refuses it unless you call `sys.set_int_max_str_digits(0)` (CVE-2020-10735). The command does the same limit on its own record files: such a value gives exit code 2 with a clear cause.
- An `int` is written in full, whatever its size. `json.loads` in Python refuses a number of more than 4300 digits unless you pass `parse_int` or raise the limit with `sys.set_int_max_str_digits`.

## How values are shown

The library copies each input value before the action runs and turns the copy into a JSON value when it writes the report, so an action that changes its argument does not change the report.

- `bool`, `int`, `str` and `None` are kept. A lone surrogate in a string is written as the text `\udXXX`.
- A `float` that is `nan` or infinite is the string `"nan"`, `"inf"` or `"-inf"`.
- A list or tuple holds at most 100 entries, then the string `"[<n> more]"`. A dict is the same, with the key `"[more]"`. A key that is not a string is written as its JSON text. Two keys with the same text give one entry, and the later value is kept.
- A set is a list sorted by the JSON text of its entries.
- Nesting deeper than 10 levels gives `"<depth>"`. A value that holds itself gives `"<cycle>"`. After 10000 values in total, the rest gives `"<truncated>"`.
- Any other object is its `repr`, cut at 200 characters and then `…`. If `repr` fails, the value is `"<unprintable ClassName>"`.
