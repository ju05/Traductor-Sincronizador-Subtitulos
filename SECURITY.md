# Security

## Reporting a problem

Please report vulnerabilities privately through this repository's **Security** tab, using "Report a vulnerability", if it is available. Otherwise, open an issue that asks for a private contact and leaves out the details.

## Secrets and private material

- Only `translate.py` needs a secret: your Anthropic API key, read from the `ANTHROPIC_API_KEY` environment variable. Never write it in a file of this repository.
- Never commit secrets, client documents, scripts, subtitles, audio or video. `.gitignore` blocks the common file types, but check `git status` before every commit.
- If a secret is ever committed, revoke it and create a new one. Deleting the file is not enough, because it stays in the Git history.

## What the tools do on your computer

- Audio and video are processed locally. `translate.py` is the only script that uses the network: it sends the Spanish text and the notes file to the Claude API. Check that you are allowed to share a script before you translate it. Installing packages and downloading the models are separate manual steps.
- `transcribir_local.py` runs `ffmpeg` or `afconvert` and unpacks the speech model ZIP. Only use a model from a source you trust, and be careful with media files from unknown sources.
- `fix_rtl.py` overwrites the file it is given, unless you use `--check`.
