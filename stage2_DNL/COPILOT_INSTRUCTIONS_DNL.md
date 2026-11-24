# Instructions for GitHub Copilot: run stage 2

You are only running commands and recording results. Follow these steps exactly, in order, one at a time.

## Rules (read before starting)

1. Do not edit, rename, move, create or delete any file, except adding text to `RESULTS_DNL.md` when a step tells you to.
2. Do not fix, change, improve or rewrite anything, even if a step fails or you think you see a mistake. Report it and stop.
3. Do not install anything. Do not run `pip`. Do not run any command that is not written below.
4. Do not open, copy or change anything on the `T:` drive yourself. The tools only read it.
5. Run one command at a time, in one PowerShell terminal. Wait for it to finish before doing anything else.
6. A step has finished when the terminal shows the line `STEP OK` or `STEP FAILED`, followed by `RESULTS_DNL.md updated`. Some steps take a long time (see each step). While it runs, do not type in that terminal and do not start another command. Check again every 2 minutes.
7. If a command asks a question or waits for input, stop and tell the user.

## How to record each step

After each command finishes:

- **If the last line is `RESULTS_DNL.md updated`:** the tool has already written its full output into `RESULTS_DNL.md`. Do not paste anything.
- **Otherwise** (for example Python did not start, or there is an error and no `STEP OK`/`STEP FAILED` line): open `C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\RESULTS_DNL.md`, go to the very end, and add:

  ````
  ## Step N: written by Copilot
  ```text
  (paste the complete terminal output of that command here, exactly as shown, every line, errors included)
  ```
  ````

  Replace N with the step number.

Then:

- **If the output contains `STEP OK`:** go to the next step.
- **If it contains `STEP FAILED`, or anything else went wrong:** stop all work. Do not try again. Tell the user exactly: "Step N failed. Please send RESULTS_DNL.md to Claude."

If the output mentions `Bad file descriptor` or `Access to the path is denied`, Airlock is probably blocking Python again. Record it as above, stop, and tell the user: "Airlock may be blocking Python. Please send RESULTS_DNL.md to Claude."

---

## Step 0: confirm the files are in place

Run:

```powershell
Get-ChildItem "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL" | Select-Object Name, Length | Format-Table -AutoSize | Out-String -Width 200
```

Expected: these 14 files are listed: `COPILOT_INSTRUCTIONS_DNL.md`, `MANIFEST_DNL.txt`, `RESULTS_DNL.md`, `common_DNL.py`, `methods_DNL.py`, `settings_DNL.json`, `step01_setup_check_DNL.py`, `step02_selftest_DNL.py`, `step03_find_files_DNL.py`, `step04_copy_tiles_DNL.py`, `step05_spine_DNL.py`, `step06_sections_DNL.py`, `step07_methods_DNL.py`, `step08_checker_DNL.py`.

Record: this step never writes to `RESULTS_DNL.md` by itself, so always add the section `## Step 0: written by Copilot` with the full output. If any of the 14 files is missing, stop and tell the user: "Step 0: files missing. Please send RESULTS_DNL.md to Claude."

## Step 1: setup check (under 1 minute)

Checks Python, the libraries, the tool files and the folders. Reads only.

```powershell
& "C:\Users\dnazerlamb\python\python.exe" "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\step01_setup_check_DNL.py"
```

## Step 2: self-test on made-up data (about 1 to 3 minutes)

Builds a small fake road with known answers inside `stage2_DNL\selftest_DNL` and runs the whole chain on it. Does not touch real data.

```powershell
& "C:\Users\dnazerlamb\python\python.exe" "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\step02_selftest_DNL.py"
```

Expected near the end: `SELF-TEST PASSED`.

## Step 3: find tiles 501 to 510 and the image position file (about 2 to 10 minutes)

Searches the dataset folder on `T:` (read only).

```powershell
& "C:\Users\dnazerlamb\python\python.exe" "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\step03_find_files_DNL.py"
```

## Step 4: copy the ten tiles into the work folder (about 5 to 40 minutes)

Copies tiles 501 to 510 into `Package_501_510_DNL\tiles_copy_DNL` and checks each copy is identical. Originals are only read.
If this step is interrupted, run the same command again; finished tiles are skipped.

```powershell
& "C:\Users\dnazerlamb\python\python.exe" "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\step04_copy_tiles_DNL.py"
```

## Step 5: build the spine and chainage (under 1 minute)

```powershell
& "C:\Users\dnazerlamb\python\python.exe" "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\step05_spine_DNL.py"
```

## Step 6: cut cross-sections from the tiles (about 10 to 60 minutes)

Prints a line for each tile as it goes. If this step is interrupted, run the same command again; finished tiles are skipped.

```powershell
& "C:\Users\dnazerlamb\python\python.exe" "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\step06_sections_DNL.py"
```

## Step 7: run the pick methods (about 2 to 15 minutes)

```powershell
& "C:\Users\dnazerlamb\python\python.exe" "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\step07_methods_DNL.py"
```

## Step 8: confidence checker and QA pack (about 1 to 5 minutes)

```powershell
& "C:\Users\dnazerlamb\python\python.exe" "C:\Users\Public\Projects\MLS Extraction DNL\stage2_DNL\step08_checker_DNL.py"
```

## Finish

Tell the user exactly: "All 8 steps finished. Please send RESULTS_DNL.md to Claude. The QA pack is in C:\Users\Public\Projects\MLS Extraction DNL\Package_501_510_DNL\output_DNL."

Do not do anything else.
