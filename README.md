# SixVote

**Ask several AI models the same question. Only trust what they agree on, and what they can prove.**

**[Try the demo at sixvote.com](https://sixvote.com)**, with real answers from 12 AI models.

One AI can be wrong and still sound certain. This free tool asks a few models separately, checks their quotes, compares their answers, and says "not sure" when they don't agree.

## Try it now

You need Python 3.10 or newer. There's nothing else to install, and the demo needs no keys.

```
python -m sixvote demo
```

A fact, where most models agree:

```
What year did the Sydney Harbour Bridge open?
  AGREED    year: 1932  (4 of 5)
            disagreed: 1931 (model-d)
  Pass mark: 4 of 5 models
  Result:   agreed
```

A "why" question, where each model picks an answer and says why:

```
Why is the Golden Gate Bridge painted orange?
  AGREED    choice: it suits the setting and shows up in fog  (4 of 5)
            disagreed: it was the cheapest paint (model-c)
  WHY       model-a: The warm color goes with the hills and stands out in fog.
  WHY       model-b: The architect liked how it looked against the land and sea.
  WHY       model-c: Orange primer was already on the steel.
  WHY       model-d: Ships can see it more easily than grey.
  WHY       model-e: It blends with the hills but contrasts with the water.
  Pass mark: 4 of 5 models
  Result:   agreed
```

And one where they split, so it won't guess:

```
A blurry scan of a timetable. When does the last train leave?
  NOT SURE  last_train: 23:15 (model-a, model-d); 23:45 (model-b, model-e)
            no answer from: model-c
  Pass mark: 4 of 5 models
  Result:   not sure, so check it yourself
```

The demo answers are made up to show how the rules work, so some are wrong on purpose.

## How it works

1. **Ask.** Each model answers alone. No model sees another model's answer.
2. **Prove.** If you add your own documents, each answer needs a quote. Plain code checks that the quote is really in the source. If it isn't, that vote doesn't count.
3. **Vote.** Every model gets one vote. Same meaning, same vote: "2 pm" and "14:00" match, and so do "2 hours" and "120 min".
4. **Cross-review (optional).** If they split, each model sees the other answers with names hidden, checks again, and votes once more.
5. **Judge (optional).** If they're still split, a separate model picks between the answers. It must quote a source, and it can't invent a new answer.
6. **Ask a person.** Anything still unsettled can be saved to a file for someone to check.

## A real test

On 26 December 2026 we asked six real models seven questions, with four needed to agree. The models were Claude, GPT, Mistral, DeepSeek, GLM and MiniMax.

| Question | Result | Votes |
| --- | --- | --- |
| What year did the Sydney Harbour Bridge open? | 1932 | 6 of 6 |
| Did it open in 1931? | No | 5 of 6 |
| How long is the Golden Gate Bridge's main span? | 1,280 metres | 5 of 6 |
| Why is the Golden Gate Bridge orange? | It suits the setting and shows up in fog | 6 of 6 |
| Why is the Sydney Harbour Bridge called the Coathanger? | Its arch is shaped like one | 6 of 6 |
| Which bridge is more beautiful? | Not sure | no agreement |
| How many cars cross the Golden Gate Bridge each day? | Not sure | split, even after cross-review |

The second question shows why this helps. One model said yes, the bridge opened in 1931, and even gave an exact date. It was wrong, and the other five outvoted it.

## Choose your pass mark

**We suggest six models of your choice, from different companies, with four needed to pass.** That's 4 out of 6, or 66%, and it's the default. You can use any number of models from two up. You decide how many must agree:

| Models | `--agree 51` | `--agree 60` | `--agree 66` (suggested, the default) | `--agree 100` |
| --- | --- | --- | --- | --- |
| 3 | 2 | 2 | 2 | 3 |
| 5 | 3 | 3 | 4 | 5 |
| 6 | 4 | 4 | 4 | 6 |
| 10 | 6 | 6 | 7 | 10 |

It rounds up, and it always needs at least two votes and more than half. For an exact number, use `--needed 7`.

Mark the answers that matter most as strict, such as a closing date. Every model must agree on those the first time, with no second vote and no judge.

A model that fails or says "unknown" still counts as asked, so silence never makes it easier to agree.

## Use your own models

You choose the models. These services have short names:

| Service | Put this in `models.json` | Key to set |
| --- | --- | --- |
| Claude | `anthropic` | `ANTHROPIC_API_KEY` |
| DeepSeek | `deepseek` | `DEEPSEEK_API_KEY` |
| Gemini | `gemini` | `GEMINI_API_KEY` |
| Grok | `xai` | `XAI_API_KEY` |
| Kimi | `moonshot` | `MOONSHOT_API_KEY` |
| MiniMax | `minimax` | `MINIMAX_API_KEY` |
| Mistral | `mistral` | `MISTRAL_API_KEY` |
| Muse, from Meta | `meta` | `META_API_KEY` |
| Ollama, on your own computer | `ollama` | none |
| OpenAI (ChatGPT) | `openai` | `OPENAI_API_KEY` |
| OpenRouter, many models with one key | `openrouter` | `OPENROUTER_API_KEY` |
| Perplexity | `perplexity` | `PERPLEXITY_API_KEY` |
| Qwen, outside China | `qwen` | `DASHSCOPE_API_KEY` |
| Z.ai | `zai` | `ZAI_API_KEY` |

Anything else with an OpenAI-style chat endpoint works too. Use `base_url` and `key_env` instead of `service`.

1. Copy `examples/models.example.json` to `models.json`. It holds six suggested models and a judge, which all answered in our test on 26 December 2026. Names change often, so check each service's own site, and add or remove any you like. The one marked `"judge": true` never votes.
2. Set your keys as environment variables. Never put a key in the file.
3. Check the plan with `--dry-run`. Nothing is sent.
4. Ask:

```
python -m sixvote ask "How many days do I have to return this?" --fields limit --source terms.txt
```

Here `terms.txt` is your own plain text file. Leave out `--source` for a general question.

For a "why" question or a decision, give the models some answers to pick from. The order of the choices is rotated between models, so being first on the list doesn't help, and each model gives a reason:

```
python -m sixvote ask "Why is the Golden Gate Bridge painted orange?" \
  --options "It suits the setting and shows up in fog,It was the cheapest paint"
```

### How hard each model thinks

Give any model an `effort`, such as `low`, `medium` or `high`, or use `--effort high` for every model that has no effort set. Some services also take `xhigh` or `max`.

- Start with `high` for hard questions and `low` for simple facts. More effort is usually slower and costs more.
- If you leave it out, each service uses its own default.
- Services differ. Some change the level you ask for, and some return an error, which counts as no answer.
- Claude ignores it here, because its OpenAI-style endpoint doesn't take that setting.

Slow model? Add `"timeout": 600` to its line. The wait is in seconds, and 300 is the default.

### Other options

Add any of these:

| Option | What it does |
| --- | --- |
| `--source terms.txt` | answer from this file, repeat it for more files |
| `--strict limit` | every model must agree on this one |
| `--agree 66` | your pass mark in percent |
| `--effort high` | effort for models that have none set |
| `--cross-review` | vote again after a split |
| `--judge` | let your judge settle splits, needs a source |
| `--save-unsure to-check.jsonl` | save unsettled answers for a person |
| `--image notice.jpg` | include a photo, if your models can read them |
| `--dry-run` | show who gets asked and how many questions, send nothing |

You also get told who disagreed, and if every model that agreed looks like it comes from the same company.

## Cost and privacy

This tool is free, but the AI services may charge you for each question. More models and more rounds cost more.

Your question, sources and photo go to every service you list. Before sending, it looks for email addresses, IP addresses, secret keys and card numbers, and stops if it finds any. It won't catch everything and it can't check photos, so look first yourself.

## What it can't do

- **Agreement isn't proof.** Models often learn from the same material, so they can all be wrong together. Use models from different makers.
- **A real quote can still be misread.** The quote check proves the words are there, not that the model understood them.
- **Cross-review can sway a model.** It may follow the crowd, so the first votes are kept in the result for you to compare.
- **Its accuracy hasn't been measured.** Seven questions show that it works, not how often it's right.
- **It compares short answers,** such as times, numbers and yes or no, not long pieces of writing.

## Tests

```
python -m unittest discover -s tests -t .
```

## About

Made by [Daniel Battaglia](https://github.com/bdanielb9009) with AI coding tools, reviewed by several AI models and by a person.

MIT licence.
