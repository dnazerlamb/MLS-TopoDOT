# Instructions for GitHub Copilot: run stage 2 (version 1.1)

You are only running commands and recording results. Follow these steps exactly, in order, one at a time.

## Rules (read before starting)

1. Do not edit, rename, move, create or delete any file, except adding text to `RESULTS_DNL.md` when a step tells you to.
2. Do not fix, change, improve or rewrite anything, even if a step fails or you think you see a mistake. Report it and stop.
3. Do not install anything. Do not run `pip`. Do not run any command that is not written below.
4. Do not open, copy or change anything on the `T:` drive yourself. The tools only read it.
5. Copy each command exactly, in full, into a PowerShell terminal. Do not shorten or retype paths.
6. Never start a step's RUN command a second time while it is still running.
7. If a command asks a question or waits for input, stop and tell the user.

## How every step works

Each step has two commands.

**A. RUN command.** It starts the tool. The tool prints nothing in the terminal; it writes its output to files itself. Wait until the command returns.

- Some steps take a long time. If the RUN command has not returned after 2 minutes, open a **new** terminal and use the STATUS command there every 2 minutes. Stop waiting when the status says `STEP OK` or `STEP FAILED`.

**B. STATUS command.** It is the same for every step:

```powershell
Get-Content "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\status_DNL.txt"
```

Read the one line it shows:

| The status line says | What to do |
| --- | --- |
| this step's number, then `STEP OK`, and `RESULTS_DNL.md updated` | Nothing to write. Go to the next step. |
| this step's number, then `STEP FAILED`, and `RESULTS_DNL.md updated` | Nothing to write. **Stop.** Tell the user: "Step N failed. Please send RESULTS_DNL.md to Claude." |
| this step's number, then `STARTED`, and the RUN command has returned | Go to **"If something else happened"** below. |
| a different step number, or the file does not exist, or anything else | Go to **"If something else happened"** below. |

### If something else happened

Run these two commands, one at a time:

```powershell
Get-Content "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\console_err_DNL.txt" -Tail 60
```

```powershell
Get-Content "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\console_out_DNL.txt" -Tail 60
```

Then open `C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\RESULTS_DNL.md`, go to the very end, and add:

````
## Step N: written by Copilot
Status line: (paste the status line, or "status file missing")
Error file:
```text
(paste exactly what the first command showed, or the exact error message if the command itself failed)
```
Output file:
```text
(paste exactly what the second command showed, or the exact error message if the command itself failed)
```
````

Replace N with the step number. Then **stop** and tell the user: "Step N failed. Please send RESULTS_DNL.md to Claude."

If anything shown mentions `Bad file descriptor` or `Access to the path is denied`, also tell the user: "Airlock may be blocking Python."

---

## Step 1: setup check (under 1 minute)

Checks Python, the libraries, the tool files and the folders. Reads only.

RUN:

```powershell
Start-Process -FilePath "C:\Users\dnazerlamb\python\python.exe" -ArgumentList '"C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\step01_setup_check_DNL.py"' -Wait -NoNewWindow -RedirectStandardOutput "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\console_out_DNL.txt" -RedirectStandardError "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\console_err_DNL.txt"
```

Then the STATUS command.

## Step 2: self-test on made-up data (about 1 to 3 minutes)

Builds a small fake road with known answers inside `stage2_DNL\selftest_DNL` and runs the whole chain on it. Does not touch real data.

RUN:

```powershell
Start-Process -FilePath "C:\Users\dnazerlamb\python\python.exe" -ArgumentList '"C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\step02_selftest_DNL.py"' -Wait -NoNewWindow -RedirectStandardOutput "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\console_out_DNL.txt" -RedirectStandardError "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\console_err_DNL.txt"
```

Then the STATUS command.

## Step 3: find tiles 501 to 510 and the image position file (about 2 to 10 minutes)

Searches the dataset folder on `T:` (read only).

RUN:

```powershell
Start-Process -FilePath "C:\Users\dnazerlamb\python\python.exe" -ArgumentList '"C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\step03_find_files_DNL.py"' -Wait -NoNewWindow -RedirectStandardOutput "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\console_out_DNL.txt" -RedirectStandardError "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\console_err_DNL.txt"
```

Then the STATUS command.

## Step 4: copy the ten tiles into the work folder (about 5 to 40 minutes)

Copies tiles 501 to 510 into `Package_501_510_DNL\tiles_copy_DNL` and checks each copy is identical. Originals are only read. If this step is interrupted, it is safe to run the same RUN command again once; finished tiles are skipped.

RUN:

```powershell
Start-Process -FilePath "C:\Users\dnazerlamb\python\python.exe" -ArgumentList '"C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\step04_copy_tiles_DNL.py"' -Wait -NoNewWindow -RedirectStandardOutput "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\console_out_DNL.txt" -RedirectStandardError "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\console_err_DNL.txt"
```

Then the STATUS command.

## Step 5: build the spine and chainage (under 1 minute)

RUN:

```powershell
Start-Process -FilePath "C:\Users\dnazerlamb\python\python.exe" -ArgumentList '"C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\step05_spine_DNL.py"' -Wait -NoNewWindow -RedirectStandardOutput "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\console_out_DNL.txt" -RedirectStandardError "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\console_err_DNL.txt"
```

Then the STATUS command.

## Step 6: cut cross-sections from the tiles (about 10 to 60 minutes)

If this step is interrupted, it is safe to run the same RUN command again once; finished tiles are skipped.

RUN:

```powershell
Start-Process -FilePath "C:\Users\dnazerlamb\python\python.exe" -ArgumentList '"C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\step06_sections_DNL.py"' -Wait -NoNewWindow -RedirectStandardOutput "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\console_out_DNL.txt" -RedirectStandardError "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\console_err_DNL.txt"
```

Then the STATUS command.

## Step 7: run the pick methods (about 2 to 15 minutes)

RUN:

```powershell
Start-Process -FilePath "C:\Users\dnazerlamb\python\python.exe" -ArgumentList '"C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\step07_methods_DNL.py"' -Wait -NoNewWindow -RedirectStandardOutput "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\console_out_DNL.txt" -RedirectStandardError "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\console_err_DNL.txt"
```

Then the STATUS command.

## Step 8: confidence checker and QA pack (about 1 to 5 minutes)

RUN:

```powershell
Start-Process -FilePath "C:\Users\dnazerlamb\python\python.exe" -ArgumentList '"C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\step08_checker_DNL.py"' -Wait -NoNewWindow -RedirectStandardOutput "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\console_out_DNL.txt" -RedirectStandardError "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\console_err_DNL.txt"
```

Then the STATUS command.

## Finish

Tell the user exactly: "All 8 steps finished. Please send RESULTS_DNL.md to Claude. The QA pack is in C:\Users\Public\Projects\MLS Extraction DNL\Package_501_510_DNL\output_DNL."

Do not do anything else.
